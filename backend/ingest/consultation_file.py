import csv
from collections.abc import Iterable, Iterator, Sequence
from io import TextIOWrapper
from itertools import batched, islice
from pathlib import Path
from typing import BinaryIO

from django.db import transaction
from openpyxl import load_workbook

from consultations.models import Consultation, Question, Respondent, Response


def _csv_rows(file: BinaryIO) -> Iterator[Sequence[object]]:
    wrapper = TextIOWrapper(file, encoding="utf-8-sig", newline="")
    try:
        yield from csv.reader(wrapper)
    finally:
        wrapper.detach()


def _xlsx_rows(file: BinaryIO) -> Iterator[Sequence[object]]:
    workbook = load_workbook(file, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        if sheet is None:
            raise ValueError("XLSX file has no visible worksheet.")
        for row in sheet.iter_rows(values_only=True):
            yield list(row)
    finally:
        workbook.close()


def open_consultation_file(
    file: BinaryIO, filename: str, data_source: str | None = None
) -> tuple[list[str], Iterator[list[str | None]]]:
    """Return the question texts and a lazy iterator over the response rows.

    Rows are read as they are consumed, so a file of any size costs one row of memory
    at a time. Blank cells come back as None.
    """
    extension = Path(filename).suffix.lower()
    file.seek(0)
    rows = _csv_rows(file) if extension == ".csv" else _xlsx_rows(file)

    if data_source == Consultation.DataSource.QUALTRICS:
        question_row_index, first_response_row_index = 1, 3
    else:
        question_row_index, first_response_row_index = 0, 1

    leading_rows = list(islice(rows, first_response_row_index))
    if not leading_rows:
        raise ValueError("File must contain a header row.")
    question_row = (
        leading_rows[question_row_index] if len(leading_rows) > question_row_index else []
    )
    questions = ["" if value is None else str(value) for value in question_row]
    if not questions:
        raise ValueError("File must contain at least one question column.")

    def response_rows() -> Iterator[list[str | None]]:
        for row in rows:
            yield [
                None if value is None or value == "" else str(value)
                for value in row[: len(questions)]
            ] + [None] * max(0, len(questions) - len(row))

    return questions, response_rows()


def read_consultation_file(
    file: BinaryIO, filename: str, data_source: str | None = None
) -> tuple[list[str], list[list[str | None]]]:
    questions, rows = open_consultation_file(file, filename, data_source)
    response_rows = list(rows)
    file.seek(0)
    return questions, response_rows


@transaction.atomic
def import_consultation_data(
    consultation: Consultation,
    question_texts: list[str],
    response_rows: Iterable[list[str | None]],
    batch_size: int = 1000,
) -> tuple[int, int]:
    next_question_number = (
        consultation.question_set.order_by("-number").values_list("number", flat=True).first() or 0
    )
    questions = Question.objects.bulk_create(
        [
            Question(
                consultation=consultation,
                text=text,
                number=next_question_number + index,
                type=None,
            )
            for index, text in enumerate(question_texts, start=1)
        ]
    )

    respondent_count = 0
    response_count = 0
    for batch in batched(response_rows, batch_size):
        respondents = Respondent.objects.bulk_create(
            [
                Respondent(consultation=consultation, themefinder_id=respondent_count + index)
                for index in range(1, len(batch) + 1)
            ]
        )
        respondent_count += len(respondents)
        # free_text is dual-written with text so the pipeline and model consumers
        # that read the legacy column (response counts, sample answers) work for
        # V2 consultations without further changes. Blank cells get no row.
        responses = Response.objects.bulk_create(
            [
                Response(
                    question=question,
                    respondent=respondent,
                    text=text,
                    free_text=text,
                )
                for respondent, row in zip(respondents, batch, strict=True)
                for question, text in zip(questions, row, strict=True)
                if text is not None
            ],
            batch_size=batch_size,
        )
        response_count += len(responses)

    # Populate the denormalised counts the UI reads; nothing else calculates
    # them after a V2 import.
    for question in questions:
        question.update_response_counts()

    return len(questions), response_count

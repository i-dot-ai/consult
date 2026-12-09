from io import BytesIO

import pytest
from openpyxl import Workbook

from consultations.models import Consultation, Question, Respondent, Response
from ingest.consultation_file import (
    import_consultation_data,
    open_consultation_file,
    read_consultation_file,
)


def test_open_consultation_file_streams_csv_rows_lazily():
    file = BytesIO(b"Name,Feedback\nAlice,Very useful\nBob,\n")

    questions, rows = open_consultation_file(file, "responses.csv")

    assert questions == ["Name", "Feedback"]
    assert next(rows) == ["Alice", "Very useful"]
    assert next(rows) == ["Bob", None]
    assert list(rows) == []


def test_open_consultation_file_uses_the_qualtrics_question_row():
    file = BytesIO(b"Q1,Q2\nName,Feedback\nImportId1,ImportId2\nAlice,Very useful\n")

    questions, rows = open_consultation_file(
        file, "responses.csv", Consultation.DataSource.QUALTRICS
    )

    assert questions == ["Name", "Feedback"]
    assert list(rows) == [["Alice", "Very useful"]]


def test_open_consultation_file_pads_short_rows_and_drops_extra_cells():
    file = BytesIO(b"Name,Feedback\nAlice\nBob,Fine,unexpected\n")

    _, rows = open_consultation_file(file, "responses.csv")

    assert list(rows) == [["Alice", None], ["Bob", "Fine"]]


def test_open_consultation_file_reads_the_active_xlsx_sheet():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Name", "Feedback"])
    sheet.append(["Alice", "Very useful"])
    sheet.append(["Bob", None])
    file = BytesIO()
    workbook.save(file)

    questions, rows = open_consultation_file(file, "responses.xlsx")

    assert questions == ["Name", "Feedback"]
    assert list(rows) == [["Alice", "Very useful"], ["Bob", None]]


def test_read_consultation_file_returns_every_row_and_rewinds_the_file():
    file = BytesIO(b"Name,Feedback\nAlice,Very useful\nBob,\n")

    questions, rows = read_consultation_file(file, "responses.csv")

    assert questions == ["Name", "Feedback"]
    assert rows == [["Alice", "Very useful"], ["Bob", None]]
    assert file.tell() == 0


@pytest.mark.django_db
def test_import_consultation_data_batches_respondents_and_skips_blank_cells(consultation):
    rows = iter([["Alice", "Very useful"], ["Bob", None], [None, "Fine"]])

    question_count, response_count = import_consultation_data(
        consultation, ["Name", "Feedback"], rows, batch_size=2
    )

    assert (question_count, response_count) == (2, 4)
    respondents = Respondent.objects.filter(consultation=consultation).order_by("themefinder_id")
    assert [respondent.themefinder_id for respondent in respondents] == [1, 2, 3]
    questions = Question.objects.filter(consultation=consultation).order_by("number")
    assert sorted(
        Response.objects.filter(question__consultation=consultation).values_list(
            "respondent__themefinder_id", "question__number", "text"
        )
    ) == [(1, 1, "Alice"), (1, 2, "Very useful"), (2, 1, "Bob"), (3, 2, "Fine")]
    assert [question.total_response_count for question in questions] == [2, 2]

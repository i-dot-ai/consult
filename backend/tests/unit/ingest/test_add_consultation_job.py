from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from consultations.models import Consultation, FileUpload, Question, Respondent, Response
from ingest.jobs import add_consultation_job, mark_import_failed_after_worker_failure


@pytest.mark.django_db
def test_add_consultation_job_imports_raw_file(consultation, non_staff_user):
    consultation.data_source = Consultation.DataSource.CITIZEN_SPACE
    consultation.save(update_fields=["data_source"])
    s3_key = default_storage.save(
        f"consultations/uploads/{consultation.id}/responses.csv",
        ContentFile(b"Name,Feedback\nAlice,Very useful\nBob,"),
    )
    file_upload = FileUpload.objects.create(
        consultation=consultation,
        uploaded_by=non_staff_user,
        s3_key=s3_key,
    )

    add_consultation_job(file_upload.id)

    file_upload.refresh_from_db()
    consultation.refresh_from_db()
    assert file_upload.status == FileUpload.Status.COMPLETED
    assert file_upload.error_message == ""
    assert consultation.survey_import_status == Consultation.SurveyImportStatus.PENDING_QUESTIONS
    questions = list(Question.objects.filter(consultation=consultation).order_by("number"))
    assert [question.text for question in questions] == ["Name", "Feedback"]
    assert [question.type for question in questions] == [None, None]
    respondents = list(
        Respondent.objects.filter(consultation=consultation).order_by("themefinder_id")
    )
    assert [respondent.themefinder_id for respondent in respondents] == [1, 2]
    # Bob left Feedback blank, so he has no row for it.
    assert Response.objects.filter(question__consultation=consultation).count() == 3
    assert not Response.objects.filter(question=questions[1], respondent=respondents[1]).exists()

    # free_text is dual-written with text for the legacy pipeline consumers
    # (counts, sample answers).
    alice_feedback = Response.objects.get(question=questions[1], respondent=respondents[0])
    assert alice_feedback.free_text == "Very useful"
    bob_name = Response.objects.get(question=questions[0], respondent=respondents[1])
    assert bob_name.free_text == "Bob"
    assert Response.objects.filter(free_text__isnull=False).count() == 3

    for question in questions:
        question.refresh_from_db()
    assert [question.total_response_count for question in questions] == [2, 1]
    assert [question.free_text_response_count for question in questions] == [2, 1]


@pytest.mark.django_db
def test_add_consultation_job_uses_qualtrics_question_and_response_rows(
    consultation, non_staff_user
):
    consultation.data_source = Consultation.DataSource.QUALTRICS
    consultation.save(update_fields=["data_source"])
    s3_key = default_storage.save(
        f"consultations/uploads/{consultation.id}/responses.csv",
        ContentFile(b"Q1,Q2\nName,Feedback\nImportId1,ImportId2\nAlice,Very useful\nBob,"),
    )
    file_upload = FileUpload.objects.create(
        consultation=consultation,
        uploaded_by=non_staff_user,
        s3_key=s3_key,
    )

    add_consultation_job(file_upload.id)

    questions = list(Question.objects.filter(consultation=consultation).order_by("number"))
    assert [question.text for question in questions] == ["Name", "Feedback"]
    respondents = list(
        Respondent.objects.filter(consultation=consultation).order_by("themefinder_id")
    )
    assert [respondent.themefinder_id for respondent in respondents] == [1, 2]
    assert Response.objects.filter(question__consultation=consultation).count() == 3
    assert Response.objects.get(question=questions[0], respondent=respondents[0]).text == "Alice"
    assert not Response.objects.filter(question=questions[1], respondent=respondents[1]).exists()


@pytest.mark.django_db
def test_add_consultation_job_records_failure(consultation, non_staff_user):
    file_upload = FileUpload.objects.create(
        consultation=consultation,
        uploaded_by=non_staff_user,
        s3_key="consultations/uploads/missing.csv",
    )

    with (
        patch("ingest.jobs.logger.exception") as log_exception,
        pytest.raises(FileNotFoundError),
    ):
        add_consultation_job(file_upload.id)

    file_upload.refresh_from_db()
    consultation.refresh_from_db()
    assert file_upload.status == FileUpload.Status.FAILED
    assert file_upload.error_message
    assert consultation.survey_import_status == Consultation.SurveyImportStatus.IMPORT_FAILED
    log_exception.assert_called_once()


@pytest.mark.django_db
def test_worker_failure_callback_marks_a_running_import_failed(consultation, non_staff_user):
    consultation.survey_import_status = Consultation.SurveyImportStatus.FILE_UPLOADING
    consultation.save(update_fields=["survey_import_status"])
    file_upload = FileUpload.objects.create(
        consultation=consultation,
        uploaded_by=non_staff_user,
        s3_key="consultations/uploads/large.csv",
        status=FileUpload.Status.PROCESSING,
    )
    rq_job = type("Job", (), {"id": "rq-job-id", "args": [file_upload.id]})()

    mark_import_failed_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    file_upload.refresh_from_db()
    consultation.refresh_from_db()
    assert file_upload.status == FileUpload.Status.FAILED
    assert file_upload.error_message == "The import was stopped before it finished."
    assert consultation.survey_import_status == Consultation.SurveyImportStatus.IMPORT_FAILED


@pytest.mark.django_db
def test_worker_failure_callback_leaves_a_finished_import_alone(consultation, non_staff_user):
    consultation.survey_import_status = Consultation.SurveyImportStatus.PENDING_QUESTIONS
    consultation.save(update_fields=["survey_import_status"])
    file_upload = FileUpload.objects.create(
        consultation=consultation,
        uploaded_by=non_staff_user,
        s3_key="consultations/uploads/done.csv",
        status=FileUpload.Status.COMPLETED,
    )
    rq_job = type("Job", (), {"id": "rq-job-id", "args": [file_upload.id]})()

    mark_import_failed_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    file_upload.refresh_from_db()
    consultation.refresh_from_db()
    assert file_upload.status == FileUpload.Status.COMPLETED
    assert consultation.survey_import_status == Consultation.SurveyImportStatus.PENDING_QUESTIONS

from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import process_assign_themes, reset_assign_themes_after_worker_failure
from factories import ConsultationFactory

RUN_DATE = "2026-12-02_12-34-56-000000"


@pytest.mark.django_db
def test_process_assign_themes_imports_selected_theme_results():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.ASSIGNING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    def import_results(*args):
        Consultation.objects.filter(id=consultation.id).update(
            stage=Consultation.Stage.ANALYSIS
        )

    with (
        patch("data_pipeline.jobs.run_assign_themes", return_value=RUN_DATE) as run,
        patch(
            "data_pipeline.jobs.import_response_annotations_from_s3",
            side_effect=import_results,
        ) as import_,
    ):
        result = process_assign_themes(consultation.id, 1)

    assert result == consultation.code
    run.assert_called_once_with(consultation.code, consultation.model_name)
    import_.assert_called_once_with(consultation.code, RUN_DATE)
    consultation.refresh_from_db()
    assert consultation.running_job is None


@pytest.mark.django_db
def test_process_assign_themes_imports_candidate_theme_results():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.FINALISING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    with (
        patch("data_pipeline.jobs.run_assign_themes", return_value=RUN_DATE),
        patch("data_pipeline.jobs.import_candidate_theme_responses_from_s3") as import_,
    ):
        process_assign_themes(consultation.id, 1, "candidate_themes")

    import_.assert_called_once_with(consultation.code, RUN_DATE)
    consultation.refresh_from_db()
    assert consultation.running_job is None


@pytest.mark.django_db
def test_process_assign_themes_failure_returns_selected_flow_to_finalising():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.ASSIGNING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    with (
        patch("data_pipeline.jobs.run_assign_themes", side_effect=RuntimeError("LLM unavailable")),
        pytest.raises(RuntimeError, match="LLM unavailable"),
    ):
        process_assign_themes(consultation.id, 1)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job is None


@pytest.mark.django_db
def test_assign_failure_callback_returns_selected_flow_to_finalising():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.ASSIGNING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    rq_job = type("Job", (), {"args": [consultation.id, 1, "selected_themes"]})()

    reset_assign_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job is None


@pytest.mark.django_db
def test_candidate_completion_does_not_clear_selected_assignment_marker():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.ASSIGNING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    with (
        patch("data_pipeline.jobs.run_assign_themes", return_value=RUN_DATE),
        patch("data_pipeline.jobs.import_candidate_theme_responses_from_s3"),
    ):
        result = process_assign_themes(consultation.id, 1, "candidate_themes")

    assert result == ""
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.ASSIGNING_THEMES
    assert consultation.running_job == Consultation.RunningJob.ASSIGN_THEMES

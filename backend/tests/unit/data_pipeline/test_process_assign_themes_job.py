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
    with (
        patch("data_pipeline.jobs.run_assign_themes") as run,
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        result = process_assign_themes(
            consultation.id,
            1,
            "selected_themes",
            Consultation.ModelName.GPT_41,
        )

    assert result == consultation.code
    run.assert_called_once_with(consultation, Consultation.ModelName.GPT_41, "selected_themes")
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.ANALYSIS
    assert consultation.running_job is None
    assert [call.kwargs["status"] for call in notify.call_args_list] == ["RUNNING", "SUCCEEDED"]
    assert notify.call_args.kwargs["job_type"] == "ASSIGN_THEMES"
    assert notify.call_args.kwargs["consultation_code"] == consultation.code


@pytest.mark.django_db
def test_process_assign_themes_imports_candidate_theme_results():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.FINALISING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    with (
        patch("data_pipeline.jobs.run_assign_themes") as run,
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        process_assign_themes(consultation.id, 1, "candidate_themes")

    run.assert_called_once_with(consultation, consultation.model_name, "candidate_themes")
    consultation.refresh_from_db()
    assert consultation.running_job is None
    notify.assert_not_called()


@pytest.mark.django_db
def test_process_assign_themes_failure_returns_selected_flow_to_finalising():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.ASSIGNING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    rq_job = type("Job", (), {"id": "rq-job-id", "args": [consultation.id, 1, "selected_themes"]})()

    with (
        patch("data_pipeline.jobs.run_assign_themes", side_effect=RuntimeError("LLM unavailable")),
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        with pytest.raises(RuntimeError, match="LLM unavailable"):
            process_assign_themes(consultation.id, 1)
        # RQ runs the on_failure callback after the job body raises.
        reset_assign_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job is None
    assert [call.kwargs["status"] for call in notify.call_args_list] == ["RUNNING", "FAILED"]
    assert notify.call_args.kwargs["job_id"] == "rq-job-id"


@pytest.mark.django_db
def test_assign_failure_callback_returns_selected_flow_to_finalising():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.ASSIGNING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    rq_job = type("Job", (), {"id": "rq-job-id", "args": [consultation.id, 1, "selected_themes"]})()

    with patch("data_pipeline.jobs.notify_job_status") as notify:
        reset_assign_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job is None
    notify.assert_called_once_with(
        job_type="ASSIGN_THEMES",
        status="FAILED",
        consultation_code=consultation.code,
        consultation_name=consultation.title,
        user_id=1,
        job_id="rq-job-id",
    )


@pytest.mark.django_db
def test_assign_failure_callback_does_not_notify_for_candidate_mapping():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.FINALISING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    rq_job = type(
        "Job", (), {"id": "rq-job-id", "args": [consultation.id, 1, "candidate_themes"]}
    )()

    with patch("data_pipeline.jobs.notify_job_status") as notify:
        reset_assign_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    consultation.refresh_from_db()
    assert consultation.running_job is None
    notify.assert_not_called()


@pytest.mark.django_db
def test_candidate_completion_does_not_clear_selected_assignment_marker():
    consultation = ConsultationFactory(
        stage=Consultation.Stage.ASSIGNING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    with patch("data_pipeline.jobs.run_assign_themes"):
        result = process_assign_themes(consultation.id, 1, "candidate_themes")

    assert result == ""
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.ASSIGNING_THEMES
    assert consultation.running_job == Consultation.RunningJob.ASSIGN_THEMES

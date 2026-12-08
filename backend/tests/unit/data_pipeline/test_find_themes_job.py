from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import (
    complete_find_themes,
    import_candidate_themes,
    process_find_themes,
    reset_find_themes_after_worker_failure,
)
from data_pipeline.models import PipelineRun
from factories import ConsultationFactory

RUN_DATE = "2026-11-23_12-34-56-000000"


@pytest.mark.django_db
def test_find_themes_job_runs_pipeline_and_starts_candidate_mapping(consultation):
    consultation.stage = Consultation.Stage.FINDING_THEMES
    consultation.running_job = Consultation.RunningJob.FIND_THEMES
    consultation.save(update_fields=["stage", "running_job"])

    with (
        patch(
            "data_pipeline.jobs.run_find_themes", return_value=PipelineRun(run_date=RUN_DATE)
        ) as run,
        patch("data_pipeline.jobs.export_consultation_inputs_to_s3") as export,
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3") as export_themes,
        patch("data_pipeline.jobs.process_assign_themes.delay") as delay,
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        process_find_themes(consultation.id, 123)

    export.assert_called_once()
    run.assert_called_once_with(consultation.code, consultation.model_name)
    import_.assert_called_once_with(consultation.code, RUN_DATE)
    export_themes.assert_called_once()
    delay.assert_called_once_with(
        consultation.id,
        123,
        "candidate_themes",
        consultation.model_name,
    )
    assert [call.kwargs["status"] for call in notify.call_args_list] == ["RUNNING", "SUCCEEDED"]
    assert notify.call_args.kwargs["job_type"] == "FIND_THEMES"
    assert notify.call_args.kwargs["consultation_code"] == consultation.code
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job == Consultation.RunningJob.ASSIGN_THEMES


@pytest.mark.django_db
def test_mapping_enqueue_failure_keeps_imported_themes_in_finalising(consultation):
    consultation.stage = Consultation.Stage.FINDING_THEMES
    consultation.running_job = Consultation.RunningJob.FIND_THEMES
    consultation.save(update_fields=["stage", "running_job"])

    with (
        patch("data_pipeline.jobs.run_find_themes", return_value=PipelineRun(run_date=RUN_DATE)),
        patch("data_pipeline.jobs.export_consultation_inputs_to_s3"),
        patch("data_pipeline.jobs.import_candidate_themes_from_s3"),
        patch("data_pipeline.jobs.export_candidate_themes_to_s3"),
        patch(
            "data_pipeline.jobs.process_assign_themes.delay",
            side_effect=RuntimeError("Redis unavailable"),
        ),
        patch("data_pipeline.jobs.notify_job_status"),
        pytest.raises(RuntimeError, match="Redis unavailable"),
    ):
        process_find_themes(consultation.id, 123)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job is None


@pytest.mark.django_db
def test_find_themes_job_is_retryable_after_failure(consultation):
    consultation.stage = Consultation.Stage.FINDING_THEMES
    consultation.running_job = Consultation.RunningJob.FIND_THEMES
    consultation.save(update_fields=["stage", "running_job"])

    rq_job = type("Job", (), {"id": "rq-job-id", "args": [consultation.id, 123]})()

    with (
        patch(
            "data_pipeline.jobs.export_consultation_inputs_to_s3",
            side_effect=RuntimeError("S3 unavailable"),
        ),
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        with pytest.raises(RuntimeError, match="S3 unavailable"):
            process_find_themes(consultation.id, 123)
        # RQ runs the on_failure callback after the job body raises.
        reset_find_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.SETUP
    assert consultation.running_job is None
    assert [call.kwargs["status"] for call in notify.call_args_list] == ["RUNNING", "FAILED"]
    assert notify.call_args.kwargs["job_id"] == "rq-job-id"


@pytest.mark.django_db
def test_rq_failure_callback_recovers_stuck_consultation(consultation):
    consultation.stage = Consultation.Stage.FINDING_THEMES
    consultation.running_job = Consultation.RunningJob.FIND_THEMES
    consultation.save(update_fields=["stage", "running_job"])
    rq_job = type("Job", (), {"id": "rq-job-id", "args": [consultation.id, 123]})()

    with patch("data_pipeline.jobs.notify_job_status") as notify:
        reset_find_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.SETUP
    assert consultation.running_job is None
    notify.assert_called_once_with(
        job_type="FIND_THEMES",
        status="FAILED",
        consultation_code=consultation.code,
        consultation_name=consultation.title,
        user_id=123,
        job_id="rq-job-id",
        run=None,
    )


@pytest.mark.django_db
def test_rq_failure_callback_skips_notification_for_deleted_consultation():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    consultation_id = consultation.id
    consultation.delete()
    rq_job = type("Job", (), {"id": "rq-job-id", "args": [consultation_id, 123]})()

    with patch("data_pipeline.jobs.notify_job_status") as notify:
        reset_find_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    notify.assert_not_called()


@pytest.mark.django_db
def test_complete_find_themes_owns_import_and_mapping(consultation):
    consultation.stage = Consultation.Stage.FINDING_THEMES
    consultation.running_job = Consultation.RunningJob.FIND_THEMES
    consultation.save(update_fields=["stage", "running_job"])

    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3") as export,
        patch("data_pipeline.jobs.process_assign_themes.delay") as delay,
    ):
        complete_find_themes(
            consultation_code=consultation.code,
            run_date=RUN_DATE,
            user_id=123,
            model_name="gpt-4.1",
        )

    import_.assert_called_once_with(consultation.code, RUN_DATE)
    export.assert_called_once()
    delay.assert_called_once_with(consultation.id, 123, "candidate_themes", "gpt-4.1")
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job == Consultation.RunningJob.ASSIGN_THEMES


@pytest.mark.django_db
def test_import_candidate_themes_job_imports_the_s3_run(consultation):
    consultation.stage = Consultation.Stage.SETUP
    consultation.save(update_fields=["stage"])

    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3") as export,
        patch("data_pipeline.jobs.process_assign_themes.delay") as delay,
    ):
        import_candidate_themes(consultation.code, RUN_DATE, "123", "gpt-4.1")

    import_.assert_called_once_with(consultation.code, RUN_DATE)
    export.assert_called_once()
    delay.assert_called_once_with(consultation.id, 123, "candidate_themes", "gpt-4.1")
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job == Consultation.RunningJob.ASSIGN_THEMES


@pytest.mark.django_db
def test_import_candidate_themes_job_skips_completed_find_themes(consultation):
    consultation.stage = Consultation.Stage.FINALISING_THEMES
    consultation.save(update_fields=["stage"])

    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3") as export,
        patch("data_pipeline.jobs.process_assign_themes.delay") as delay,
        patch("data_pipeline.jobs.logger") as logger,
    ):
        import_candidate_themes(consultation.code, RUN_DATE, "123", "gpt-4.1")

    import_.assert_not_called()
    export.assert_not_called()
    delay.assert_not_called()
    logger.warning.assert_called_once_with(
        "Consultation {consultation_code} cannot complete find-themes from stage {stage}",
        consultation_code=consultation.code,
        stage=Consultation.Stage.FINALISING_THEMES,
    )

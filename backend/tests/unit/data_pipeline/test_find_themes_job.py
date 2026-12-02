from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import (
    _question_job_died,
    complete_find_themes,
    finalise_find_themes,
    import_candidate_themes,
    process_find_themes_question,
    reset_find_themes_after_worker_failure,
)
from data_pipeline.run_tracker import RunContext, RunTracker

RUN_DATE = "2026-11-23_12-34-56-000000"


@pytest.fixture
def finding_themes(consultation):
    consultation.stage = Consultation.Stage.FINDING_THEMES
    consultation.running_job = Consultation.RunningJob.FIND_THEMES
    consultation.save(update_fields=["stage", "running_job"])
    return consultation


@pytest.fixture
def run(finding_themes):
    """A two-question run for the consultation, removed from Redis afterwards."""
    run = RunTracker.create(2, RunContext(finding_themes.id, RUN_DATE, 123, "gpt-4.1"))
    yield run
    run.clear()


@pytest.mark.django_db
def test_last_question_job_finalises_the_run_exactly_once(finding_themes, run):
    with (
        patch("data_pipeline.jobs.find_themes_for_question") as find,
        patch("data_pipeline.jobs.finalise_find_themes") as finalise,
    ):
        process_find_themes_question(run, "question_part_1")
        finalise.assert_not_called()
        process_find_themes_question(run, "question_part_2")

    assert [call.args for call in find.call_args_list] == [
        (finding_themes.code, "question_part_1", "gpt-4.1", RUN_DATE),
        (finding_themes.code, "question_part_2", "gpt-4.1", RUN_DATE),
    ]
    finalise.assert_called_once_with(run)


@pytest.mark.django_db
def test_a_failed_question_is_left_out_but_still_counts_towards_the_run(finding_themes, run):
    with (
        patch(
            "data_pipeline.jobs.find_themes_for_question",
            side_effect=[RuntimeError("LLM unavailable"), None],
        ),
        patch("data_pipeline.jobs.finalise_find_themes") as finalise,
        patch("data_pipeline.jobs.logger") as logger,
    ):
        process_find_themes_question(run, "question_part_1")
        process_find_themes_question(run, "question_part_2")

    logger.exception.assert_called_once()
    finalise.assert_called_once_with(run)


@pytest.mark.django_db
def test_killed_question_job_is_counted_by_the_failure_callback(finding_themes, run):
    rq_job = type("Job", (), {"args": [run, "question_part_2"]})()
    run.mark_done("question_part_1")

    with patch("data_pipeline.jobs.finalise_find_themes") as finalise:
        _question_job_died(rq_job, None, RuntimeError, RuntimeError(), None)
        _question_job_died(rq_job, None, RuntimeError, RuntimeError(), None)  # duplicate callback

    finalise.assert_called_once_with(run)


@pytest.mark.django_db
def test_run_completes_with_the_themes_that_were_found_when_only_some_questions_fail(
    finding_themes, run
):
    with (
        patch(
            "data_pipeline.jobs.find_themes_for_question",
            side_effect=[RuntimeError("LLM unavailable"), None],
        ),
        patch("data_pipeline.jobs.complete_find_themes") as complete,
        patch("data_pipeline.jobs.publish_find_themes_event") as publish,
        patch("data_pipeline.jobs.logger") as logger,
    ):
        process_find_themes_question(run, "question_part_1")
        process_find_themes_question(run, "question_part_2")

    complete.assert_called_once()
    logger.warning.assert_called_once_with(
        "Skipped questions: {skipped_questions}", skipped_questions=["question_part_1"]
    )
    assert [call.kwargs["status"] for call in publish.call_args_list] == ["SUCCEEDED"]


@pytest.mark.django_db
def test_run_returns_to_setup_when_every_question_fails(finding_themes, run):
    with (
        patch("data_pipeline.jobs.find_themes_for_question", side_effect=RuntimeError("down")),
        patch("data_pipeline.jobs.complete_find_themes") as complete,
        patch("data_pipeline.jobs.publish_find_themes_event") as publish,
        patch("data_pipeline.jobs.logger"),
    ):
        process_find_themes_question(run, "question_part_1")
        with pytest.raises(RuntimeError, match="Every question failed"):
            process_find_themes_question(run, "question_part_2")

    complete.assert_not_called()
    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert finding_themes.running_job is None
    assert [call.kwargs["status"] for call in publish.call_args_list] == ["FAILED"]


@pytest.mark.django_db
def test_run_returns_to_setup_when_every_question_job_is_killed(finding_themes, run):
    with (
        patch("data_pipeline.jobs.complete_find_themes") as complete,
        patch("data_pipeline.jobs.publish_find_themes_event"),
        patch("data_pipeline.jobs.logger"),
        pytest.raises(RuntimeError, match="Every question failed"),
    ):
        for question in ("question_part_1", "question_part_2"):
            rq_job = type("Job", (), {"args": [run, question]})()
            _question_job_died(rq_job, None, RuntimeError, RuntimeError(), None)

    complete.assert_not_called()
    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP


@pytest.mark.django_db
def test_finalise_completes_the_run_and_clears_its_counters(finding_themes, run):
    with (
        patch("data_pipeline.jobs.complete_find_themes") as complete,
        patch("data_pipeline.jobs.publish_find_themes_event") as publish,
    ):
        finalise_find_themes(run)

    complete.assert_called_once_with(finding_themes.code, RUN_DATE, 123, "gpt-4.1")
    assert [call.kwargs["status"] for call in publish.call_args_list] == ["SUCCEEDED"]
    assert run.connection.exists(run._total_key, run._done_key) == 0


@pytest.mark.django_db
def test_finalise_clears_the_run_even_if_the_consultation_was_deleted(finding_themes, run):
    # Via the queryset so the fixture's own teardown can still delete its instance.
    Consultation.objects.filter(id=finding_themes.id).delete()

    with patch("data_pipeline.jobs.complete_find_themes") as complete:
        finalise_find_themes(run)

    complete.assert_not_called()
    assert run.connection.exists(run._total_key, run._done_key, run._failed_key) == 0


@pytest.mark.django_db
def test_finalise_failure_returns_consultation_to_setup(finding_themes, run):
    with (
        patch("data_pipeline.jobs.complete_find_themes", side_effect=RuntimeError("Batch down")),
        patch("data_pipeline.jobs.publish_find_themes_event") as publish,
        pytest.raises(RuntimeError, match="Batch down"),
    ):
        finalise_find_themes(run)

    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert finding_themes.running_job is None
    assert [call.kwargs["status"] for call in publish.call_args_list] == ["FAILED"]


@pytest.mark.django_db
def test_rq_failure_callback_recovers_stuck_consultation(finding_themes):
    rq_job = type("Job", (), {"args": [finding_themes.id]})()

    reset_find_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert finding_themes.running_job is None


@pytest.mark.django_db
def test_complete_find_themes_owns_import_and_mapping(finding_themes):
    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3") as export,
        patch("data_pipeline.batch.submit_job") as submit,
    ):
        complete_find_themes(
            consultation_code=finding_themes.code,
            run_date=RUN_DATE,
            user_id=123,
            model_name="gpt-4.1",
        )

    import_.assert_called_once_with(finding_themes.code, RUN_DATE)
    export.assert_called_once()
    assert submit.call_args.kwargs["assignment_target"] == "candidate_themes"
    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.FINALISING_THEMES
    assert finding_themes.running_job is None


@pytest.mark.django_db
def test_complete_find_themes_submits_mapping_once_if_called_twice(finding_themes):
    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3"),
        patch("data_pipeline.jobs.export_candidate_themes_to_s3"),
        patch("data_pipeline.batch.submit_job") as submit,
    ):
        for _ in range(2):
            complete_find_themes(finding_themes.code, RUN_DATE, 123, "gpt-4.1")

    submit.assert_called_once()


@pytest.mark.django_db
def test_import_candidate_themes_job_imports_the_s3_run(consultation):
    consultation.stage = Consultation.Stage.SETUP
    consultation.save(update_fields=["stage"])

    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3") as export,
        patch("data_pipeline.batch.submit_job") as submit,
    ):
        import_candidate_themes(consultation.code, RUN_DATE, "123", "gpt-4.1")

    import_.assert_called_once_with(consultation.code, RUN_DATE)
    export.assert_called_once()
    submit.assert_called_once()
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES


@pytest.mark.django_db
def test_import_candidate_themes_job_skips_completed_find_themes(consultation):
    consultation.stage = Consultation.Stage.FINALISING_THEMES
    consultation.save(update_fields=["stage"])

    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3") as export,
        patch("data_pipeline.batch.submit_job") as submit,
        patch("data_pipeline.jobs.logger") as logger,
    ):
        import_candidate_themes(consultation.code, RUN_DATE, "123", "gpt-4.1")

    import_.assert_not_called()
    export.assert_not_called()
    submit.assert_not_called()
    logger.warning.assert_called_once_with(
        "Consultation {consultation_code} cannot complete find-themes from stage {stage}",
        consultation_code=consultation.code,
        stage=Consultation.Stage.FINALISING_THEMES,
    )

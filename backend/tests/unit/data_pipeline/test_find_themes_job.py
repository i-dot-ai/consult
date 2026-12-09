from types import SimpleNamespace
from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import (
    complete_find_themes,
    count_question_after_worker_failure,
    finalise_find_themes,
    import_candidate_themes,
    process_find_themes_question,
    reset_find_themes_after_worker_failure,
)
from data_pipeline.models import PipelineRun
from data_pipeline.run_tracker import RunContext, RunTracker
from factories import ConsultationFactory

RUN_DATE = "2026-11-23_12-34-56-000000"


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
def test_killed_question_job_is_counted_by_the_failure_callback(finding_themes, run):
    rq_job = SimpleNamespace(args=[run, "question_part_2"])
    run.mark_done("question_part_1")

    with patch("data_pipeline.jobs.finalise_find_themes") as finalise:
        count_question_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)
        count_question_after_worker_failure(
            rq_job, None, RuntimeError, RuntimeError(), None
        )  # duplicate callback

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
        with pytest.raises(RuntimeError, match="LLM unavailable"):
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
    ):
        with pytest.raises(RuntimeError, match="down"):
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
        pytest.raises(RuntimeError, match="Every question failed"),
    ):
        for question in ("question_part_1", "question_part_2"):
            rq_job = SimpleNamespace(args=[run, question])
            count_question_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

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
@pytest.mark.parametrize(
    ("entry_point", "expected_stage"),
    [
        ("manual_import", Consultation.Stage.FINALISING_THEMES),
        ("finalise_find_themes", Consultation.Stage.SETUP),
    ],
)
def test_only_manual_import_completes_find_themes_from_setup(
    finding_themes, run, entry_point, expected_stage
):
    """SETUP is a recovery state, so only an admin import may complete from it, not a worker run."""
    finding_themes.stage = Consultation.Stage.SETUP
    finding_themes.save(update_fields=["stage"])

    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3"),
        patch("data_pipeline.jobs.publish_find_themes_event"),
        patch("data_pipeline.batch.submit_job") as submit,
    ):
        if entry_point == "manual_import":
            import_candidate_themes(finding_themes.code, RUN_DATE, "123", "gpt-4.1")
        else:
            finalise_find_themes(run)

    completed = entry_point == "manual_import"
    assert import_.called == completed
    assert submit.called == completed
    finding_themes.refresh_from_db()
    assert finding_themes.stage == expected_stage


@pytest.mark.django_db
def test_rq_failure_callback_recovers_stuck_consultation(finding_themes):
    rq_job = SimpleNamespace(args=[finding_themes.id])

    with patch("data_pipeline.jobs.notify_job_status") as notify:
        reset_find_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert finding_themes.running_job is None


@pytest.mark.django_db
def test_complete_find_themes_owns_import_and_mapping(finding_themes):
    with (
        patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_,
        patch("data_pipeline.jobs.export_candidate_themes_to_s3") as export,
        patch("data_pipeline.jobs.process_assign_themes.delay") as delay,
    ):
        complete_find_themes(
            consultation_code=finding_themes.code,
            run_date=RUN_DATE,
            user_id=123,
            model_name="gpt-4.1",
        )

    import_.assert_called_once_with(finding_themes.code, RUN_DATE)
    export.assert_called_once()
    delay.assert_called_once_with(consultation.id, 123, "candidate_themes", "gpt-4.1")
    assert submit.call_args.kwargs["assignment_target"] == "candidate_themes"
    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job == Consultation.RunningJob.ASSIGN_THEMES


@pytest.mark.django_db
def test_complete_find_themes_does_not_submit_mapping_if_another_completion_won(finding_themes):
    def another_completion_finishes_meanwhile(*args):
        Consultation.objects.filter(pk=finding_themes.pk).update(
            stage=Consultation.Stage.FINALISING_THEMES
        )

    with (
        patch(
            "data_pipeline.jobs.import_candidate_themes_from_s3",
            side_effect=another_completion_finishes_meanwhile,
        ),
        patch("data_pipeline.jobs.export_candidate_themes_to_s3"),
        patch("data_pipeline.batch.submit_job") as submit,
    ):
        complete_find_themes(finding_themes.code, RUN_DATE, 123, "gpt-4.1")

    submit.assert_not_called()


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

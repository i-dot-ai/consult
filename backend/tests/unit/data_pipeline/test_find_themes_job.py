from types import SimpleNamespace
from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import (
    complete_legacy_find_themes,
    count_question_after_worker_failure,
    finalise_find_themes,
    import_candidate_themes,
    process_find_themes_question,
)
from data_pipeline.run_tracker import RunContext, RunTracker
from factories import OpenQuestionFactory

RUN_DATE = "2026-11-23_12-34-56-000000"


@pytest.fixture
def questions(finding_themes):
    return [
        OpenQuestionFactory(consultation=finding_themes, number=1),
        OpenQuestionFactory(consultation=finding_themes, number=2),
    ]


@pytest.fixture
def run(finding_themes, questions):
    tracker = RunTracker.create(2, RunContext(finding_themes.id, 123, "gpt-4.1"))
    yield tracker
    tracker.clear()


def _statuses(notify):
    return [call.kwargs["status"] for call in notify.call_args_list]


@pytest.mark.django_db
def test_last_question_job_finalises_the_run_exactly_once(run, questions):
    with (
        patch("data_pipeline.jobs.find_themes_for_question") as find,
        patch("data_pipeline.jobs.finalise_find_themes") as finalise,
    ):
        process_find_themes_question(run, questions[0].id)
        finalise.assert_not_called()
        process_find_themes_question(run, questions[1].id)

    assert [call.args for call in find.call_args_list] == [
        (questions[0].id, "gpt-4.1"),
        (questions[1].id, "gpt-4.1"),
    ]
    finalise.assert_called_once_with(run)


@pytest.mark.django_db
def test_killed_question_job_is_counted_by_failure_callback(run, questions):
    rq_job = SimpleNamespace(args=[run, questions[1].id])
    run.mark_done(str(questions[0].id))

    with patch("data_pipeline.jobs.finalise_find_themes") as finalise:
        count_question_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)
        count_question_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    finalise.assert_called_once_with(run)


@pytest.mark.django_db
def test_partial_failure_still_finalises_and_reports_success(finding_themes, run, questions):
    with (
        patch(
            "data_pipeline.jobs.find_themes_for_question",
            side_effect=[RuntimeError("LLM unavailable"), None],
        ),
        patch("data_pipeline.jobs.process_assign_themes.delay") as delay,
        patch("data_pipeline.jobs.notify_job_status") as notify,
        patch("data_pipeline.jobs.logger") as logger,
    ):
        with pytest.raises(RuntimeError, match="LLM unavailable"):
            process_find_themes_question(run, questions[0].id)
        process_find_themes_question(run, questions[1].id)

    logger.warning.assert_called_once_with(
        "Skipped questions: {failed_questions}", failed_questions=[str(questions[0].id)]
    )
    assert _statuses(notify) == ["SUCCEEDED"]
    delay.assert_called_once_with(finding_themes.id, 123, "candidate_themes", "gpt-4.1")
    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.FINALISING_THEMES


@pytest.mark.django_db
def test_all_failed_returns_consultation_to_setup(finding_themes, run, questions):
    with (
        patch("data_pipeline.jobs.find_themes_for_question", side_effect=RuntimeError("down")),
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        with pytest.raises(RuntimeError, match="down"):
            process_find_themes_question(run, questions[0].id)
        with pytest.raises(RuntimeError, match="Every question failed"):
            process_find_themes_question(run, questions[1].id)

    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert _statuses(notify) == ["FAILED"]


@pytest.mark.django_db
def test_finalise_is_idempotent(finding_themes, run):
    with (
        patch("data_pipeline.jobs.process_assign_themes.delay") as delay,
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        finalise_find_themes(run)
        finalise_find_themes(run)

    delay.assert_called_once()
    assert _statuses(notify) == ["SUCCEEDED"]


@pytest.mark.django_db
def test_manual_import_retains_legacy_s3_recovery(consultation):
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


@pytest.mark.django_db
def test_legacy_completion_does_not_run_from_finalising(consultation):
    consultation.stage = Consultation.Stage.FINALISING_THEMES
    consultation.save(update_fields=["stage"])

    with patch("data_pipeline.jobs.import_candidate_themes_from_s3") as import_:
        complete_legacy_find_themes(consultation.code, RUN_DATE, 123, "gpt-4.1")

    import_.assert_not_called()

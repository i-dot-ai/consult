from types import SimpleNamespace
from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import process_find_themes, reset_find_themes_after_worker_failure
from data_pipeline.run_tracker import RunContext
from factories import (
    ClosedQuestionFactory,
    ConsultationFactory,
    OpenQuestionFactory,
    ResponseFactory,
)


@pytest.fixture
def fan_out():
    with (
        patch("data_pipeline.jobs.process_find_themes_question") as question_job,
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        yield SimpleNamespace(question_job=question_job, notify=notify)


def _statuses(notify):
    return [call.kwargs["status"] for call in notify.call_args_list]


@pytest.mark.django_db
def test_enqueues_one_pipeline_job_per_open_question_with_responses(finding_themes, fan_out):
    questions = [
        OpenQuestionFactory(consultation=finding_themes, number=1),
        OpenQuestionFactory(consultation=finding_themes, number=2),
    ]
    for question in questions:
        ResponseFactory.create_batch(2, question=question)
    OpenQuestionFactory(consultation=finding_themes, number=3)
    ResponseFactory(question=ClosedQuestionFactory(consultation=finding_themes, number=4))

    result = process_find_themes(finding_themes.id, user_id=1)

    enqueued = [call.args for call in fan_out.question_job.enqueue.call_args_list]
    run = enqueued[0][0]
    try:
        assert enqueued == [(run, questions[0].id), (run, questions[1].id)]
        assert int(run.connection.get(run._total_key)) == 2
        assert run.context == RunContext(finding_themes.id, 1, Consultation.DEFAULT_MODEL_NAME)
    finally:
        run.clear()
    assert result == finding_themes.code
    assert _statuses(fan_out.notify) == ["RUNNING"]


@pytest.mark.django_db
def test_enqueue_failure_returns_consultation_to_setup(finding_themes, fan_out):
    ResponseFactory(question=OpenQuestionFactory(consultation=finding_themes))
    fan_out.question_job.enqueue.side_effect = RuntimeError("Redis unavailable")

    with pytest.raises(RuntimeError, match="Redis unavailable"):
        process_find_themes(finding_themes.id, user_id=1)
    fan_out.question_job.enqueue.call_args.args[0].clear()
    rq_job = SimpleNamespace(id="rq-job-id", args=[finding_themes.id, 1])
    reset_find_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)

    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert _statuses(fan_out.notify) == ["RUNNING", "FAILED"]


@pytest.mark.django_db
def test_no_open_responses_returns_consultation_to_setup(finding_themes, fan_out):
    ResponseFactory(question=ClosedQuestionFactory(consultation=finding_themes))

    process_find_themes(finding_themes.id, user_id=1)

    fan_out.question_job.enqueue.assert_not_called()
    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert _statuses(fan_out.notify) == ["RUNNING", "FAILED"]


@pytest.mark.django_db
def test_skips_deleted_or_wrong_stage_consultations(fan_out):
    deleted = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    deleted_id = deleted.id
    deleted.delete()
    setup = ConsultationFactory(stage=Consultation.Stage.SETUP)

    assert process_find_themes(deleted_id, user_id=1) == ""
    assert process_find_themes(setup.id, user_id=1) == ""
    fan_out.question_job.enqueue.assert_not_called()

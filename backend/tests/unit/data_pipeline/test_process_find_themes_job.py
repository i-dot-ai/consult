from datetime import datetime
from types import SimpleNamespace
from unittest.mock import ANY, patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import process_find_themes, reset_find_themes_after_worker_failure
from data_pipeline.models import PipelineRun
from data_pipeline.run_tracker import RunContext
from factories import (
    ClosedQuestionFactory,
    ConsultationFactory,
    OpenQuestionFactory,
    ResponseFactory,
)


@pytest.fixture
def fan_out():
    """Patch everything the coordinator touches outside the database and Redis."""
    with (
        patch("data_pipeline.jobs.export_consultation_inputs_to_s3", return_value=1) as export,
        patch("data_pipeline.jobs.process_find_themes_question") as question_job,
        patch(
            "data_pipeline.jobs.complete_find_themes", return_value=PipelineRun(run_date="run")
        ) as complete,
        patch("data_pipeline.jobs.notify_job_status") as notify,
    ):
        yield SimpleNamespace(
            export=export, question_job=question_job, complete=complete, notify=notify
        )


def _statuses(notify):
    return [call.kwargs["status"] for call in notify.call_args_list]


def _fail_like_rq(consultation, user_id=1):
    """RQ runs the on_failure callback after the job body raises; that sends FAILED."""
    rq_job = SimpleNamespace(id="rq-job-id", args=[consultation.id, user_id])
    reset_find_themes_after_worker_failure(rq_job, None, RuntimeError, RuntimeError(), None)


@pytest.mark.django_db
def test_rolls_stage_back_when_export_fails(finding_themes, fan_out):
    fan_out.export.side_effect = RuntimeError("S3 unavailable")

    with pytest.raises(RuntimeError, match="S3 unavailable"):
        process_find_themes(finding_themes.id, user_id=1)
    _fail_like_rq(finding_themes)

    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert _statuses(fan_out.notify) == ["RUNNING", "FAILED"]
    assert fan_out.notify.call_args.kwargs["job_id"] == "rq-job-id"


@pytest.mark.django_db
def test_rolls_stage_back_when_enqueueing_fails(finding_themes, fan_out):
    ResponseFactory(question=OpenQuestionFactory(consultation=finding_themes))
    fan_out.question_job.enqueue.side_effect = RuntimeError("Redis unavailable")

    with pytest.raises(RuntimeError, match="Redis unavailable"):
        process_find_themes(finding_themes.id, user_id=1)
    fan_out.question_job.enqueue.call_args.args[0].clear()
    _fail_like_rq(finding_themes)

    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.SETUP
    assert _statuses(fan_out.notify) == ["RUNNING", "FAILED"]


@pytest.mark.django_db
def test_enqueues_one_job_per_free_text_question_with_responses(finding_themes, fan_out):
    with_responses = [
        OpenQuestionFactory(consultation=finding_themes, number=1),
        OpenQuestionFactory(consultation=finding_themes, number=2),
    ]
    for question in with_responses:
        ResponseFactory.create_batch(2, question=question)  # two rows must not duplicate the job
    OpenQuestionFactory(consultation=finding_themes, number=3)  # no responses
    ResponseFactory(question=ClosedQuestionFactory(consultation=finding_themes, number=4))

    result = process_find_themes(finding_themes.id, user_id=1)

    enqueued = [call.args for call in fan_out.question_job.enqueue.call_args_list]
    run = enqueued[0][0]
    total = int(run.connection.get(run._total_key))
    run.clear()
    assert enqueued == [(run, "question_part_1"), (run, "question_part_2")]
    assert total == 2
    assert run.context == RunContext(finding_themes.id, ANY, 1, Consultation.ModelName.GPT_41)
    datetime.strptime(run.context.run_date, "%Y-%m-%d_%H-%M-%S-%f")  # the S3 run prefix format
    assert result == finding_themes.code
    fan_out.complete.assert_not_called()
    assert _statuses(fan_out.notify) == ["RUNNING"]  # SUCCEEDED is the finaliser's to send
    finding_themes.refresh_from_db()
    assert finding_themes.stage == Consultation.Stage.FINDING_THEMES


@pytest.mark.django_db
def test_completes_straight_away_when_no_question_has_free_text_responses(finding_themes, fan_out):
    ResponseFactory(question=ClosedQuestionFactory(consultation=finding_themes))

    process_find_themes(finding_themes.id, user_id=1)

    fan_out.question_job.enqueue.assert_not_called()
    fan_out.complete.assert_called_once_with(
        finding_themes.code, ANY, 1, Consultation.ModelName.GPT_41
    )
    assert _statuses(fan_out.notify) == ["RUNNING", "SUCCEEDED"]
    assert fan_out.notify.call_args.kwargs["run"] == PipelineRun(run_date="run")


@pytest.mark.django_db
def test_skips_deleted_consultations(fan_out):
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    consultation_id = consultation.id
    consultation.delete()

    assert process_find_themes(consultation_id, user_id=1) == ""

    fan_out.export.assert_not_called()
    fan_out.question_job.enqueue.assert_not_called()


@pytest.mark.django_db
def test_skips_when_stage_not_finding_themes(fan_out):
    consultation = ConsultationFactory(stage=Consultation.Stage.SETUP)

    assert process_find_themes(consultation.id, user_id=1) == ""

    fan_out.export.assert_not_called()
    fan_out.question_job.enqueue.assert_not_called()

from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import process_find_themes
from factories import (
    ClosedQuestionFactory,
    ConsultationFactory,
    OpenQuestionFactory,
    ResponseFactory,
)


@pytest.fixture
def consultation():
    return ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)


@pytest.fixture
def fan_out():
    """Patch everything the coordinator touches outside the database."""
    with (
        patch("data_pipeline.jobs.export_consultation_inputs_to_s3", return_value=1) as export,
        patch("data_pipeline.jobs.process_find_themes_question") as question_job,
        patch("data_pipeline.jobs.RunTracker") as tracker,
        patch("data_pipeline.jobs.complete_find_themes") as complete,
        patch("data_pipeline.jobs.publish_find_themes_event") as publish,
    ):
        yield type(
            "Patched",
            (),
            {
                "export": export,
                "question_job": question_job,
                "tracker": tracker,
                "complete": complete,
                "publish": publish,
            },
        )


def _statuses(publish):
    return [call.kwargs["status"] for call in publish.call_args_list]


@pytest.mark.django_db
def test_rolls_stage_back_when_export_fails(consultation, fan_out):
    fan_out.export.side_effect = RuntimeError("S3 unavailable")

    with pytest.raises(RuntimeError, match="S3 unavailable"):
        process_find_themes(consultation.id, user_id=1)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.SETUP
    assert _statuses(fan_out.publish) == ["RUNNING", "FAILED"]


@pytest.mark.django_db
def test_rolls_stage_back_when_enqueueing_fails(consultation, fan_out):
    ResponseFactory(question=OpenQuestionFactory(consultation=consultation))
    fan_out.question_job.enqueue.side_effect = RuntimeError("Redis unavailable")

    with pytest.raises(RuntimeError, match="Redis unavailable"):
        process_find_themes(consultation.id, user_id=1)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.SETUP
    assert _statuses(fan_out.publish) == ["RUNNING", "FAILED"]


@pytest.mark.django_db
def test_enqueues_one_job_per_free_text_question_with_responses(consultation, fan_out):
    with_responses = [
        OpenQuestionFactory(consultation=consultation, number=1),
        OpenQuestionFactory(consultation=consultation, number=2),
    ]
    for question in with_responses:
        ResponseFactory.create_batch(2, question=question)  # two rows must not duplicate the job
    OpenQuestionFactory(consultation=consultation, number=3)  # no responses
    ResponseFactory(question=ClosedQuestionFactory(consultation=consultation, number=4))

    result = process_find_themes(consultation.id, user_id=1)

    assert result == consultation.code
    total, context = fan_out.tracker.create.call_args.args
    assert total == 2
    assert (context.consultation_id, context.user_id) == (consultation.id, 1)
    run = fan_out.tracker.create.return_value
    assert [call.args for call in fan_out.question_job.enqueue.call_args_list] == [
        (run, "question_part_1"),
        (run, "question_part_2"),
    ]
    fan_out.complete.assert_not_called()
    assert _statuses(fan_out.publish) == ["RUNNING"]  # SUCCEEDED is the finaliser's to send
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINDING_THEMES


@pytest.mark.django_db
def test_completes_straight_away_when_no_question_has_free_text_responses(consultation, fan_out):
    ResponseFactory(question=ClosedQuestionFactory(consultation=consultation))

    process_find_themes(consultation.id, user_id=1)

    fan_out.question_job.enqueue.assert_not_called()
    fan_out.tracker.create.assert_not_called()
    fan_out.complete.assert_called_once()
    assert _statuses(fan_out.publish) == ["RUNNING", "SUCCEEDED"]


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

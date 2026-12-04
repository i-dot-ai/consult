from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import process_find_themes
from factories import ConsultationFactory

RUN_DATE = "2026-11-25_12-34-56-000000"


@pytest.mark.django_db
def test_process_find_themes_rolls_stage_back_when_export_fails():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    with (
        patch(
            "data_pipeline.jobs.export_consultation_inputs_to_s3",
            side_effect=RuntimeError("S3 unavailable"),
        ),
        pytest.raises(RuntimeError, match="S3 unavailable"),
    ):
        process_find_themes(consultation.id, user_id=1)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.SETUP


@pytest.mark.django_db
def test_process_find_themes_rolls_stage_back_when_batch_submit_fails():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    with (
        patch("data_pipeline.jobs.export_consultation_inputs_to_s3", return_value=1),
        patch("data_pipeline.jobs.run_find_themes", side_effect=RuntimeError("LLM unavailable")),
        patch("data_pipeline.jobs.publish_find_themes_event"),
        pytest.raises(RuntimeError, match="LLM unavailable"),
    ):
        process_find_themes(consultation.id, user_id=1)

    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.SETUP


@pytest.mark.django_db
def test_process_find_themes_happy_path_returns_code_and_keeps_stage():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    with (
        patch("data_pipeline.jobs.export_consultation_inputs_to_s3", return_value=1) as export,
        patch("data_pipeline.jobs.run_find_themes", return_value=RUN_DATE) as run,
        patch("data_pipeline.jobs.complete_find_themes") as complete,
        patch("data_pipeline.jobs.publish_find_themes_event"),
    ):
        result = process_find_themes(consultation.id, user_id=1)

    assert result == consultation.code
    export.assert_called_once_with(consultation, consultation.code)
    run.assert_called_once_with(
        consultation.code,
        consultation.model_name,
        Consultation.task_model_request_kwargs(consultation.model_name),
    )
    complete.assert_called_once_with(
        consultation_code=consultation.code,
        run_date=RUN_DATE,
        user_id=1,
        model_name=consultation.model_name,
    )
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINDING_THEMES


@pytest.mark.django_db
def test_process_find_themes_skips_deleted_consultations():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    consultation_id = consultation.id
    consultation.delete()

    with (
        patch("data_pipeline.jobs.export_consultation_inputs_to_s3") as export,
        patch("data_pipeline.jobs.run_find_themes") as run,
    ):
        assert process_find_themes(consultation_id, user_id=1) == ""

    export.assert_not_called()
    run.assert_not_called()


@pytest.mark.django_db
def test_process_find_themes_skips_when_stage_not_finding_themes():
    consultation = ConsultationFactory(stage=Consultation.Stage.SETUP)
    with (
        patch("data_pipeline.jobs.export_consultation_inputs_to_s3") as export,
        patch("data_pipeline.jobs.run_find_themes") as run,
    ):
        assert process_find_themes(consultation.id, user_id=1) == ""

    export.assert_not_called()
    run.assert_not_called()

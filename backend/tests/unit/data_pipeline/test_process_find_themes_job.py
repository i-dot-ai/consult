from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import process_find_themes
from factories import ConsultationFactory

RUN_DATE = "2026-11-25_12-34-56-000000"


@pytest.mark.django_db
def test_process_find_themes_rolls_stage_back_when_processing_fails():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    with (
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
        patch("data_pipeline.jobs.run_find_themes") as run,
        patch("data_pipeline.jobs.start_candidate_theme_mapping") as start_mapping,
        patch("data_pipeline.jobs.publish_find_themes_event"),
    ):
        result = process_find_themes(consultation.id, user_id=1)

    assert result == consultation.code
    run.assert_called_once_with(consultation, consultation.model_name)
    start_mapping.assert_called_once_with(consultation, 1, consultation.model_name)
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINDING_THEMES


@pytest.mark.django_db
def test_process_find_themes_skips_deleted_consultations():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    consultation_id = consultation.id
    consultation.delete()

    with patch("data_pipeline.jobs.run_find_themes") as run:
        assert process_find_themes(consultation_id, user_id=1) == ""

    run.assert_not_called()


@pytest.mark.django_db
def test_process_find_themes_skips_when_stage_not_finding_themes():
    consultation = ConsultationFactory(stage=Consultation.Stage.SETUP)
    with patch("data_pipeline.jobs.run_find_themes") as run:
        assert process_find_themes(consultation.id, user_id=1) == ""

    run.assert_not_called()

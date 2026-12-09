"""Tests for the default-queue jobs outside the fan-out pipeline (see test_pipeline_jobs.py)."""

from unittest.mock import patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import complete_legacy_find_themes, import_candidate_themes

RUN_DATE = "2026-11-23_12-34-56-000000"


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

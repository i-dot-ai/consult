from unittest.mock import patch

import pytest
from django.utils import timezone

from consultations.models import Consultation, Response
from consultations.services.migrate_v1_to_v2 import (
    migrate_consultation_to_v2,
    migrate_v1_consultations_job,
)
from factories import ConsultationFactory

pytestmark = pytest.mark.django_db


def test_migrates_every_unmigrated_consultation_it_is_given(legacy_consultation):
    other = ConsultationFactory(is_v1=True)

    migrate_v1_consultations_job([legacy_consultation.id, other.id])

    legacy_consultation.refresh_from_db()
    other.refresh_from_db()
    assert legacy_consultation.migrated_at is not None
    assert other.migrated_at is not None
    # two original rows plus one row per selected option: red and blue, then red
    assert Response.objects.filter(question__consultation=legacy_consultation).count() == 5


def test_a_consultation_with_a_provider_is_left_as_it_is():
    consultation = ConsultationFactory(
        is_v1=False, data_source=Consultation.DataSource.CITIZEN_SPACE
    )

    migrate_v1_consultations_job([consultation.id])

    consultation.refresh_from_db()
    assert consultation.migrated_at is None


def test_skips_a_consultation_that_is_already_migrated(legacy_consultation):
    migrated = ConsultationFactory(is_v1=True, migrated_at=timezone.now())

    with patch(
        "consultations.services.migrate_v1_to_v2.migrate_consultation_to_v2",
        wraps=migrate_consultation_to_v2,
    ) as migrate:
        migrate_v1_consultations_job([migrated.id, legacy_consultation.id])

    migrate.assert_called_once_with(legacy_consultation)


def test_one_failure_does_not_stop_the_rest_and_fails_the_job(legacy_consultation):
    other = ConsultationFactory(is_v1=True)

    def failing_for_other(consultation):
        if consultation.id == other.id:
            raise RuntimeError("boom")
        return migrate_consultation_to_v2(consultation)

    with (
        patch(
            "consultations.services.migrate_v1_to_v2.migrate_consultation_to_v2",
            side_effect=failing_for_other,
        ),
        pytest.raises(RuntimeError, match=str(other.id)),
    ):
        migrate_v1_consultations_job([legacy_consultation.id, other.id])

    legacy_consultation.refresh_from_db()
    other.refresh_from_db()
    assert legacy_consultation.migrated_at is not None
    assert other.migrated_at is None


def test_rerun_is_a_no_op(legacy_consultation):
    migrate_v1_consultations_job([legacy_consultation.id])
    rows_after_first_run = Response.objects.filter(
        question__consultation=legacy_consultation
    ).count()

    migrate_v1_consultations_job([legacy_consultation.id])

    assert Response.objects.filter(question__consultation=legacy_consultation).count() == (
        rows_after_first_run
    )

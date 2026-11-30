from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from consultations.models import Consultation
from factories import ConsultationFactory

pytestmark = pytest.mark.django_db

CHANGELIST_URL = "/admin/consultations/consultation/"


@pytest.fixture
def staff_client(client, staff_user):
    client.force_login(staff_user)
    return client


def _action_post(staff_client, consultation_ids: list[str], confirmed: bool = False):
    data = {"action": "migrate_v1_consultations", "_selected_action": consultation_ids}
    if confirmed:
        data["post"] = "yes"
    return staff_client.post(CHANGELIST_URL, data)


def test_action_renders_a_confirmation_for_every_selected_consultation(staff_client):
    first = ConsultationFactory(is_v1=True)
    second = ConsultationFactory(is_v1=True)

    response = _action_post(staff_client, [str(first.id), str(second.id)])

    assert response.status_code == 200
    content = response.content.decode()
    assert "Confirm v1 to v2 migration" in content
    assert "2 of 2 selected consultations" in content
    assert first.title in content and second.title in content
    assert content.count("will become open questions") == 2
    # single heading (the admin chrome renders the context title itself) and
    # both navigation paths present: the change pages and the changelist crumb
    assert content.count("<h1>") == 1
    assert reverse("admin:consultations_consultation_change", args=[first.id]) in content
    assert reverse("admin:consultations_consultation_changelist") in content
    assert 'class="button default"' in content
    # the confirmation resubmits the same selection with the post flag
    assert f'name="_selected_action" value="{first.id}"' in content
    assert 'name="post" value="yes"' in content


def test_confirmation_lists_an_already_migrated_consultation_as_left_alone(staff_client):
    migrated = ConsultationFactory(is_v1=True, migrated_at=timezone.now())
    pending = ConsultationFactory(is_v1=True)

    response = _action_post(staff_client, [str(migrated.id), str(pending.id)])

    content = response.content.decode()
    assert "1 of 2 selected consultations" in content
    assert "Already migrated at" in content
    assert "Run migration" in content


def test_confirmation_offers_no_run_when_everything_is_migrated(staff_client):
    consultation = ConsultationFactory(is_v1=True, migrated_at=timezone.now())

    response = _action_post(staff_client, [str(consultation.id)])

    assert response.status_code == 200
    assert b"Every selected consultation is already on the v2 schema" in response.content
    assert b"Run migration" not in response.content


def test_confirmation_leaves_a_consultation_with_a_provider_alone(staff_client):
    consultation = ConsultationFactory(
        is_v1=False, data_source=Consultation.DataSource.CITIZEN_SPACE
    )

    response = _action_post(staff_client, [str(consultation.id)])

    assert b"already a\n      v2 consultation" in response.content
    assert b"Run migration" not in response.content


def test_confirmed_post_enqueues_one_job_with_the_unmigrated_ids(staff_client):
    migrated = ConsultationFactory(is_v1=True, migrated_at=timezone.now())
    with_provider = ConsultationFactory(
        is_v1=False, data_source=Consultation.DataSource.CITIZEN_SPACE
    )
    first = ConsultationFactory(is_v1=True)
    second = ConsultationFactory(is_v1=True)

    with patch("consultations.admin.migrate_v1_consultations_job.delay") as delay:
        response = _action_post(
            staff_client,
            [str(migrated.id), str(with_provider.id), str(second.id), str(first.id)],
            confirmed=True,
        )

    assert response.status_code == 302
    assert response["Location"] == CHANGELIST_URL
    # creation order, whatever order the checkboxes were ticked in
    delay.assert_called_once_with([first.id, second.id])


def test_confirmed_post_with_nothing_to_migrate_enqueues_nothing(staff_client):
    consultation = ConsultationFactory(is_v1=True, migrated_at=timezone.now())

    with patch("consultations.admin.migrate_v1_consultations_job.delay") as delay:
        response = _action_post(staff_client, [str(consultation.id)], confirmed=True)

    assert response.status_code == 302
    delay.assert_not_called()

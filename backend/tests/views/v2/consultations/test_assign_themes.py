from unittest.mock import patch

import pytest
from django.urls import reverse

from consultations.constants import NO_REASON_GIVEN_THEME_NAME, OTHER_THEME_NAME
from consultations.models import Consultation, SelectedTheme
from factories import QuestionFactory, SelectedThemeFactory


def assign_themes_url(consultation):
    return reverse("consultation-v2-assign-themes", kwargs={"pk": consultation.id})


@pytest.mark.django_db
def test_v2_assign_themes_exports_and_enqueues_worker(
    client, consultation, non_staff_user_token
):
    consultation.stage = Consultation.Stage.FINALISING_THEMES
    consultation.save(update_fields=["stage"])
    question = QuestionFactory(
        consultation=consultation, number=1, type="open", has_free_text=True
    )
    SelectedThemeFactory(question=question, name="Access")

    with (
        patch("consultations.api_v2.views.consultation.export_selected_themes_to_s3") as export,
        patch("consultations.api_v2.views.consultation.process_assign_themes.delay") as delay,
    ):
        response = client.post(
            assign_themes_url(consultation),
            headers={"Authorization": f"Bearer {non_staff_user_token}"},
        )

    assert response.status_code == 202
    export.assert_called_once()
    delay.assert_called_once_with(
        consultation.id,
        response.wsgi_request.user.id,
        "selected_themes",
        consultation.model_name,
    )
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.ASSIGNING_THEMES
    assert consultation.running_job == Consultation.RunningJob.ASSIGN_THEMES
    assert SelectedTheme.objects.filter(question=question, name=OTHER_THEME_NAME).exists()
    assert SelectedTheme.objects.filter(
        question=question, name=NO_REASON_GIVEN_THEME_NAME
    ).exists()


@pytest.mark.django_db
def test_v2_assign_themes_rolls_back_when_enqueue_fails(
    client, consultation, non_staff_user_token
):
    consultation.stage = Consultation.Stage.FINALISING_THEMES
    consultation.save(update_fields=["stage"])
    question = QuestionFactory(
        consultation=consultation, number=1, type="open", has_free_text=True
    )
    SelectedThemeFactory(question=question, name="Access")

    with (
        patch("consultations.api_v2.views.consultation.export_selected_themes_to_s3"),
        patch(
            "consultations.api_v2.views.consultation.process_assign_themes.delay",
            side_effect=RuntimeError("Redis unavailable"),
        ),
    ):
        response = client.post(
            assign_themes_url(consultation),
            headers={"Authorization": f"Bearer {non_staff_user_token}"},
        )

    assert response.status_code == 500
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job is None


@pytest.mark.django_db
def test_v2_assign_themes_rejects_wrong_stage(client, consultation, non_staff_user_token):
    consultation.stage = Consultation.Stage.SETUP
    consultation.save(update_fields=["stage"])

    with patch("consultations.api_v2.views.consultation.process_assign_themes.delay") as delay:
        response = client.post(
            assign_themes_url(consultation),
            headers={"Authorization": f"Bearer {non_staff_user_token}"},
        )

    assert response.status_code == 400
    delay.assert_not_called()


@pytest.mark.django_db
def test_v2_assign_themes_rejects_candidate_mapping_in_progress(
    client, consultation, non_staff_user_token
):
    consultation.stage = Consultation.Stage.FINALISING_THEMES
    consultation.running_job = Consultation.RunningJob.ASSIGN_THEMES
    consultation.save(update_fields=["stage", "running_job"])

    with (
        patch("consultations.api_v2.views.consultation.export_selected_themes_to_s3") as export,
        patch("consultations.api_v2.views.consultation.process_assign_themes.delay") as delay,
    ):
        response = client.post(
            assign_themes_url(consultation),
            headers={"Authorization": f"Bearer {non_staff_user_token}"},
        )

    assert response.status_code == 400
    export.assert_not_called()
    delay.assert_not_called()


@pytest.mark.django_db
def test_v2_assign_themes_rejects_missing_selected_themes(
    client, consultation, non_staff_user_token
):
    consultation.stage = Consultation.Stage.FINALISING_THEMES
    consultation.save(update_fields=["stage"])
    QuestionFactory(consultation=consultation, number=1, type="open", has_free_text=True)

    response = client.post(
        assign_themes_url(consultation),
        headers={"Authorization": f"Bearer {non_staff_user_token}"},
    )

    assert response.status_code == 400
    assert "No selected themes" in response.json()["error"]
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job is None


@pytest.mark.django_db
def test_v2_assign_themes_rolls_back_when_export_fails(
    client, consultation, non_staff_user_token
):
    consultation.stage = Consultation.Stage.FINALISING_THEMES
    consultation.save(update_fields=["stage"])
    question = QuestionFactory(
        consultation=consultation, number=1, type="open", has_free_text=True
    )
    SelectedThemeFactory(question=question, name="Access")

    with (
        patch(
            "consultations.api_v2.views.consultation.export_selected_themes_to_s3",
            side_effect=RuntimeError("S3 unavailable"),
        ),
        patch("consultations.api_v2.views.consultation.process_assign_themes.delay") as delay,
    ):
        response = client.post(
            assign_themes_url(consultation),
            headers={"Authorization": f"Bearer {non_staff_user_token}"},
        )

    assert response.status_code == 500
    delay.assert_not_called()
    consultation.refresh_from_db()
    assert consultation.stage == Consultation.Stage.FINALISING_THEMES
    assert consultation.running_job is None

from unittest.mock import patch

import pytest

from consultations.admin import reset_find_themes
from consultations.models import Consultation
from factories import ConsultationFactory


@pytest.mark.django_db
def test_resets_only_consultations_stuck_in_finding_themes():
    stuck = ConsultationFactory(
        stage=Consultation.Stage.FINDING_THEMES,
        running_job=Consultation.RunningJob.FIND_THEMES,
    )
    finalising = ConsultationFactory(stage=Consultation.Stage.FINALISING_THEMES)

    with patch("consultations.admin.messages") as messages:
        reset_find_themes(None, object(), Consultation.objects.all())

    stuck.refresh_from_db()
    finalising.refresh_from_db()
    assert stuck.stage == Consultation.Stage.SETUP
    assert stuck.running_job is None
    assert finalising.stage == Consultation.Stage.FINALISING_THEMES
    assert "Reset 1 consultation" in messages.success.call_args.args[1]

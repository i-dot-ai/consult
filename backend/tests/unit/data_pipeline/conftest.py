import pytest

from consultations.models import Consultation


@pytest.fixture
def finding_themes(consultation):
    """A consultation that has started find themes, as the API leaves it before the job runs."""
    consultation.stage = Consultation.Stage.FINDING_THEMES
    consultation.running_job = Consultation.RunningJob.FIND_THEMES
    consultation.save(update_fields=["stage", "running_job"])
    return consultation

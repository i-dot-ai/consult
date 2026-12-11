import pytest

from consultations.models import Consultation
from data_pipeline.sync.consultation_inputs import (
    assign_consultation_code,
    sync_has_free_text_with_type,
)
from factories import (
    ConsultationFactory,
    QuestionFactory,
)


@pytest.mark.django_db
class TestAssignConsultationCode:
    def test_generates_and_persists_a_unique_slug_code(self):
        consultation = ConsultationFactory(title="My Fancy Consultation!", code="")

        code = assign_consultation_code(consultation)

        # The in-memory instance is not mutated; callers thread the returned code.
        assert consultation.code == ""

        consultation.refresh_from_db()
        assert code == consultation.code
        assert code.startswith("my-fancy-consultation-")
        suffix = code.rsplit("-", 1)[-1]
        assert len(suffix) == 8
        assert int(suffix, 16)  # suffix is hex
        assert not Consultation.objects.exclude(pk=consultation.pk).filter(code=code).exists()

    def test_keeps_an_existing_code_untouched(self):
        consultation = ConsultationFactory(title="Existing", code="already-assigned")

        code = assign_consultation_code(consultation)

        assert code == "already-assigned"
        consultation.refresh_from_db()
        assert consultation.code == "already-assigned"

    def test_does_not_overwrite_a_concurrently_assigned_code(self):
        consultation = ConsultationFactory(title="Race Consultation", code="")
        stale_instance = Consultation.objects.get(pk=consultation.pk)
        # Another kickoff assigned a code after our in-memory instance was
        # loaded; its row update must win over the stale blank copy.
        Consultation.objects.filter(pk=consultation.pk).update(code="assigned-by-other")
        stale_instance.code = ""

        code = assign_consultation_code(stale_instance)

        assert code == "assigned-by-other"
        consultation.refresh_from_db()
        assert consultation.code == "assigned-by-other"


@pytest.mark.django_db
class TestSyncHasFreeTextWithType:
    def test_derives_the_flag_from_question_type(self):
        consultation = ConsultationFactory(code="test-code")
        open_question = QuestionFactory(
            consultation=consultation, number=1, type="open", has_free_text=False
        )
        closed_question = QuestionFactory(
            consultation=consultation, number=2, type="closed", has_free_text=True
        )
        demographic_question = QuestionFactory(
            consultation=consultation, number=3, type="demographic", has_free_text=True
        )
        untyped_question = QuestionFactory(consultation=consultation, number=4)

        synced = sync_has_free_text_with_type(consultation)

        assert synced == 3
        open_question.refresh_from_db()
        closed_question.refresh_from_db()
        demographic_question.refresh_from_db()
        untyped_question.refresh_from_db()
        assert open_question.has_free_text is True
        assert closed_question.has_free_text is False
        assert demographic_question.has_free_text is False
        assert untyped_question.has_free_text is True  # kept V1-style default

    def test_questions_without_a_type_keep_their_stored_flag(self):
        """V1-imported questions have no type; the V1 pipeline set the flag."""
        consultation = ConsultationFactory(code="test-code")
        flagged = QuestionFactory(consultation=consultation, number=1, has_free_text=True)
        unflagged = QuestionFactory(consultation=consultation, number=2, has_free_text=False)

        synced = sync_has_free_text_with_type(consultation)

        assert synced == 0
        flagged.refresh_from_db()
        unflagged.refresh_from_db()
        assert flagged.has_free_text is True
        assert unflagged.has_free_text is False

    def test_only_touches_the_target_consultation(self):
        consultation = ConsultationFactory(code="test-code")
        other = ConsultationFactory(code="other-code")
        QuestionFactory(consultation=consultation, number=1, type="closed", has_free_text=True)
        other_open_question = QuestionFactory(
            consultation=other, number=1, type="open", has_free_text=False
        )

        sync_has_free_text_with_type(consultation)

        other_open_question.refresh_from_db()
        assert other_open_question.has_free_text is False

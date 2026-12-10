"""Helpers for preparing consultations for theme processing."""

import uuid

from django.conf import settings
from django.db import transaction
from django.db.models import BooleanField, Case, Value, When
from django.utils.text import slugify

from consultations.models import (
    CONSULTATION_CODE_MAX_LENGTH,
    Consultation,
    Question,
)

logger = settings.LOGGER

CODE_SUFFIX_LENGTH = 8


def assign_consultation_code(consultation: Consultation) -> str:
    """
    Return the consultation's code, assigning one if it doesn't have it yet.

    Consultations created through the V2 setup flow start with code="", as
    the record is created in the database before any pipeline data exists.
    The code identifies the consultation during theme processing, so once
    assigned it must never change.
    """
    if consultation.code:
        return consultation.code

    with transaction.atomic():
        locked = Consultation.objects.select_for_update().get(pk=consultation.pk)
        if locked.code:
            return locked.code

        base = slugify(consultation.title) or "consultation"
        max_base_length = CONSULTATION_CODE_MAX_LENGTH - (CODE_SUFFIX_LENGTH + 1)
        base = base[:max_base_length].rstrip("-")

        for _ in range(10):
            # Be very sure there are no duplicates
            candidate = f"{base}-{uuid.uuid4().hex[:CODE_SUFFIX_LENGTH]}"
            candidate_exists = Consultation.objects.filter(code=candidate).exists()
            if candidate_exists:
                continue
            break
        else:
            logger.warning(
                "Could not assign consultation code for '{consultation_id}'",
                consultation_id=consultation.id,
            )
            raise RuntimeError(
                f"Could not assign a unique consultation code for '{consultation.id}'"
            )

        locked.code = candidate
        locked.save(update_fields=["code"])

    logger.info(
        "Assigned consultation code={code} to consultation '{consultation_id}'",
        code=candidate,
        consultation_id=consultation.id,
    )
    return candidate


def sync_has_free_text_with_type(consultation: Consultation) -> int:
    """
    Derive has_free_text from the question type for theme processing:

    - OPEN -> True, CLOSED / DEMOGRAPHIC -> False
    - questions without a type were imported by the V1 pipeline, which set
      has_free_text itself; they keep their stored flag
    """
    return Question.objects.filter(consultation=consultation, type__isnull=False).update(
        has_free_text=Case(
            When(type=Question.QuestionType.OPEN, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
    )

from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Model, QuerySet

from consultations.models import (
    CandidateTheme,
    Consultation,
    DemographicOption,
    Question,
    Respondent,
    Response,
    ResponseAnnotation,
    ResponseAnnotationTheme,
    SelectedTheme,
)
from rq_context import job

logger = settings.LOGGER

# Fields to exclude when cloning most records
_EXCLUDED_FIELDS = ["id", "created_at", "modified_at"]

# Fields to exclude when cloning history records
_HISTORY_EXCLUDED_FIELDS = ["history_id"]

# Clone database objects in batches to avoid memory limit
_BATCH_SIZE = 1000


def _create_clone(
    original: dict,
    model: type,
    fk_mappings: list[tuple[str, dict[UUID, UUID]]],
    excluded_fields: list[str],
) -> object:
    """
    Create a clone of a single object with remapped foreign keys.
    """
    clone = {k: v for k, v in original.items() if k not in excluded_fields}

    for field_name, mapping in fk_mappings:
        old_value = original[field_name]
        new_value = mapping.get(old_value)
        if old_value is not None and new_value is None:
            logger.warning(
                "_clone: %(model_name)s.%(field_name)s = %(old_value)s not found in mapping",
                model_name=model.__name__,
                field_name=field_name,
                old_value=old_value,
            )
        clone[field_name] = new_value

    return model(**clone)


def _clone(
    queryset: QuerySet,
    fk_mappings: list[tuple[str, dict[UUID, UUID]]],
    excluded_fields: list[str] = _EXCLUDED_FIELDS,
) -> dict[UUID, UUID]:
    """
    Clone all objects from queryset with updated foreign keys.

    Args:
        queryset: QuerySet of objects to clone
        fk_mappings: List of [ field_name, {old_id: new_id} ] for remapping foreign keys
        excluded_fields: Fields to exclude from cloning (defaults to _EXCLUDED_FIELDS)

    Returns:
        Dict mapping original IDs to cloned IDs
    """
    model = queryset.model
    id_map = {}
    batch_ids: list[UUID] = []
    batch_clones: list[Model] = []

    def flush_batch():
        created = model.objects.bulk_create(batch_clones)
        for i, orig_id in enumerate(batch_ids):
            id_map[orig_id] = created[i].id
        batch_ids.clear()
        batch_clones.clear()

    for original in queryset.order_by("pk").values().iterator(chunk_size=_BATCH_SIZE):
        batch_ids.append(original["id"])
        batch_clones.append(_create_clone(original, model, fk_mappings, excluded_fields))

        if len(batch_clones) >= _BATCH_SIZE:
            flush_batch()
            logger.info(
                "_clone: %(model_name)s batch complete, %(cloned)d cloned so far",
                model_name=model.__name__,
                cloned=len(id_map),
            )

    if batch_clones:
        flush_batch()

    logger.info(
        "_clone: cloned %(count)d %(model_name)s objects total",
        count=len(id_map),
        model_name=model.__name__,
    )
    return id_map


def _clone_questions(
    queryset: QuerySet,
    fk_mappings: list[tuple[str, dict[UUID, UUID]]],
) -> dict[UUID, UUID]:
    """
    Clone questions maintaining the self-referential closed_question FK.
    """
    question_map = _clone(queryset, fk_mappings)

    cloned_hybrids = Question.objects.filter(
        id__in=question_map.values(), closed_question_id__isnull=False
    )
    originals = {clone_id: original_id for original_id, clone_id in question_map.items()}
    updates = []
    for cloned_question in list(cloned_hybrids):
        sibling_id = question_map.get(cloned_question.closed_question_id)
        if sibling_id is None:
            # Only a hand-edited FK can point outside the consultation; the clone must not
            # keep a link into the original, so it loses the sibling and says so
            logger.warning(
                "Question %(question_id)s names closed question %(closed_question_id)s outside "
                "its consultation; the clone keeps no closed sibling",
                question_id=originals[cloned_question.id],
                closed_question_id=cloned_question.closed_question_id,
            )
        cloned_question.closed_question_id = sibling_id
        updates.append(cloned_question)

    if updates:
        Question.objects.bulk_update(updates, ["closed_question_id"])

    return question_map


def _clone_candidate_themes(
    queryset: QuerySet,
    fk_mappings: list[tuple[str, dict[UUID, UUID]]],
) -> dict[UUID, UUID]:
    """
    Clone candidate themes maintaining self-referential parent FK.
    """
    candidate_theme_map = _clone(queryset, fk_mappings)

    cloned_themes = CandidateTheme.objects.filter(id__in=candidate_theme_map.values())

    originals = {clone_id: original_id for original_id, clone_id in candidate_theme_map.items()}
    updates = []
    for cloned_theme in list(cloned_themes):
        if cloned_theme.parent_id:
            parent_id = candidate_theme_map.get(cloned_theme.parent_id)
            if parent_id is None:
                # Only a hand-edited FK can point outside the consultation; the clone must not
                # keep a link into the original, so it loses the parent and says so
                logger.warning(
                    "Candidate theme %(theme_id)s names parent %(parent_id)s outside its "
                    "consultation; the clone keeps no parent",
                    theme_id=originals[cloned_theme.id],
                    parent_id=cloned_theme.parent_id,
                )
            cloned_theme.parent_id = parent_id
            updates.append(cloned_theme)

    if updates:
        CandidateTheme.objects.bulk_update(updates, ["parent_id"])

    return candidate_theme_map


@transaction.atomic
def clone_consultation(original: Consultation) -> Consultation:
    """
    Clone a consultation including all related objects, including users,
    with the exception of created_by.
    """
    # Clone consultation and give the same users access.
    # The migration trackers are copied verbatim so the clone carries the
    # same facts as its original's data: its origin (is_v1) and whether that
    # data is already v2-shaped (migrated_at). Copying migrated_at means a
    # clone of a migrated consultation can never be mistaken for an
    # unmigrated V1 consultation by the migration command.
    cloned = Consultation.objects.create(
        title=f"{original.title} (Clone)",
        code="",
        stage=original.stage,
        data_source=original.data_source,
        is_v1=original.is_v1,
        migrated_at=original.migrated_at,
    )
    cloned.users.set(original.users.all())
    consultation_map = {original.id: cloned.id}

    # Clone respondents, demographicoptions and respondent_demographics
    respondent_map = _clone(
        Respondent.objects.filter(consultation=original),
        [("consultation_id", consultation_map)],
    )
    demographic_map = _clone(
        DemographicOption.objects.filter(consultation=original),
        [("consultation_id", consultation_map)],
    )
    _clone(
        Respondent.demographics.through.objects.filter(respondent__consultation=original),
        [("respondent_id", respondent_map), ("demographicoption_id", demographic_map)],
    )

    # Clone questions
    question_map = _clone_questions(
        Question.objects.filter(consultation=original),
        [("consultation_id", consultation_map)],
    )

    # Clone selectedthemes and candidatethemes
    selected_theme_map = _clone(
        SelectedTheme.objects.filter(question__consultation=original),
        [("question_id", question_map)],
    )
    _clone_candidate_themes(
        CandidateTheme.objects.filter(question__consultation=original),
        [("question_id", question_map), ("selectedtheme_id", selected_theme_map)],
    )

    # Clone responses
    response_map = _clone(
        Response.objects.filter(question__consultation=original),
        [("question_id", question_map), ("respondent_id", respondent_map)],
    )

    # Clone responseannotations and responseannotationthemes
    annotation_map = _clone(
        ResponseAnnotation.objects.filter(response__question__consultation=original),
        [("response_id", response_map)],
    )
    annotation_theme_map = _clone(
        ResponseAnnotationTheme.objects.filter(
            response_annotation__response__question__consultation=original
        ),
        [("response_annotation_id", annotation_map), ("theme_id", selected_theme_map)],
    )

    # Clone historical records for ResponseAnnotation and ResponseAnnotationTheme
    _clone(
        ResponseAnnotation.history.model.objects.filter(id__in=annotation_map.keys()),
        [("id", annotation_map), ("response_id", response_map)],
        excluded_fields=_HISTORY_EXCLUDED_FIELDS,
    )
    _clone(
        ResponseAnnotationTheme.history.model.objects.filter(id__in=annotation_theme_map.keys()),
        [
            ("id", annotation_theme_map),
            ("response_annotation_id", annotation_map),
            ("theme_id", selected_theme_map),
        ],
        excluded_fields=_HISTORY_EXCLUDED_FIELDS,
    )

    return cloned


@job("default", timeout=3600)
def clone_consultation_job(consultation_id: UUID) -> UUID:
    """
    RQ job wrapper for clone_consultation.
    """
    original = Consultation.objects.get(id=consultation_id)
    cloned = clone_consultation(original)
    logger.info(
        "Successfully cloned consultation %(original_id)s to %(cloned_id)s",
        original_id=original.id,
        cloned_id=cloned.id,
    )
    return cloned.id

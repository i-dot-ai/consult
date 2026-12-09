import asyncio
from typing import Literal
from uuid import UUID

import pandas as pd
import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from themefinder.tasks import detail_detection, theme_mapping

from consultations.models import (
    CandidateTheme,
    Question,
    ResponseAnnotation,
    SelectedTheme,
)
from data_pipeline.models import DetailDetectionInput, ThemeMappingInput
from data_pipeline.runtime import create_llm as _llm
from data_pipeline.runtime import load_responses as _load_responses
from data_pipeline.sync.candidate_themes import _import_candidate_theme_responses
from data_pipeline.sync.response_annotations import _import_response_annotations

logger = settings.LOGGER
AssignmentTarget = Literal["selected_themes", "candidate_themes"]


def _load_themes(
    question: Question, assignment_target: AssignmentTarget
) -> tuple[pd.DataFrame, dict[str, CandidateTheme | SelectedTheme]]:
    """Build assignment input and retain a direct topic ID to model mapping."""
    model = CandidateTheme if assignment_target == "candidate_themes" else SelectedTheme
    themes = list(model.objects.filter(question=question).order_by("created_at"))
    theme_lookup = {chr(65 + index): theme for index, theme in enumerate(themes)}
    themes_df = pd.DataFrame(
        [
            {
                "topic_id": topic_id,
                "Theme Name": theme.name,
                "Theme Description": theme.description,
            }
            for topic_id, theme in theme_lookup.items()
        ],
        columns=["topic_id", "Theme Name", "Theme Description"],
    )
    themes_df["topic"] = themes_df["Theme Name"] + ": " + themes_df["Theme Description"]
    return themes_df, theme_lookup


def _assignment_already_persisted(question: Question, assignment_target: AssignmentTarget) -> bool:
    """Return whether a retry can skip this question without another LLM call."""
    response_count = question.get_non_empty_responses().count()
    if response_count == 0:
        return False
    annotation_count = ResponseAnnotation.objects.filter(response__question=question).count()
    if annotation_count != response_count:
        return False
    theme_model = CandidateTheme if assignment_target == "candidate_themes" else SelectedTheme
    latest_theme = theme_model.objects.filter(question=question).order_by("-modified_at").first()
    if latest_theme is None:
        return False
    latest_input_change = max(latest_theme.modified_at, question.modified_at)
    annotations_are_current = not ResponseAnnotation.objects.filter(
        response__question=question, modified_at__lt=latest_input_change
    ).exists()
    if assignment_target == "candidate_themes":
        return annotations_are_current
    return (
        annotations_are_current
        and not SelectedTheme.objects.filter(question=question, key__isnull=True).exists()
    )


async def _generate_assignments(
    question: Question, responses_df: pd.DataFrame, themes_df: pd.DataFrame, llm
) -> tuple[pd.DataFrame, pd.DataFrame]:
    details, _ = await detail_detection(responses_df, llm, question=question.text)
    mappings, _ = await theme_mapping(
        responses_df,
        llm,
        refined_themes_df=themes_df[["topic_id", "topic"]],
        question=question.text,
    )
    return details, mappings


def _persist_assignments(
    question: Question,
    theme_lookup: dict[str, CandidateTheme | SelectedTheme],
    details_df: pd.DataFrame,
    mappings_df: pd.DataFrame,
    assignment_target: AssignmentTarget,
) -> None:
    """Persist one question's candidate or selected assignment atomically."""
    mappings = [
        ThemeMappingInput(themefinder_id=row["response_id"], theme_keys=row["labels"])
        for _, row in mappings_df.iterrows()
    ]
    details = [
        DetailDetectionInput(themefinder_id=row["response_id"], evidence_rich=row["evidence_rich"])
        for _, row in details_df.iterrows()
    ]

    with transaction.atomic():
        if assignment_target == "candidate_themes":
            candidate_theme_lookup = {
                topic_id: theme
                for topic_id, theme in theme_lookup.items()
                if isinstance(theme, CandidateTheme)
            }
            _import_candidate_theme_responses(question, mappings, candidate_theme_lookup)
            evidence_by_themefinder_id = {
                detail.themefinder_id: detail.as_bool for detail in details
            }
            annotations = []
            persisted_at = timezone.now()
            for response in question.get_non_empty_responses().select_related("respondent"):
                themefinder_id = response.respondent.themefinder_id
                if themefinder_id not in evidence_by_themefinder_id:
                    continue
                annotations.append(
                    ResponseAnnotation(
                        response=response,
                        evidence_rich=evidence_by_themefinder_id[themefinder_id],
                        sentiment=ResponseAnnotation.Sentiment.UNCLEAR,
                        human_reviewed=False,
                        modified_at=persisted_at,
                    )
                )
            ResponseAnnotation.objects.bulk_create(
                annotations,
                update_conflicts=True,
                update_fields=["evidence_rich", "sentiment", "human_reviewed", "modified_at"],
                unique_fields=["response"],
            )
            return

        selected_theme_lookup = {
            topic_id: theme
            for topic_id, theme in theme_lookup.items()
            if isinstance(theme, SelectedTheme)
        }
        for topic_id, theme in selected_theme_lookup.items():
            theme.key = topic_id
        SelectedTheme.objects.bulk_update(selected_theme_lookup.values(), ["key"])
        _import_response_annotations(question, [], details, mappings, selected_theme_lookup)


def assign_themes_for_question(
    question_id: UUID, model_name: str, assignment_target: AssignmentTarget
) -> None:
    """Assign and persist themes for one question so questions can run as separate jobs.

    Raises on failure; the calling job decides how that affects the run.
    """
    question = Question.objects.get(id=question_id)
    if _assignment_already_persisted(question, assignment_target):
        logger.info(
            "Skipping question {question_id}: assignments already persisted",
            question_id=question.id,
        )
        return
    responses_df = _load_responses(question)
    themes_df, theme_lookup = _load_themes(question, assignment_target)
    if responses_df.empty or themes_df.empty:
        logger.info(
            "Skipping question {question_id}: no responses or themes",
            question_id=question.id,
        )
        return
    with structlog.contextvars.bound_contextvars(question_id=str(question.id)):
        details_df, mappings_df = asyncio.run(
            _generate_assignments(question, responses_df, themes_df, _llm(model_name))
        )
        _persist_assignments(question, theme_lookup, details_df, mappings_df, assignment_target)

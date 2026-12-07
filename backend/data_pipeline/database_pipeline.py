import asyncio
import datetime
import os
from typing import Literal

import pandas as pd
import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from themefinder.llm import OpenAILLM
from themefinder.models import ThemeNode
from themefinder.tasks import detail_detection, theme_mapping

from consultations.models import (
    CandidateTheme,
    Consultation,
    Question,
    ResponseAnnotation,
    SelectedTheme,
)
from data_pipeline.find_themes import (
    _refined_theme_to_node,
    _send_quality_notification,
    cluster_themes,
    generate_themes,
)
from data_pipeline.models import DetailDetectionInput, ThemeMappingInput
from data_pipeline.sync.candidate_themes import (
    _import_candidate_theme_responses,
    _import_candidate_themes_for_question,
)
from data_pipeline.sync.response_annotations import _import_response_annotations

logger = settings.LOGGER
AssignmentTarget = Literal["selected_themes", "candidate_themes"]


def _record_run_timestamp(consultation: Consultation) -> None:
    consultation.timestamp = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d_%H-%M-%S-%f")
    consultation.save(update_fields=["timestamp"])


def _load_responses(question: Question) -> pd.DataFrame:
    responses = []
    for response in question.response_set.select_related("respondent"):
        text = response.text if response.text is not None else response.free_text
        if not text or response.respondent.themefinder_id is None:
            continue
        responses.append({"response_id": response.respondent.themefinder_id, "response": text})
    return pd.DataFrame(responses, columns=["response_id", "response"])


def _load_themes(
    question: Question, assignment_target: AssignmentTarget
) -> tuple[pd.DataFrame, dict[str, CandidateTheme | SelectedTheme]]:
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
    annotations_are_current = not ResponseAnnotation.objects.filter(
        response__question=question, modified_at__lt=latest_theme.modified_at
    ).exists()
    if assignment_target == "candidate_themes":
        return annotations_are_current
    return (
        annotations_are_current
        and not SelectedTheme.objects.filter(question=question, key__isnull=True).exists()
    )


def _llm(model_name: str) -> OpenAILLM:
    return OpenAILLM(
        model=model_name,
        request_kwargs={"temperature": 0},
        base_url=os.environ["LLM_GATEWAY_URL"],
        api_key=os.environ["LITELLM_CONSULT_OPENAI_API_KEY"],
    )


async def _find_themes_for_question(
    question: Question, responses_df: pd.DataFrame, llm
) -> list[ThemeNode]:
    refined = await generate_themes(question.text, responses_df, llm)
    if len(refined) > 20:
        clustered = await cluster_themes(refined, llm)
        if clustered is not None:
            return [ThemeNode(**row) for _, row in clustered.iterrows()]
        logger.info("Clustering failed, using unclustered themes")
    return [_refined_theme_to_node(row) for _, row in refined.iterrows()]


def _send_quality_notification_best_effort(
    consultation_code: str, question_number: int, themes: list[ThemeNode]
) -> None:
    try:
        _send_quality_notification(consultation_code, f"question_part_{question_number}", themes)
    except Exception:
        # Theme persistence has already committed, so reporting must not make the
        # question appear failed or reset the consultation to SETUP.
        logger.exception(
            "Failed to send theme quality notification for question {question_number}",
            question_number=question_number,
        )


def find_themes(consultation: Consultation, model_name: str) -> None:
    """Find themes and commit each question's complete result independently."""
    _record_run_timestamp(consultation)
    llm = _llm(model_name)
    failed_questions = []
    completed_questions = 0

    for question in consultation.question_set.filter(has_free_text=True).order_by("number"):
        if CandidateTheme.objects.filter(question=question).exists():
            logger.info(
                "Skipping question {question_id}: candidate themes already persisted",
                question_id=question.id,
            )
            completed_questions += 1
            continue
        responses_df = _load_responses(question)
        if responses_df.empty:
            logger.info(
                "Skipping question {question_id}: no free-text responses",
                question_id=question.id,
            )
            continue
        with structlog.contextvars.bound_contextvars(question_id=str(question.id)):
            try:
                themes = asyncio.run(_find_themes_for_question(question, responses_df, llm))
                with transaction.atomic():
                    _import_candidate_themes_for_question(question, themes)
                completed_questions += 1
                _send_quality_notification_best_effort(consultation.code, question.number, themes)
            except Exception:
                logger.exception("Failed to find themes for {question_id}", question_id=question.id)
                failed_questions.append(str(question.id))

    if failed_questions:
        raise RuntimeError(f"Failed to find themes for questions: {', '.join(failed_questions)}")
    if completed_questions == 0:
        raise ValueError(f"No free-text responses found for consultation '{consultation.code}'")


async def _assign_themes_for_question(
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


def assign_themes(
    consultation: Consultation, model_name: str, assignment_target: AssignmentTarget
) -> None:
    """Assign themes and commit each question's complete result independently."""
    _record_run_timestamp(consultation)
    llm = _llm(model_name)
    failed_questions = []

    for question in consultation.question_set.filter(has_free_text=True).order_by("number"):
        if _assignment_already_persisted(question, assignment_target):
            logger.info(
                "Skipping question {question_id}: assignments already persisted",
                question_id=question.id,
            )
            continue
        responses_df = _load_responses(question)
        themes_df, theme_lookup = _load_themes(question, assignment_target)
        if responses_df.empty or themes_df.empty:
            logger.info(
                "Skipping question {question_id}: no responses or themes",
                question_id=question.id,
            )
            continue
        with structlog.contextvars.bound_contextvars(question_id=str(question.id)):
            try:
                details_df, mappings_df = asyncio.run(
                    _assign_themes_for_question(question, responses_df, themes_df, llm)
                )
                _persist_assignments(
                    question,
                    theme_lookup,
                    details_df,
                    mappings_df,
                    assignment_target,
                )
            except Exception:
                logger.exception(
                    "Failed to assign themes for {question_id}", question_id=question.id
                )
                failed_questions.append(str(question.id))

    if failed_questions:
        raise RuntimeError(f"Failed to assign themes for questions: {', '.join(failed_questions)}")

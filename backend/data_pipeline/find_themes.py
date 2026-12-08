import asyncio
import json
import os
from uuid import UUID

import pandas as pd
import structlog
import urllib3
from django.conf import settings
from django.db import transaction
from openai import OpenAI
from themefinder.advanced_tasks.theme_clustering_agent import ThemeClusteringAgent
from themefinder.llm import OpenAILLM
from themefinder.models import ThemeNode
from themefinder.tasks import theme_condensation, theme_generation, theme_refinement
from themefinder.themeset_rules import (
    rule_1_total_theme_number_less_than_70_slack,
    rule_3_semantic_similarity_must_be_less_than_90pc_slack,
)

from consultations.models import Question
from data_pipeline.sync.candidate_themes import _import_candidate_themes_for_question

logger = settings.LOGGER
http = urllib3.PoolManager()

def _load_responses(question: Question) -> pd.DataFrame:
    responses = []
    for response in question.response_set.select_related("respondent"):
        text = response.text if response.text is not None else response.free_text
        if not text or response.respondent.themefinder_id is None:
            continue
        responses.append({"response_id": response.respondent.themefinder_id, "response": text})
    return pd.DataFrame(responses, columns=["response_id", "response"])


async def generate_themes(question: str, responses_df: pd.DataFrame, llm) -> pd.DataFrame:
    """Generate, condense, and refine themes for a question's responses.

    Args:
        question: Consultation question text used to guide theme generation.
        responses_df: Free-text responses in ThemeFinder's expected schema.
        llm: Language model used by the ThemeFinder tasks.

    Returns:
        The refined themes produced by the final ThemeFinder task.
    """
    generated, _ = await theme_generation(responses_df, llm, question=question, partition_key=None)
    condensed, _ = await theme_condensation(generated, llm, question=question)
    refined, _ = await theme_refinement(condensed, llm, question=question)
    return refined


async def cluster_themes(
    refined_themes_df: pd.DataFrame,
    llm,
    max_cluster_iterations: int = 0,
    target_themes: int = 10,
) -> pd.DataFrame | None:
    """Cluster refined themes into a smaller hierarchical theme set.

    Empty results and exceptions are retried up to three times. Exhausting those
    attempts returns ``None`` so the caller can retain the unclustered themes.

    Args:
        refined_themes_df: Refined themes with a colon-separated ``topic`` column.
        llm: Language model used by the ThemeFinder clusterer.
        max_cluster_iterations: Maximum clustering iterations per attempt.
        target_themes: Desired number of themes after clustering.

    Returns:
        A DataFrame of clustered themes, or ``None`` when clustering fails.
    """
    refined_themes_df[["topic_label", "topic_description"]] = refined_themes_df["topic"].str.split(
        ":", n=1, expand=True
    )
    initial_themes = [
        ThemeNode(
            topic_id=row["topic_id"],
            topic_label=row["topic_label"],
            topic_description=row["topic_description"],
            source_topic_count=row["source_topic_count"],
        )
        for _, row in refined_themes_df.iterrows()
    ]
    clusterer = ThemeClusteringAgent(llm, initial_themes, target_themes=target_themes)
    logger.info(
        "Clustering themes with max_iterations={max_iterations}, target_themes={target_themes}",
        max_iterations=max_cluster_iterations,
        target_themes=target_themes,
    )

    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            themes = await clusterer.cluster_themes(
                max_iterations=max_cluster_iterations, target_themes=target_themes
            )
            # The clusterer can complete without raising but produce no valid clusters;
            # an empty result is unusable, so treat it as a failed attempt and retry.
            if len(themes) > 0:
                return themes
        except Exception:
            logger.exception("Theme clustering failed on attempt {attempt}", attempt=attempt + 1)

    logger.warning(
        "Theme clustering failed after {max_attempts} attempts; using unclustered themes",
        max_attempts=max_attempts,
    )
    return None


def _refined_theme_to_node(row) -> ThemeNode:
    """Convert an unclustered refined-theme row to a root-level theme node."""
    topic_label, topic_description = row["topic"].split(":", 1)
    return ThemeNode(
        topic_id=row["topic_id"],
        topic_label=topic_label,
        topic_description=topic_description,
        source_topic_count=row["source_topic_count"],
        parent_id="0",
        children=[],
    )


def _send_quality_notification(
    consultation_code: str, question_directory: str, themes: list[ThemeNode]
) -> None:
    """Evaluate a question's theme set and send its quality result to Slack.

    If no webhook is configured, the notification is skipped. Non-successful HTTP
    responses are logged for investigation.

    Args:
        consultation_code: Code identifying the consultation.
        question_directory: Directory name identifying the processed question.
        themes: Generated theme hierarchy to evaluate.
    """
    client = OpenAI(
        base_url=os.environ["LLM_GATEWAY_URL"],
        api_key=os.environ["LITELLM_CONSULT_OPENAI_API_KEY"],
    )
    rule_1_messages, rule_1_failed = rule_1_total_theme_number_less_than_70_slack(themes)
    rule_3_messages, rule_3_failed = rule_3_semantic_similarity_must_be_less_than_90pc_slack(
        themes, client
    )
    result = "failed" if rule_1_failed or rule_3_failed else "passed"
    title = f"theme set discovery rules {result} for {consultation_code}/{question_directory}"
    message = {
        "text": title,
        "blocks": [{"type": "header", "text": {"type": "plain_text", "text": title}}]
        + rule_1_messages
        + rule_3_messages,
    }
    webhook_url = os.environ.get("THEMEFINDER_SLACK_WEBHOOK_URL")
    if not webhook_url:
        logger.warning("ThemeFinder Slack webhook is not configured; skipping quality notification")
        return
    response = http.request(
        "POST",
        webhook_url,
        body=json.dumps(message),
        headers={"Content-Type": "application/json"},
    )
    if response.status != 200:
        logger.error(
            "ThemeFinder Slack notification failed with status {status}", status=response.status
        )


def _make_llm(model_name: str) -> OpenAILLM:
    """Build the LLM client in one place so every question job is configured identically."""
    return OpenAILLM(
        model=model_name,
        request_kwargs={"temperature": 0},
        base_url=os.environ["LLM_GATEWAY_URL"],
        api_key=os.environ["LITELLM_CONSULT_OPENAI_API_KEY"],
    )


async def process_question(question: Question, responses_df: pd.DataFrame, llm: OpenAILLM) -> list[ThemeNode]:
    """Find themes for one database question; persistence is handled by the caller."""
    refined = await generate_themes(question.text, responses_df, llm)
    themes: list[ThemeNode]
    if len(refined) > 20:
        clustered = await cluster_themes(refined, llm)
        if clustered is not None:
            themes = [ThemeNode(**row) for _, row in clustered.iterrows()]
        else:
            logger.info("Clustering failed, using unclustered themes")
            themes = [_refined_theme_to_node(row) for _, row in refined.iterrows()]
    else:
        themes = [_refined_theme_to_node(row) for _, row in refined.iterrows()]

    return themes


def find_themes_for_question(question_id: UUID, model_name: str) -> None:
    """Run and persist database-backed theme discovery for one question."""
    question = Question.objects.select_related("consultation").get(id=question_id)
    responses_df = _load_responses(question)
    if responses_df.empty:
        logger.warning(
            "Skipping question {question_id}: no responses to analyse", question_id=question.id
        )
        return
    with structlog.contextvars.bound_contextvars(question_id=str(question.id)):
        themes = asyncio.run(process_question(question, responses_df, _make_llm(model_name)))
        with transaction.atomic():
            _import_candidate_themes_for_question(question, themes)
        try:
            _send_quality_notification(
                question.consultation.code, f"question_part_{question.number}", themes
            )
        except Exception:
            logger.exception(
                "Failed to send theme quality notification for question {question_id}",
                question_id=question.id,
            )

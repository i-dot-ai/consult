import asyncio
import datetime
import json
import os
import tempfile
from pathlib import Path

import boto3
import pandas as pd
import structlog
import urllib3
from django.conf import settings
from openai import OpenAI
from pydantic import BaseModel
from themefinder.advanced_tasks.theme_clustering_agent import ThemeClusteringAgent
from themefinder.llm import OpenAILLM
from themefinder.models import ThemeNode
from themefinder.tasks import theme_condensation, theme_generation, theme_refinement
from themefinder.themeset_rules import (
    rule_1_total_theme_number_less_than_70_slack,
    rule_3_semantic_similarity_must_be_less_than_90pc_slack,
)

from data_pipeline.models import PipelineRun

logger = settings.LOGGER
http = urllib3.PoolManager()

BASE_PREFIX = "app_data/consultations"


class ThemeNodeList(BaseModel):
    """Serializable collection written to each question's output file."""

    theme_nodes: list[ThemeNode]


def download_consultation_inputs(consultation_code: str, destination: Path) -> None:
    """Download a consultation's ThemeFinder inputs from S3.

    Recreates the input directory structure beneath ``destination`` and downloads
    only the CSV, JSON, and JSONL files consumed by the find-themes pipeline.

    Args:
        consultation_code: Code identifying the consultation's S3 prefix.
        destination: Local consultation directory in which to create ``inputs``.
    """
    prefix = f"{BASE_PREFIX}/{consultation_code}/inputs/"
    s3 = boto3.client("s3")
    paginator = s3.get_paginator("list_objects_v2")
    pages = paginator.paginate(
        Bucket=settings.AWS_BUCKET_NAME,
        Prefix=prefix,
        ExpectedBucketOwner=settings.AWS_ACCOUNT_ID,
    )

    for page in pages:
        for item in page.get("Contents", []):
            key = item["Key"]
            if not key.endswith((".csv", ".json", ".jsonl")):
                continue
            relative_path = Path(key).relative_to(f"{BASE_PREFIX}/{consultation_code}")
            local_path = destination / relative_path
            local_path.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file(
                settings.AWS_BUCKET_NAME,
                key,
                str(local_path),
                ExtraArgs={"ExpectedBucketOwner": settings.AWS_ACCOUNT_ID},
            )


def download_question_inputs(
    consultation_code: str, destination: Path, question_directory: str
) -> None:
    """Download one question's ThemeFinder inputs from S3.

    Per-question jobs fetch only their own question rather than every other
    question's responses. Recreates the ``inputs/<question>`` structure beneath
    ``destination`` and downloads only the CSV, JSON, and JSONL files the
    find-themes pipeline consumes.

    Args:
        consultation_code: Code identifying the consultation's S3 prefix.
        destination: Local consultation directory in which to create ``inputs``.
        question_directory: Name of the question directory beneath ``inputs``.
    """
    prefix = f"{BASE_PREFIX}/{consultation_code}/inputs/{question_directory}/"
    s3 = boto3.client("s3")
    paginator = s3.get_paginator("list_objects_v2")
    pages = paginator.paginate(
        Bucket=settings.AWS_BUCKET_NAME,
        Prefix=prefix,
        ExpectedBucketOwner=settings.AWS_ACCOUNT_ID,
    )

    for page in pages:
        for item in page.get("Contents", []):
            key = item["Key"]
            if not key.endswith((".csv", ".json", ".jsonl")):
                continue
            relative_path = Path(key).relative_to(f"{BASE_PREFIX}/{consultation_code}")
            local_path = destination / relative_path
            local_path.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file(
                settings.AWS_BUCKET_NAME,
                key,
                str(local_path),
                ExtraArgs={"ExpectedBucketOwner": settings.AWS_ACCOUNT_ID},
            )


def upload_find_themes_outputs(
    consultation_code: str, run_date: str, output_directory: Path
) -> None:
    """Upload generated theme files to the consultation's S3 output prefix.

    Args:
        consultation_code: Code identifying the consultation's S3 prefix.
        run_date: Unique prefix identifying this find-themes run.
        output_directory: Local directory containing per-question output files.
    """
    s3 = boto3.client("s3")
    for local_path in output_directory.rglob("*"):
        if not local_path.is_file():
            continue
        relative_path = local_path.relative_to(output_directory)
        key = f"{BASE_PREFIX}/{consultation_code}/outputs/sign_off/{run_date}/{relative_path}"
        with local_path.open("rb") as output_file:
            s3.put_object(
                Bucket=settings.AWS_BUCKET_NAME,
                Key=key,
                Body=output_file,
                ExpectedBucketOwner=settings.AWS_ACCOUNT_ID,
            )


def load_question(
    consultation_directory: Path, question_directory: str
) -> tuple[str, pd.DataFrame]:
    """Load one question and its free-text responses from local pipeline inputs.

    Args:
        consultation_directory: Local root of the downloaded consultation data.
        question_directory: Name of the question directory beneath ``inputs``.

    Returns:
        The question text and a DataFrame whose response columns use ThemeFinder's
        expected names.
    """
    question_path = consultation_directory / "inputs" / question_directory / "question.json"
    responses_path = consultation_directory / "inputs" / question_directory / "responses.jsonl"

    with question_path.open() as question_file:
        question = json.load(question_file)["question_text"]

    with responses_path.open() as responses_file:
        responses = [json.loads(line) for line in responses_file]

    responses_df = pd.DataFrame(responses).rename(
        columns={"themefinder_id": "response_id", "text": "response"}
    )
    return question, responses_df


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


async def process_question(
    consultation_directory: Path,
    consultation_code: str,
    question_directory: str,
    llm: OpenAILLM,
    output_directory: Path,
) -> None:
    """Find themes for one question and write them under ``output_directory``.

    Raises on failure so each caller decides whether one bad question stops the run.
    """
    question, responses_df = load_question(consultation_directory, question_directory)
    refined = await generate_themes(question, responses_df, llm)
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

    question_output = output_directory / question_directory
    if not question_output.exists():
        question_output.mkdir(parents=True)
        logger.info(
            "Created outputs directory at: {output_directory}",
            output_directory=str(question_output),
        )
    (question_output / "clustered_themes.json").write_text(
        ThemeNodeList(theme_nodes=themes).model_dump_json()
    )
    _send_quality_notification(consultation_code, question_directory, themes)


async def process_consultation(
    consultation_directory: Path, consultation_code: str, model_name: str, run_date: str
) -> tuple[Path, list[str]]:
    """Generate and validate themes for every free-text question in a consultation.

    Closed and multiple-choice questions are skipped. Each successful question is
    written beneath the run-specific output directory and receives a quality
    notification. Processing continues after a question failure, and successful
    outputs remain available for upload after all questions have been attempted.

    Args:
        consultation_directory: Local root of the downloaded consultation data.
        consultation_code: Code identifying the consultation in logs and notifications.
        model_name: LLM Gateway model used by ThemeFinder.
        run_date: Unique prefix identifying this find-themes run.

    Returns:
        The local run-specific directory containing per-question output files, and
        the names of the question directories that failed and were skipped.
    """
    llm = _make_llm(model_name)
    output_directory = consultation_directory / "outputs" / "sign_off" / run_date
    skipped_questions: list[str] = []

    for question_path in sorted((consultation_directory / "inputs").iterdir()):
        if not question_path.is_dir() or "question" not in question_path.name:
            logger.info(
                "Skipping input entry {input_path}: not a question directory",
                input_path=str(question_path),
            )
            continue
        with structlog.contextvars.bound_contextvars(question_id=question_path.name):
            # Closed and multiple-choice questions have no free-text responses to find
            # themes in, so skip them rather than raising a FileNotFoundError.
            responses_path = question_path / "responses.jsonl"
            if not responses_path.exists():
                logger.info(
                    "Skipping closed question {question_id}", question_id=question_path.name
                )
                continue
            try:
                await process_question(
                    consultation_directory,
                    consultation_code,
                    question_path.name,
                    llm,
                    output_directory,
                )
            except Exception:
                logger.exception(
                    "Failed to find themes for {question_id}", question_id=question_path.name
                )
                skipped_questions.append(question_path.name)

    if skipped_questions:
        logger.warning(
            "Skipped questions: {skipped_questions}",
            skipped_questions=skipped_questions,
        )
    return output_directory, skipped_questions


def find_themes(consultation_code: str, model_name: str) -> PipelineRun:
    """Run theme discovery locally in the worker and upload its outputs to S3.

    Inputs are downloaded into a temporary directory and removed after processing.
    Each invocation uses a unique timestamp prefix so retries cannot import stale
    output from an earlier run.

    Args:
        consultation_code: Code identifying the consultation and its S3 data.
        model_name: LLM Gateway model used by ThemeFinder.

    Returns:
        The unique S3 run prefix containing the uploaded outputs and the skipped questions.
    """
    # A unique run prefix prevents retries from importing stale files from an earlier run.
    run_date = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d_%H-%M-%S-%f")
    with tempfile.TemporaryDirectory(prefix=f"find-themes-{consultation_code}-") as temporary:
        consultation_directory = Path(temporary) / consultation_code
        download_consultation_inputs(consultation_code, consultation_directory)
        output_directory, skipped_questions = asyncio.run(
            process_consultation(consultation_directory, consultation_code, model_name, run_date)
        )
        upload_find_themes_outputs(consultation_code, run_date, output_directory)
    return PipelineRun(run_date=run_date, skipped_questions=skipped_questions)


def find_themes_for_question(
    consultation_code: str, question_directory: str, model_name: str, run_date: str
) -> None:
    """Run theme discovery for one question so questions can run as separate jobs.

    Takes ``run_date`` from the caller so every question of a run shares one S3 prefix.
    Raises on failure; the calling job decides how that affects the run.
    """
    with tempfile.TemporaryDirectory(
        prefix=f"find-themes-{consultation_code}-{question_directory}-"
    ) as temporary:
        consultation_directory = Path(temporary) / consultation_code
        download_question_inputs(consultation_code, consultation_directory, question_directory)
        output_directory = consultation_directory / "outputs" / "sign_off" / run_date
        with structlog.contextvars.bound_contextvars(question_id=question_directory):
            # The export omits question.json/responses.jsonl when no row has usable text; nothing to find then.
            if not all((consultation_directory / "inputs" / question_directory / file).exists()
                       for file in ["responses.jsonl", "question.json"]):
                logger.warning(
                    "Skipping question {question_id}: no question or responses to analyse",
                    question_id=question_directory,
                )
                return
            asyncio.run(
                process_question(
                    consultation_directory,
                    consultation_code,
                    question_directory,
                    _make_llm(model_name),
                    output_directory,
                )
            )
        upload_find_themes_outputs(consultation_code, run_date, output_directory)

import asyncio
import datetime
import json
import os
import tempfile
from pathlib import Path

import boto3
import pandas as pd
import structlog
from django.conf import settings
from themefinder.llm import OpenAILLM
from themefinder.tasks import detail_detection, theme_mapping

from data_pipeline.models import PipelineRun

logger = settings.LOGGER

BASE_PREFIX = "app_data/consultations"


def download_consultation_inputs(consultation_code: str, destination: Path) -> None:
    """Recursively download a consultation's assign-themes inputs from S3.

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
            logger.info(
                "Downloaded {key} to {local_path}",
                key=key,
                local_path=str(local_path),
            )


def upload_assign_themes_outputs(
    consultation_code: str, run_date: str, output_directory: Path
) -> None:
    """Recursively upload generated assignment files to the matching S3 run prefix.

    Args:
        consultation_code: Code identifying the consultation's S3 prefix.
        run_date: Unique prefix identifying this assign-themes run.
        output_directory: Local directory containing per-question output files.
    """
    s3 = boto3.client("s3")
    for local_path in output_directory.rglob("*"):
        if not local_path.is_file():
            continue
        relative_path = local_path.relative_to(output_directory)
        key = f"{BASE_PREFIX}/{consultation_code}/outputs/mapping/{run_date}/{relative_path}"
        with local_path.open("rb") as output_file:
            s3.put_object(
                Bucket=settings.AWS_BUCKET_NAME,
                Key=key,
                Body=output_file,
                ExpectedBucketOwner=settings.AWS_ACCOUNT_ID,
            )
        logger.info(
            "Uploaded {local_path} to s3://{bucket}/{key}",
            local_path=str(local_path),
            bucket=settings.AWS_BUCKET_NAME,
            key=key,
        )


def load_question(
    consultation_directory: Path, question_directory: str
) -> tuple[str, pd.DataFrame, pd.DataFrame]:
    """Load question, response, and theme data from local pipeline inputs.

    Args:
        consultation_directory: Base directory of the consultation.
        question_directory: Directory containing question-specific data.

    Returns:
        The question text, responses DataFrame, and themes DataFrame.
    """
    input_directory = consultation_directory / "inputs" / question_directory
    question_path = input_directory / "question.json"
    responses_path = input_directory / "responses.jsonl"
    themes_path = input_directory / "themes.csv"

    with question_path.open() as question_file:
        question = json.load(question_file)["question_text"]

    # Read JSONL file line by line.
    with responses_path.open() as responses_file:
        responses = [json.loads(line) for line in responses_file]
    responses_df = pd.DataFrame(responses).rename(
        columns={"themefinder_id": "response_id", "text": "response"}
    )

    themes_df = pd.read_csv(themes_path)
    themes_df["topic_id"] = [chr(65 + index) for index in range(len(themes_df))]
    themes_df["topic"] = themes_df["Theme Name"] + ": " + themes_df["Theme Description"]
    return question, responses_df, themes_df


async def process_question(
    consultation_directory: Path,
    question_directory: str,
    output_directory: Path,
    llm,
) -> None:
    """Assign themes and detect evidence-rich responses for one question."""
    question, responses_df, themes_df = load_question(
        consultation_directory, question_directory
    )

    detail_df, _ = await detail_detection(responses_df, llm, question=question)
    detail_df = detail_df[["response_id", "evidence_rich"]].rename(
        columns={"response_id": "themefinder_id"}
    )
    detail_df.to_json(
        output_directory / "detail_detection.jsonl",
        orient="records",
        lines=True,
    )

    mapped_df, _ = await theme_mapping(
        responses_df,
        llm,
        refined_themes_df=themes_df[["topic_id", "topic"]],
        question=question,
    )
    mapped_df = mapped_df[["response_id", "labels"]].rename(
        columns={"response_id": "themefinder_id", "labels": "theme_keys"}
    )
    mapped_df.to_json(
        output_directory / "mapping.jsonl",
        orient="records",
        lines=True,
    )

    output_themes = themes_df[["topic_id", "Theme Name", "Theme Description"]].copy()
    output_themes.columns = ["theme_key", "theme_name", "theme_description"]
    output_themes.to_json(output_directory / "themes.json", orient="records")


async def process_consultation(
    consultation_directory: Path, model_name: str, run_date: str
) -> tuple[Path, list[str]]:
    """Process all question directories and generate assignment outputs.

    Creates the following output structure::

        consultation_directory/
          outputs/
            mapping/
              run_date/
                question_part_N/

    Args:
        consultation_directory: Directory containing consultation inputs.
        model_name: Language model identifier used for processing.
        run_date: Unique prefix identifying this assign-themes run.

    Returns:
        The local run-specific output directory, and the names of the question
        directories that failed and were skipped.
    """
    llm = OpenAILLM(
        model=model_name,
        request_kwargs={"temperature": 0},
        base_url=os.environ["LLM_GATEWAY_URL"],
        api_key=os.environ["LITELLM_CONSULT_OPENAI_API_KEY"],
    )
    output_directory = consultation_directory / "outputs" / "mapping" / run_date
    skipped_questions: list[str] = []

    for question_path in sorted((consultation_directory / "inputs").iterdir()):
        if not question_path.is_dir() or "question" not in question_path.name:
            logger.info(
                "Skipping input entry {input_path}: not a question directory",
                input_path=str(question_path),
            )
            continue
        if not (question_path / "responses.jsonl").exists():
            logger.info(
                "Skipping closed question {question_id}", question_id=question_path.name
            )
            continue
        if not (question_path / "themes.csv").exists():
            logger.info(
                "Skipping question {question_id}: no themes to assign",
                question_id=question_path.name,
            )
            continue

        with structlog.contextvars.bound_contextvars(question_id=question_path.name):
            logger.info("Processing {question_id}...", question_id=question_path.name)
            try:
                question_output = output_directory / question_path.name
                question_output.mkdir(parents=True, exist_ok=True)
                logger.info(
                    "Created outputs directory at: {output_directory}",
                    output_directory=str(question_output),
                )
                await process_question(
                    consultation_directory,
                    question_path.name,
                    question_output,
                    llm,
                )
                logger.info(
                    "Completed processing {question_id}, saved to {output_directory}",
                    question_id=question_path.name,
                    output_directory=str(question_output),
                )
            except Exception:
                logger.exception(
                    "Error processing {question_id}", question_id=question_path.name
                )
                skipped_questions.append(question_path.name)

    if skipped_questions:
        logger.warning(
            "Skipped questions: {skipped_questions}",
            skipped_questions=skipped_questions,
        )
    return output_directory, skipped_questions


def assign_themes(consultation_code: str, model_name: str) -> PipelineRun:
    """Run theme assignment in the worker and upload its outputs to S3.

    Inputs are downloaded into a temporary directory and removed after processing.
    A unique timestamp prefix prevents retries from importing stale output from an
    earlier run.

    Args:
        consultation_code: Code identifying the consultation and its S3 data.
        model_name: Language model identifier used for processing.

    Returns:
        The unique S3 run prefix containing the uploaded outputs and the skipped questions.
    """
    run_date = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d_%H-%M-%S-%f")
    with tempfile.TemporaryDirectory(prefix=f"assign-themes-{consultation_code}-") as temporary:
        consultation_directory = Path(temporary) / consultation_code
        download_consultation_inputs(consultation_code, consultation_directory)
        output_directory, skipped_questions = asyncio.run(
            process_consultation(consultation_directory, model_name, run_date)
        )
        upload_assign_themes_outputs(consultation_code, run_date, output_directory)
    return PipelineRun(run_date=run_date, skipped_questions=skipped_questions)

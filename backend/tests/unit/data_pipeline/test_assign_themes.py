import asyncio
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

from data_pipeline.assign_themes import (
    load_question,
    process_consultation,
    upload_assign_themes_outputs,
)


@patch("data_pipeline.assign_themes.boto3")
@patch("data_pipeline.assign_themes.settings")
def test_upload_assign_themes_outputs_preserves_s3_contract(settings, boto3, tmp_path: Path):
    settings.AWS_BUCKET_NAME = "bucket"
    settings.AWS_ACCOUNT_ID = "123456789012"
    output = tmp_path / "outputs"
    question = output / "question_part_1"
    question.mkdir(parents=True)
    (question / "mapping.jsonl").write_text('{"themefinder_id": 1, "theme_keys": ["A"]}\n')
    client = Mock()
    boto3.client.return_value = client

    upload_assign_themes_outputs("consultation-code", "run-date", output)

    call = client.put_object.call_args.kwargs
    assert call["Bucket"] == "bucket"
    assert call["Key"] == (
        "app_data/consultations/consultation-code/outputs/mapping/"
        "run-date/question_part_1/mapping.jsonl"
    )
    assert call["ExpectedBucketOwner"] == "123456789012"


def test_load_question_preserves_mapping_input_contract(tmp_path: Path):
    question_directory = tmp_path / "inputs" / "question_part_1"
    question_directory.mkdir(parents=True)
    (question_directory / "question.json").write_text(
        json.dumps({"question_text": "What should change?"})
    )
    (question_directory / "responses.jsonl").write_text(
        json.dumps({"themefinder_id": 7, "text": "Improve access"}) + "\n"
    )
    (question_directory / "themes.csv").write_text(
        "Theme Name,Theme Description\nAccess,Improving access\n"
    )

    question, responses, themes = load_question(tmp_path, "question_part_1")

    assert question == "What should change?"
    assert responses.to_dict(orient="records") == [
        {"response_id": 7, "response": "Improve access"}
    ]
    assert themes[["topic_id", "topic"]].to_dict(orient="records") == [
        {"topic_id": "A", "topic": "Access: Improving access"}
    ]


def test_process_consultation_writes_existing_output_contract(tmp_path: Path):
    question_directory = tmp_path / "inputs" / "question_part_1"
    question_directory.mkdir(parents=True)
    (question_directory / "responses.jsonl").touch()
    (question_directory / "themes.csv").touch()
    responses = pd.DataFrame([{"response_id": 7, "response": "Improve access"}])
    themes = pd.DataFrame(
        [
            {
                "topic_id": "A",
                "topic": "Access: Improving access",
                "Theme Name": "Access",
                "Theme Description": "Improving access",
            }
        ]
    )
    details = pd.DataFrame([{"response_id": 7, "evidence_rich": "YES"}])
    mappings = pd.DataFrame([{"response_id": 7, "labels": ["A"]}])

    with (
        patch("data_pipeline.assign_themes.OpenAILLM"),
        patch(
            "data_pipeline.assign_themes.load_question",
            return_value=("Question", responses, themes),
        ),
        patch("data_pipeline.assign_themes.detail_detection", return_value=(details, Mock())),
        patch("data_pipeline.assign_themes.theme_mapping", return_value=(mappings, Mock())),
    ):
        output_directory, skipped_questions = asyncio.run(
            process_consultation(tmp_path, "gpt-4.1", "run-date")
        )

    assert skipped_questions == []
    question_output = output_directory / "question_part_1"
    assert json.loads((question_output / "themes.json").read_text()) == [
        {
            "theme_key": "A",
            "theme_name": "Access",
            "theme_description": "Improving access",
        }
    ]
    assert (question_output / "mapping.jsonl").read_text().strip() == (
        '{"themefinder_id":7,"theme_keys":["A"]}'
    )
    assert (question_output / "detail_detection.jsonl").read_text().strip() == (
        '{"themefinder_id":7,"evidence_rich":"YES"}'
    )


def test_process_consultation_preserves_successful_outputs_when_a_question_fails(tmp_path: Path):
    inputs = tmp_path / "inputs"
    failed_question = inputs / "question_part_1"
    successful_question = inputs / "question_part_2"
    failed_question.mkdir(parents=True)
    successful_question.mkdir()
    for question in (failed_question, successful_question):
        (question / "responses.jsonl").touch()
        (question / "themes.csv").touch()

    async def process_question(_, question_directory, output_directory, __):
        if question_directory == failed_question.name:
            raise RuntimeError("LLM unavailable")
        (output_directory / "mapping.jsonl").write_text("{}\n")

    with (
        patch("data_pipeline.assign_themes.OpenAILLM"),
        patch("data_pipeline.assign_themes.process_question", side_effect=process_question),
        patch("data_pipeline.assign_themes.logger") as logger,
    ):
        output_directory, skipped_questions = asyncio.run(
            process_consultation(tmp_path, "gpt-4.1", "run-date")
        )

    assert skipped_questions == [failed_question.name]
    assert not (output_directory / failed_question.name / "mapping.jsonl").exists()
    assert (output_directory / successful_question.name / "mapping.jsonl").exists()
    logger.warning.assert_called_once_with(
        "Skipped questions: {skipped_questions}",
        skipped_questions=[failed_question.name],
    )

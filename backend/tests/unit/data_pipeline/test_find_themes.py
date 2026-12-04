import asyncio
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

from data_pipeline.find_themes import process_consultation, upload_find_themes_outputs


@patch("data_pipeline.find_themes.boto3")
@patch("data_pipeline.find_themes.settings")
def test_upload_find_themes_outputs_preserves_s3_contract(settings, boto3, tmp_path: Path):
    settings.AWS_BUCKET_NAME = "bucket"
    settings.AWS_ACCOUNT_ID = "123456789012"
    output = tmp_path / "outputs"
    question = output / "question_part_1"
    question.mkdir(parents=True)
    (question / "clustered_themes.json").write_text('{"theme_nodes": []}')
    client = Mock()
    boto3.client.return_value = client

    upload_find_themes_outputs("consultation-code", "2026-11-23", output)

    call = client.put_object.call_args.kwargs
    assert call["Bucket"] == "bucket"
    assert call["Key"] == (
        "app_data/consultations/consultation-code/outputs/sign_off/"
        "2026-11-23/question_part_1/clustered_themes.json"
    )
    assert call["ExpectedBucketOwner"] == "123456789012"


def test_process_consultation_preserves_successful_outputs_when_a_question_fails(tmp_path: Path):
    inputs = tmp_path / "inputs"
    failed_question = inputs / "question_part_1"
    successful_question = inputs / "question_part_2"
    failed_question.mkdir(parents=True)
    successful_question.mkdir()
    (failed_question / "responses.jsonl").touch()
    (successful_question / "responses.jsonl").touch()
    refined_themes = pd.DataFrame(
        [
            {
                "topic": "Theme: Description",
                "topic_id": "theme-1",
                "source_topic_count": 1,
            }
        ]
    )

    with (
        patch("data_pipeline.find_themes.OpenAILLM") as openai_llm,
        patch("data_pipeline.find_themes.load_question", return_value=("Question", Mock())),
        patch(
            "data_pipeline.find_themes.generate_themes",
            side_effect=[RuntimeError("LLM unavailable"), refined_themes],
        ),
        patch("data_pipeline.find_themes._send_quality_notification"),
        patch("data_pipeline.find_themes.logger") as logger,
    ):
        output_directory = asyncio.run(
            process_consultation(
                tmp_path,
                "consultation-code",
                "gpt-4.1",
                {"temperature": 0},
                "run-date",
            )
        )

    assert openai_llm.call_args.kwargs["request_kwargs"] == {"temperature": 0}
    assert not (output_directory / failed_question.name).exists()
    assert (output_directory / successful_question.name / "clustered_themes.json").exists()
    logger.warning.assert_called_once_with(
        "Skipped questions: {skipped_questions}",
        skipped_questions=[failed_question.name],
    )

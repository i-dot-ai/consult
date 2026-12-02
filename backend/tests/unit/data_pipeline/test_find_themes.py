import asyncio
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import pytest

from data_pipeline.find_themes import (
    download_question_inputs,
    find_themes_for_question,
    process_question,
    upload_find_themes_outputs,
)


@patch("data_pipeline.find_themes.boto3")
@patch("data_pipeline.find_themes.settings")
def test_download_question_inputs_is_limited_to_one_question(settings, boto3, tmp_path: Path):
    settings.AWS_BUCKET_NAME = "bucket"
    settings.AWS_ACCOUNT_ID = "123456789012"
    paginator = boto3.client.return_value.get_paginator.return_value
    paginator.paginate.return_value = []

    download_question_inputs("code", tmp_path, "question_part_2")

    assert paginator.paginate.call_args.kwargs["Prefix"] == (
        "app_data/consultations/code/inputs/question_part_2/"
    )


def test_process_question_writes_themes_for_that_question_only(tmp_path: Path):
    refined_themes = pd.DataFrame(
        [{"topic": "Theme: Description", "topic_id": "theme-1", "source_topic_count": 1}]
    )
    with (
        patch("data_pipeline.find_themes.load_question", return_value=("Question", Mock())),
        patch("data_pipeline.find_themes.generate_themes", return_value=refined_themes),
        patch("data_pipeline.find_themes._send_quality_notification") as notify,
        patch("data_pipeline.find_themes.logger"),
    ):
        asyncio.run(process_question(tmp_path, "code", "question_part_1", Mock(), tmp_path / "out"))

    assert (tmp_path / "out" / "question_part_1" / "clustered_themes.json").exists()
    notify.assert_called_once()


def test_process_question_raises_so_the_caller_can_decide(tmp_path: Path):
    with (
        patch("data_pipeline.find_themes.load_question", return_value=("Question", Mock())),
        patch("data_pipeline.find_themes.generate_themes", side_effect=RuntimeError("boom")),
        pytest.raises(RuntimeError, match="boom"),
    ):
        asyncio.run(process_question(tmp_path, "code", "question_part_1", Mock(), tmp_path / "out"))


def _fake_download(*, with_responses: bool):
    """Stand-in for the S3 download that lays out one question's inputs locally."""

    def download(consultation_code, destination, question_directory):
        question = destination / "inputs" / question_directory
        question.mkdir(parents=True)
        if with_responses:
            (question / "responses.jsonl").touch()

    return download


def test_find_themes_for_question_downloads_and_uploads_only_that_question():
    with (
        patch(
            "data_pipeline.find_themes.download_question_inputs",
            side_effect=_fake_download(with_responses=True),
        ) as download,
        patch("data_pipeline.find_themes.process_question") as process,
        patch("data_pipeline.find_themes._make_llm"),
        patch("data_pipeline.find_themes.upload_find_themes_outputs") as upload,
    ):
        find_themes_for_question("code", "question_part_3", "gpt-4.1", "run-date")

    assert download.call_args.args[0] == "code"
    assert download.call_args.args[2] == "question_part_3"
    assert process.call_args.args[2] == "question_part_3"
    assert upload.call_args.args[:2] == ("code", "run-date")


def test_find_themes_for_question_skips_a_question_without_responses():
    with (
        patch(
            "data_pipeline.find_themes.download_question_inputs",
            side_effect=_fake_download(with_responses=False),
        ),
        patch("data_pipeline.find_themes.process_question") as process,
        patch("data_pipeline.find_themes.upload_find_themes_outputs") as upload,
        patch("data_pipeline.find_themes.logger"),
    ):
        find_themes_for_question("code", "question_part_3", "gpt-4.1", "run-date")

    process.assert_not_called()
    upload.assert_not_called()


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

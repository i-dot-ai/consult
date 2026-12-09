import asyncio
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import pytest

from data_pipeline.find_themes import (
    download_question_inputs,
    find_themes_for_question,
    process_consultation,
    process_question,
    upload_find_themes_outputs,
)


def _refined_themes(count: int = 1) -> pd.DataFrame:
    """Refined themes shaped like generate_themes output; over 20 triggers clustering."""
    return pd.DataFrame(
        [
            {
                "topic": f"Theme {i}: Description {i}",
                "topic_id": f"theme-{i}",
                "source_topic_count": 1,
            }
            for i in range(count)
        ]
    )


# A recognisable clustering result, so the written file shows whether clustering ran.
CLUSTERED = pd.DataFrame(
    [
        {
            "topic_id": "A",
            "topic_label": "Clustered",
            "topic_description": "Merged themes",
            "source_topic_count": 21,
            "parent_id": "0",
            "children": [],
        }
    ]
)


@pytest.fixture
def offline_question():
    """Stub out reading inputs and the Slack notification; yields the notification mock."""
    with (
        patch("data_pipeline.find_themes.load_question", return_value=("Question", Mock())),
        patch("data_pipeline.find_themes._send_quality_notification") as notify,
    ):
        yield notify


def _written_themes(output_directory: Path, question_directory: str) -> list[dict]:
    path = output_directory / question_directory / "clustered_themes.json"
    return json.loads(path.read_text())["theme_nodes"]


@patch("data_pipeline.find_themes.boto3")
@patch("data_pipeline.find_themes.settings")
def test_download_question_inputs_copies_only_pipeline_files(settings, boto3, tmp_path: Path):
    settings.AWS_BUCKET_NAME = "bucket"
    settings.AWS_ACCOUNT_ID = "123456789012"
    prefix = "app_data/consultations/code/inputs/question_part_1"
    should_be_downloaded = ["question.json", "responses.jsonl", "themes.csv"]
    should_not_be_downloaded = ["notes.txt", "export.xlsx"]
    client = boto3.client.return_value
    paginate = client.get_paginator.return_value.paginate
    paginate.return_value = [
        {
            "Contents": [
                {"Key": f"{prefix}/{name}"}
                for name in should_be_downloaded + should_not_be_downloaded
            ]
        }
    ]

    download_question_inputs("code", tmp_path, "question_part_1")

    paginate.assert_called_once_with(
        Bucket="bucket", Prefix=f"{prefix}/", ExpectedBucketOwner="123456789012"
    )
    downloaded = {call.args[1]: call.args[2] for call in client.download_file.call_args_list}
    assert downloaded == {
        f"{prefix}/{name}": str(tmp_path / "inputs/question_part_1" / name)
        for name in should_be_downloaded
    }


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


def test_process_consultation_preserves_successful_outputs_when_a_question_fails(
    tmp_path: Path, offline_question
):
    inputs = tmp_path / "inputs"
    failed_question = inputs / "question_part_1"
    successful_question = inputs / "question_part_2"
    failed_question.mkdir(parents=True)
    successful_question.mkdir()
    (failed_question / "responses.jsonl").touch()
    (successful_question / "responses.jsonl").touch()

    with (
        patch("data_pipeline.find_themes.OpenAILLM"),
        patch(
            "data_pipeline.find_themes.generate_themes",
            side_effect=[RuntimeError("LLM unavailable"), _refined_themes()],
        ),
        patch("data_pipeline.find_themes.logger") as logger,
    ):
        output_directory, skipped_questions = asyncio.run(
            process_consultation(tmp_path, "consultation-code", "gpt-4.1", "run-date")
        )

    assert skipped_questions == [failed_question.name]
    assert not (output_directory / failed_question.name).exists()
    assert (output_directory / successful_question.name / "clustered_themes.json").exists()
    logger.warning.assert_called_once_with(
        "Skipped questions: {skipped_questions}",
        skipped_questions=[failed_question.name],
    )


def test_process_question_writes_and_notifies_its_themes_only(tmp_path: Path, offline_question):
    output = tmp_path / "out"
    with patch("data_pipeline.find_themes.generate_themes", return_value=_refined_themes()):
        asyncio.run(process_question(tmp_path, "code", "question_part_1", Mock(), output))

    assert [path.name for path in output.iterdir()] == ["question_part_1"]
    written = _written_themes(output, "question_part_1")
    assert [
        (node["topic_id"], node["topic_label"], node["topic_description"], node["parent_id"])
        for node in written
    ] == [("theme-0", "Theme 0", " Description 0", "0")]
    offline_question.assert_called_once()
    code, question_directory, themes = offline_question.call_args.args
    assert (code, question_directory) == ("code", "question_part_1")
    assert [theme.model_dump(mode="json") for theme in themes] == written


@pytest.mark.parametrize(
    ("theme_count", "expected_ids"),
    [(20, [f"theme-{i}" for i in range(20)]), (21, ["A"])],
)
def test_process_question_clusters_only_more_than_twenty_themes(
    tmp_path: Path, offline_question, theme_count, expected_ids
):
    with (
        patch(
            "data_pipeline.find_themes.generate_themes",
            return_value=_refined_themes(theme_count),
        ),
        patch("data_pipeline.find_themes.cluster_themes", return_value=CLUSTERED),
    ):
        asyncio.run(process_question(tmp_path, "code", "question_part_1", Mock(), tmp_path))

    written_ids = [node["topic_id"] for node in _written_themes(tmp_path, "question_part_1")]
    assert written_ids == expected_ids


def test_process_question_keeps_unclustered_themes_when_clustering_fails(
    tmp_path: Path, offline_question
):
    with (
        patch("data_pipeline.find_themes.generate_themes", return_value=_refined_themes(21)),
        patch("data_pipeline.find_themes.cluster_themes", return_value=None),
    ):
        asyncio.run(process_question(tmp_path, "code", "question_part_1", Mock(), tmp_path))

    assert [node["topic_id"] for node in _written_themes(tmp_path, "question_part_1")] == [
        f"theme-{i}" for i in range(21)
    ]


def test_process_question_raises_so_the_caller_can_decide(tmp_path: Path, offline_question):
    with (
        patch("data_pipeline.find_themes.generate_themes", side_effect=RuntimeError("boom")),
        pytest.raises(RuntimeError, match="boom"),
    ):
        asyncio.run(process_question(tmp_path, "code", "question_part_1", Mock(), tmp_path / "out"))


def _fake_download(*, with_responses: bool):
    """Stand-in for the S3 download that lays out one question's inputs locally."""

    def download(consultation_code, destination, question_directory):
        question = destination / "inputs" / question_directory
        question.mkdir(parents=True)
        (question / "question.json").touch()
        if with_responses:
            (question / "responses.jsonl").touch()

    return download


@patch("data_pipeline.find_themes.boto3")
@patch("data_pipeline.find_themes.settings")
def test_find_themes_for_question_uploads_its_themes_under_the_run(
    settings, boto3, offline_question
):
    """A wrong upload path fails silently later (the import tolerates missing files)."""
    with (
        patch(
            "data_pipeline.find_themes.download_question_inputs",
            side_effect=_fake_download(with_responses=True),
        ),
        patch("data_pipeline.find_themes._make_llm"),
        patch("data_pipeline.find_themes.generate_themes", return_value=_refined_themes()),
    ):
        find_themes_for_question("code", "question_part_3", "gpt-4.1", "run-date")

    keys = [call.kwargs["Key"] for call in boto3.client.return_value.put_object.call_args_list]
    assert keys == [
        "app_data/consultations/code/outputs/sign_off/run-date/question_part_3/clustered_themes.json"
    ]


@patch("data_pipeline.find_themes.boto3")
@patch("data_pipeline.find_themes.settings")
def test_find_themes_for_question_skips_a_question_without_responses(settings, boto3):
    with patch(
        "data_pipeline.find_themes.download_question_inputs",
        side_effect=_fake_download(with_responses=False),
    ):
        find_themes_for_question("code", "question_part_3", "gpt-4.1", "run-date")

    boto3.client.return_value.put_object.assert_not_called()

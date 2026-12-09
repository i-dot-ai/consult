from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest
from themefinder.models import ThemeNode

from consultations.models import CandidateTheme, Respondent, Response
from data_pipeline.find_themes import (
    cluster_themes,
    find_themes_for_question,
    process_question,
)
from factories import QuestionFactory


def create_response(question, themefinder_id, text):
    respondent = Respondent.objects.create(
        consultation=question.consultation, themefinder_id=themefinder_id
    )
    return Response.objects.create(question=question, respondent=respondent, text=text)


def theme_node(topic_id="A", name="Access", description="Improving access"):
    return ThemeNode(
        topic_id=topic_id,
        topic_label=name,
        topic_description=description,
        source_topic_count=1,
        parent_id="0",
        children=[],
    )


@pytest.mark.django_db
def test_find_themes_for_question_reads_and_persists_database_rows():
    question = QuestionFactory(number=1)
    create_response(question, 10, "Improve access")

    with (
        patch("data_pipeline.find_themes.create_llm"),
        patch(
            "data_pipeline.find_themes.process_question",
            new=AsyncMock(return_value=[theme_node()]),
        ) as process,
        patch("data_pipeline.find_themes._send_quality_notification"),
    ):
        find_themes_for_question(question.id, "gpt-4.1")

    responses = process.await_args.args[1]
    assert responses.to_dict("records") == [{"response_id": 10, "response": "Improve access"}]
    assert CandidateTheme.objects.filter(question=question, name="Access").exists()


@pytest.mark.django_db
def test_find_themes_for_question_skips_question_without_usable_responses():
    question = QuestionFactory(number=1)

    with patch("data_pipeline.find_themes.process_question") as process:
        find_themes_for_question(question.id, "gpt-4.1")

    process.assert_not_called()


@pytest.mark.django_db
def test_find_themes_for_question_keeps_persisted_result_when_notification_fails():
    question = QuestionFactory(number=1)
    create_response(question, 10, "Improve access")

    with (
        patch("data_pipeline.find_themes.create_llm"),
        patch(
            "data_pipeline.find_themes.process_question",
            new=AsyncMock(return_value=[theme_node()]),
        ),
        patch(
            "data_pipeline.find_themes._send_quality_notification",
            side_effect=RuntimeError("Slack unavailable"),
        ),
    ):
        find_themes_for_question(question.id, "gpt-4.1")

    assert CandidateTheme.objects.filter(question=question, name="Access").exists()


@pytest.mark.asyncio
async def test_process_question_clusters_only_more_than_twenty_themes():
    question = QuestionFactory.build()
    responses = pd.DataFrame([{"response_id": 1, "response": "Response"}])
    refined = pd.DataFrame(
        [
            {
                "topic": f"Theme {index}: Description",
                "topic_id": str(index),
                "source_topic_count": 1,
            }
            for index in range(21)
        ]
    )
    clustered = pd.DataFrame([theme_node().model_dump()])

    with (
        patch("data_pipeline.find_themes.generate_themes", new=AsyncMock(return_value=refined)),
        patch("data_pipeline.find_themes.cluster_themes", new=AsyncMock(return_value=clustered)),
    ):
        themes = await process_question(question, responses, object())

    assert themes[0].topic_id == "A"


@pytest.mark.asyncio
async def test_cluster_themes_returns_none_after_retries():
    refined = pd.DataFrame(
        [{"topic": "Theme: Description", "topic_id": "A", "source_topic_count": 1}]
    )
    with patch(
        "data_pipeline.find_themes.ThemeClusteringAgent.cluster_themes",
        new=AsyncMock(side_effect=RuntimeError("LLM unavailable")),
    ) as cluster:
        result = await cluster_themes(refined, object())

    assert result is None
    assert cluster.await_count == 3

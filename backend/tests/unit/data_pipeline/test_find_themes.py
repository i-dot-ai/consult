from unittest.mock import AsyncMock, patch

import pytest
from themefinder.models import ThemeNode

from consultations.models import CandidateTheme, Consultation, Respondent, Response
from data_pipeline.find_themes import find_themes
from factories import ConsultationFactory, QuestionFactory


def create_response(question, themefinder_id, text):
    respondent = Respondent.objects.create(
        consultation=question.consultation,
        themefinder_id=themefinder_id,
    )
    return Response.objects.create(question=question, respondent=respondent, text=text)


def theme_node(topic_id, name, description):
    return ThemeNode(
        topic_id=topic_id,
        topic_label=name,
        topic_description=description,
        source_topic_count=1,
        parent_id="0",
        children=[],
    )


@pytest.mark.django_db
def test_find_themes_persists_each_question_before_processing_the_next():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    first_question = QuestionFactory(consultation=consultation, number=1)
    second_question = QuestionFactory(consultation=consultation, number=2)
    create_response(first_question, 1, "Improve access")
    create_response(second_question, 2, "Reduce cost")

    with (
        patch("data_pipeline.find_themes._llm"),
        patch(
            "data_pipeline.find_themes._find_themes_for_question",
            new=AsyncMock(
                side_effect=[
                    [theme_node("A", "Access", "Improving access")],
                    RuntimeError("LLM unavailable"),
                ]
            ),
        ),
        patch("data_pipeline.find_themes._send_quality_notification"),
        pytest.raises(RuntimeError, match="Failed to find themes for questions"),
    ):
        find_themes(consultation, consultation.model_name)

    theme = CandidateTheme.objects.get(question=first_question)
    consultation.refresh_from_db()
    assert consultation.timestamp is not None
    assert theme.name == "Access"
    assert theme.description == "Improving access"
    assert theme.approximate_frequency == 1
    assert not CandidateTheme.objects.filter(question=second_question).exists()

    with (
        patch("data_pipeline.find_themes._llm"),
        patch(
            "data_pipeline.find_themes._find_themes_for_question",
            new=AsyncMock(return_value=[theme_node("B", "Cost", "Reducing cost")]),
        ) as process,
        patch("data_pipeline.find_themes._send_quality_notification"),
    ):
        find_themes(consultation, consultation.model_name)

    process.assert_awaited_once()
    assert CandidateTheme.objects.filter(question=second_question, name="Cost").exists()


@pytest.mark.django_db
def test_find_themes_keeps_persisted_result_when_quality_notification_fails():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    create_response(question, 1, "Improve access")

    with (
        patch("data_pipeline.find_themes._llm"),
        patch(
            "data_pipeline.find_themes._find_themes_for_question",
            new=AsyncMock(return_value=[theme_node("A", "Access", "Improving access")]),
        ),
        patch(
            "data_pipeline.find_themes._send_quality_notification",
            side_effect=RuntimeError("Slack unavailable"),
        ),
    ):
        find_themes(consultation, consultation.model_name)

    assert CandidateTheme.objects.filter(question=question, name="Access").exists()

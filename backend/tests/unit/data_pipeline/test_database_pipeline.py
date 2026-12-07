import datetime
from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest
from themefinder.models import ThemeNode

from consultations.models import (
    CandidateTheme,
    CandidateThemeResponse,
    Consultation,
    Respondent,
    Response,
    ResponseAnnotation,
    SelectedTheme,
)
from data_pipeline.database_pipeline import assign_themes, find_themes
from factories import ConsultationFactory, QuestionFactory


def create_response(question, themefinder_id, text):
    respondent = Respondent.objects.create(
        consultation=question.consultation,
        themefinder_id=themefinder_id,
    )
    return Response.objects.create(question=question, respondent=respondent, text=text)


@pytest.mark.django_db
def test_find_themes_persists_each_question_before_processing_the_next():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    first_question = QuestionFactory(consultation=consultation, number=1)
    second_question = QuestionFactory(consultation=consultation, number=2)
    create_response(first_question, 1, "Improve access")
    create_response(second_question, 2, "Reduce cost")
    first_result = [
        ThemeNode(
            topic_id="A",
            topic_label="Access",
            topic_description="Improving access",
            source_topic_count=1,
            parent_id="0",
            children=[],
        )
    ]

    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._find_themes_for_question",
            new=AsyncMock(side_effect=[first_result, RuntimeError("LLM unavailable")]),
        ),
        patch("data_pipeline.database_pipeline._send_quality_notification"),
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

    second_result = [
        ThemeNode(
            topic_id="B",
            topic_label="Cost",
            topic_description="Reducing cost",
            source_topic_count=1,
            parent_id="0",
            children=[],
        )
    ]
    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._find_themes_for_question",
            new=AsyncMock(return_value=second_result),
        ) as process,
        patch("data_pipeline.database_pipeline._send_quality_notification"),
    ):
        find_themes(consultation, consultation.model_name)

    process.assert_awaited_once()
    assert CandidateTheme.objects.filter(question=second_question, name="Cost").exists()


@pytest.mark.django_db
def test_find_themes_keeps_persisted_result_when_quality_notification_fails():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINDING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    create_response(question, 1, "Improve access")
    themes = [
        ThemeNode(
            topic_id="A",
            topic_label="Access",
            topic_description="Improving access",
            source_topic_count=1,
            parent_id="0",
            children=[],
        )
    ]

    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._find_themes_for_question",
            new=AsyncMock(return_value=themes),
        ),
        patch(
            "data_pipeline.database_pipeline._send_quality_notification",
            side_effect=RuntimeError("Slack unavailable"),
        ),
    ):
        find_themes(consultation, consultation.model_name)

    assert CandidateTheme.objects.filter(question=question, name="Access").exists()


@pytest.mark.django_db
def test_assign_candidate_themes_persists_mapping_and_detail_detection():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINALISING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    response = create_response(question, 10, "Canonical V2 response")
    theme = CandidateTheme.objects.create(
        question=question,
        name="Access",
        description="Improving access",
    )
    existing_annotation = ResponseAnnotation.objects.create(
        response=response,
        evidence_rich=False,
        sentiment=ResponseAnnotation.Sentiment.AGREEMENT,
        human_reviewed=True,
    )
    ResponseAnnotation.objects.filter(pk=existing_annotation.pk).update(
        modified_at=theme.created_at - datetime.timedelta(seconds=1)
    )

    details = pd.DataFrame([{"response_id": 10, "evidence_rich": "YES"}])
    mappings = pd.DataFrame([{"response_id": 10, "labels": ["A"]}])
    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._assign_themes_for_question",
            new=AsyncMock(return_value=(details, mappings)),
        ) as process,
    ):
        assign_themes(consultation, consultation.model_name, "candidate_themes")

    responses_df = process.await_args.args[1]
    assert responses_df.to_dict("records") == [
        {"response_id": 10, "response": "Canonical V2 response"}
    ]
    assert CandidateThemeResponse.objects.filter(candidate_theme=theme, response=response).exists()
    annotation = ResponseAnnotation.objects.get(response=response)
    consultation.refresh_from_db()
    assert consultation.timestamp is not None
    assert annotation.evidence_rich is True
    assert annotation.sentiment == ResponseAnnotation.Sentiment.UNCLEAR
    assert annotation.human_reviewed is False
    assert ResponseAnnotation.objects.filter(response=response).count() == 1


@pytest.mark.django_db
def test_assign_selected_themes_persists_all_worker_outputs():
    consultation = ConsultationFactory(stage=Consultation.Stage.ASSIGNING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    response = create_response(question, 10, "Detailed response")
    theme = SelectedTheme.objects.create(
        question=question,
        name="Access",
        description="Improving access",
    )

    details = pd.DataFrame([{"response_id": 10, "evidence_rich": "YES"}])
    mappings = pd.DataFrame([{"response_id": 10, "labels": ["A"]}])
    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._assign_themes_for_question",
            new=AsyncMock(return_value=(details, mappings)),
        ),
    ):
        assign_themes(consultation, consultation.model_name, "selected_themes")

    annotation = ResponseAnnotation.objects.get(response=response)
    consultation.refresh_from_db()
    assert consultation.timestamp is not None
    theme.refresh_from_db()
    assert annotation.evidence_rich is True
    assert annotation.sentiment == ResponseAnnotation.Sentiment.UNCLEAR
    assert list(annotation.themes.all()) == [theme]
    assert theme.key == "A"


@pytest.mark.django_db
def test_assign_selected_themes_maps_duplicate_names_by_topic_id():
    consultation = ConsultationFactory(stage=Consultation.Stage.ASSIGNING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    first_response = create_response(question, 10, "First response")
    second_response = create_response(question, 11, "Second response")
    first_theme = SelectedTheme.objects.create(
        question=question, name="Access", description="Physical access"
    )
    second_theme = SelectedTheme.objects.create(
        question=question, name="Access", description="Digital access"
    )
    details = pd.DataFrame(
        [
            {"response_id": 10, "evidence_rich": "YES"},
            {"response_id": 11, "evidence_rich": "NO"},
        ]
    )
    mappings = pd.DataFrame(
        [
            {"response_id": 10, "labels": ["A"]},
            {"response_id": 11, "labels": ["B"]},
        ]
    )

    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._assign_themes_for_question",
            new=AsyncMock(return_value=(details, mappings)),
        ),
    ):
        assign_themes(consultation, consultation.model_name, "selected_themes")

    assert list(first_response.annotation.themes.all()) == [first_theme]
    assert list(second_response.annotation.themes.all()) == [second_theme]


@pytest.mark.django_db
def test_assign_candidate_themes_maps_duplicate_names_by_topic_id():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINALISING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    first_response = create_response(question, 10, "First response")
    second_response = create_response(question, 11, "Second response")
    first_theme = CandidateTheme.objects.create(
        question=question, name="Access", description="Physical access"
    )
    second_theme = CandidateTheme.objects.create(
        question=question, name="Access", description="Digital access"
    )
    details = pd.DataFrame(
        [
            {"response_id": 10, "evidence_rich": "YES"},
            {"response_id": 11, "evidence_rich": "NO"},
        ]
    )
    mappings = pd.DataFrame(
        [
            {"response_id": 10, "labels": ["A"]},
            {"response_id": 11, "labels": ["B"]},
        ]
    )

    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._assign_themes_for_question",
            new=AsyncMock(return_value=(details, mappings)),
        ),
    ):
        assign_themes(consultation, consultation.model_name, "candidate_themes")

    assert CandidateThemeResponse.objects.filter(
        candidate_theme=first_theme, response=first_response
    ).exists()
    assert CandidateThemeResponse.objects.filter(
        candidate_theme=second_theme, response=second_response
    ).exists()


@pytest.mark.django_db
def test_assign_themes_retry_skips_completed_questions():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINALISING_THEMES)
    completed_question = QuestionFactory(consultation=consultation, number=1)
    incomplete_question = QuestionFactory(consultation=consultation, number=2)
    completed_response = create_response(completed_question, 10, "Completed response")
    create_response(incomplete_question, 11, "Incomplete response")
    completed_theme = CandidateTheme.objects.create(
        question=completed_question, name="Access", description="Access"
    )
    CandidateTheme.objects.create(question=incomplete_question, name="Cost", description="Cost")
    ResponseAnnotation.objects.create(
        response=completed_response,
        evidence_rich=True,
        sentiment=ResponseAnnotation.Sentiment.UNCLEAR,
    )
    # Ensure the annotation is newer than the candidate themes, as it would be after persistence.
    ResponseAnnotation.objects.filter(response=completed_response).update(
        modified_at=completed_theme.created_at + pd.Timedelta(seconds=1)
    )
    details = pd.DataFrame([{"response_id": 11, "evidence_rich": "NO"}])
    mappings = pd.DataFrame([{"response_id": 11, "labels": ["A"]}])

    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._assign_themes_for_question",
            new=AsyncMock(return_value=(details, mappings)),
        ) as process,
    ):
        assign_themes(consultation, consultation.model_name, "candidate_themes")

    process.assert_awaited_once()
    assert process.await_args.args[0] == incomplete_question


@pytest.mark.django_db
def test_assign_selected_themes_retry_reprocesses_an_edited_theme():
    consultation = ConsultationFactory(stage=Consultation.Stage.ASSIGNING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    response = create_response(question, 10, "Response")
    theme = SelectedTheme.objects.create(
        question=question, name="Access", description="Access", key="A"
    )
    annotation = ResponseAnnotation.objects.create(
        response=response,
        evidence_rich=True,
        sentiment=ResponseAnnotation.Sentiment.UNCLEAR,
    )
    ResponseAnnotation.objects.filter(pk=annotation.pk).update(
        modified_at=theme.modified_at - datetime.timedelta(seconds=1)
    )
    details = pd.DataFrame([{"response_id": 10, "evidence_rich": "YES"}])
    mappings = pd.DataFrame([{"response_id": 10, "labels": ["A"]}])

    with (
        patch("data_pipeline.database_pipeline._llm"),
        patch(
            "data_pipeline.database_pipeline._assign_themes_for_question",
            new=AsyncMock(return_value=(details, mappings)),
        ) as process,
    ):
        assign_themes(consultation, consultation.model_name, "selected_themes")

    process.assert_awaited_once()

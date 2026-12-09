import datetime
from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest

from consultations.models import (
    CandidateTheme,
    CandidateThemeResponse,
    Consultation,
    Respondent,
    Response,
    ResponseAnnotation,
    SelectedTheme,
)
from data_pipeline.assign_themes import assign_themes_for_question
from factories import ConsultationFactory, QuestionFactory


def create_response(question, themefinder_id, text):
    respondent = Respondent.objects.create(
        consultation=question.consultation,
        themefinder_id=themefinder_id,
    )
    return Response.objects.create(question=question, respondent=respondent, text=text)


@pytest.mark.django_db
def test_assign_candidate_themes_persists_mapping_and_detail_detection():
    consultation = ConsultationFactory(stage=Consultation.Stage.FINALISING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    response = create_response(question, 10, "Canonical V2 response")
    theme = CandidateTheme.objects.create(
        question=question, name="Access", description="Improving access"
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
        patch("data_pipeline.assign_themes._llm"),
        patch(
            "data_pipeline.assign_themes._generate_assignments",
            new=AsyncMock(return_value=(details, mappings)),
        ) as process,
    ):
        assign_themes_for_question(question.id, consultation.model_name, "candidate_themes")

    assert process.await_args.args[1].to_dict("records") == [
        {"response_id": 10, "response": "Canonical V2 response"}
    ]
    assert CandidateThemeResponse.objects.filter(candidate_theme=theme, response=response).exists()
    annotation = ResponseAnnotation.objects.get(response=response)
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
        question=question, name="Access", description="Improving access"
    )
    details = pd.DataFrame([{"response_id": 10, "evidence_rich": "YES"}])
    mappings = pd.DataFrame([{"response_id": 10, "labels": ["A"]}])

    with (
        patch("data_pipeline.assign_themes._llm"),
        patch(
            "data_pipeline.assign_themes._generate_assignments",
            new=AsyncMock(return_value=(details, mappings)),
        ),
    ):
        assign_themes_for_question(question.id, consultation.model_name, "selected_themes")

    annotation = ResponseAnnotation.objects.get(response=response)
    theme.refresh_from_db()
    assert annotation.evidence_rich is True
    assert annotation.sentiment == ResponseAnnotation.Sentiment.UNCLEAR
    assert list(annotation.themes.all()) == [theme]
    assert theme.key == "A"


@pytest.mark.django_db
@pytest.mark.parametrize("assignment_target", ["selected_themes", "candidate_themes"])
def test_assign_themes_maps_duplicate_names_by_topic_id(assignment_target):
    stage = (
        Consultation.Stage.ASSIGNING_THEMES
        if assignment_target == "selected_themes"
        else Consultation.Stage.FINALISING_THEMES
    )
    model = SelectedTheme if assignment_target == "selected_themes" else CandidateTheme
    consultation = ConsultationFactory(stage=stage)
    question = QuestionFactory(consultation=consultation, number=1)
    first_response = create_response(question, 10, "First response")
    second_response = create_response(question, 11, "Second response")
    first_theme = model.objects.create(
        question=question, name="Access", description="Physical access"
    )
    second_theme = model.objects.create(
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
        patch("data_pipeline.assign_themes._llm"),
        patch(
            "data_pipeline.assign_themes._generate_assignments",
            new=AsyncMock(return_value=(details, mappings)),
        ),
    ):
        assign_themes_for_question(question.id, consultation.model_name, assignment_target)

    if assignment_target == "selected_themes":
        assert list(first_response.annotation.themes.all()) == [first_theme]
        assert list(second_response.annotation.themes.all()) == [second_theme]
    else:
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
    ResponseAnnotation.objects.filter(response=completed_response).update(
        modified_at=completed_theme.created_at + pd.Timedelta(seconds=1)
    )
    details = pd.DataFrame([{"response_id": 11, "evidence_rich": "NO"}])
    mappings = pd.DataFrame([{"response_id": 11, "labels": ["A"]}])

    with (
        patch("data_pipeline.assign_themes._llm"),
        patch(
            "data_pipeline.assign_themes._generate_assignments",
            new=AsyncMock(return_value=(details, mappings)),
        ) as process,
    ):
        for question in (completed_question, incomplete_question):
            assign_themes_for_question(question.id, consultation.model_name, "candidate_themes")

    process.assert_awaited_once()
    assert process.await_args.args[0] == incomplete_question


@pytest.mark.django_db
def test_assign_themes_for_question_raises_and_persists_nothing_on_failure():
    consultation = ConsultationFactory(stage=Consultation.Stage.ASSIGNING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    response = create_response(question, 10, "Response")
    SelectedTheme.objects.create(question=question, name="Access", description="Access")

    with (
        patch("data_pipeline.assign_themes._llm"),
        patch(
            "data_pipeline.assign_themes._generate_assignments",
            new=AsyncMock(side_effect=RuntimeError("LLM unavailable")),
        ),
        pytest.raises(RuntimeError, match="LLM unavailable"),
    ):
        assign_themes_for_question(question.id, consultation.model_name, "selected_themes")

    assert not ResponseAnnotation.objects.filter(response=response).exists()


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
        patch("data_pipeline.assign_themes._llm"),
        patch(
            "data_pipeline.assign_themes._generate_assignments",
            new=AsyncMock(return_value=(details, mappings)),
        ) as process,
    ):
        assign_themes_for_question(question.id, consultation.model_name, "selected_themes")

    process.assert_awaited_once()


@pytest.mark.django_db
def test_assign_selected_themes_retry_reprocesses_after_theme_deletion():
    consultation = ConsultationFactory(stage=Consultation.Stage.ASSIGNING_THEMES)
    question = QuestionFactory(consultation=consultation, number=1)
    question_modified_at = question.modified_at
    response = create_response(question, 10, "Response")
    retained_theme = SelectedTheme.objects.create(
        question=question, name="Access", description="Access", key="A"
    )
    deleted_theme = SelectedTheme.objects.create(
        question=question, name="Cost", description="Cost", key="B"
    )
    annotation = ResponseAnnotation.objects.create(
        response=response,
        evidence_rich=True,
        sentiment=ResponseAnnotation.Sentiment.UNCLEAR,
    )
    annotation.themes.add(retained_theme, deleted_theme)
    deleted_theme.delete()

    question.refresh_from_db()
    assert question.modified_at > question_modified_at
    assert list(annotation.themes.all()) == [retained_theme]

    details = pd.DataFrame([{"response_id": 10, "evidence_rich": "YES"}])
    mappings = pd.DataFrame([{"response_id": 10, "labels": ["A"]}])

    with (
        patch("data_pipeline.assign_themes._llm"),
        patch(
            "data_pipeline.assign_themes._generate_assignments",
            new=AsyncMock(return_value=(details, mappings)),
        ) as process,
    ):
        assign_themes_for_question(question.id, consultation.model_name, "selected_themes")

    process.assert_awaited_once()
    persisted_annotation = ResponseAnnotation.objects.get(response=response)
    assert list(persisted_annotation.themes.all()) == [retained_theme]

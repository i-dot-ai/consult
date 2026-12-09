"""Tests for the fan-out pipeline jobs: find themes and assign themes.

``FanOutJobTests`` holds what every fan-out job type must do; each job type subclasses it
and adds tests only where its behaviour differs.
"""

from types import SimpleNamespace
from typing import ClassVar, cast
from unittest.mock import call, patch

import pytest

from consultations.models import Consultation
from data_pipeline.jobs import (
    count_assign_question_after_worker_failure,
    count_question_after_worker_failure,
    finalise_assign_themes,
    finalise_find_themes,
    process_assign_themes,
    process_assign_themes_question,
    process_find_themes,
    process_find_themes_question,
    reset_assign_themes_after_worker_failure,
    reset_find_themes_after_worker_failure,
)
from data_pipeline.run_tracker import RunContext, RunTracker
from factories import (
    ClosedQuestionFactory,
    ConsultationFactory,
    OpenQuestionFactory,
    QuestionFactory,
    ResponseFactory,
)


def _statuses(notify):
    return [call.kwargs["status"] for call in notify.call_args_list]


class FanOutJobTests:
    """Subclass as ``Test...`` and set the attributes below for one job type.

    Not named ``Test...`` itself, so pytest only collects the subclasses.
    """

    coordinator: staticmethod
    coordinator_args: ClassVar[tuple] = ()  # After (consultation_id, user_id)
    worker_failure_callback: staticmethod
    question_job: staticmethod
    question_failure_callback: staticmethod
    finalise_job: staticmethod
    process: str  # Per-question function patched in data_pipeline.jobs
    process_kwargs: ClassVar[dict[str, str]]
    options: ClassVar[dict[str, str]] = {}
    running_stage: str
    running_job: str
    completed_stage: str
    reset_stage: str
    failed_questions_to_fail_run: int  # Of the run's two questions

    def make_excluded_questions(self, consultation) -> None:
        """Create questions the coordinator must not fan out."""
        raise NotImplementedError

    @pytest.fixture
    def running_consultation(self, consultation):
        consultation.stage = self.running_stage
        consultation.running_job = self.running_job
        consultation.save(update_fields=["stage", "running_job"])
        return consultation

    @pytest.fixture
    def questions(self, running_consultation):
        questions = [
            OpenQuestionFactory(consultation=running_consultation, number=1),
            OpenQuestionFactory(consultation=running_consultation, number=2),
        ]
        for question in questions:
            ResponseFactory(question=question)
        return questions

    @pytest.fixture
    def run(self, running_consultation, questions):
        tracker = RunTracker.create(
            2, RunContext(running_consultation.id, 123, "gpt-4.1", options=self.options)
        )
        yield tracker
        tracker.clear()

    @pytest.fixture
    def enqueue(self):
        with patch(f"data_pipeline.jobs.{self.question_job.__name__}.enqueue") as enqueue:
            yield enqueue
        if enqueue.called:
            enqueue.call_args.args[0].clear()

    @pytest.mark.django_db
    def test_coordinator_enqueues_one_question_job_per_question(
        self, running_consultation, questions, enqueue
    ):
        self.make_excluded_questions(running_consultation)

        with patch("data_pipeline.jobs.notify_job_status") as notify:
            result = self.coordinator(running_consultation.id, 1, *self.coordinator_args)

        run = enqueue.call_args.args[0]
        assert result == running_consultation.code
        assert enqueue.call_args_list == [call(run, question.id) for question in questions]
        assert int(run.connection.get(run._total_key)) == 2
        assert run.context == RunContext(
            running_consultation.id, 1, Consultation.ModelName.GPT_41, options=self.options
        )
        assert _statuses(notify) == ["RUNNING"]
        running_consultation.refresh_from_db()
        # The last question job completes the run, not the coordinator.
        assert running_consultation.stage == self.running_stage

    @pytest.mark.django_db
    def test_enqueue_failure_resets_the_consultation(
        self, running_consultation, questions, enqueue
    ):
        enqueue.side_effect = RuntimeError("Redis unavailable")
        rq_job = SimpleNamespace(
            id="rq-job-id", args=[running_consultation.id, 1, *self.coordinator_args]
        )

        with patch("data_pipeline.jobs.notify_job_status") as notify:
            with pytest.raises(RuntimeError, match="Redis unavailable"):
                self.coordinator(running_consultation.id, 1, *self.coordinator_args)
            # RQ runs the on_failure callback after the job body raises.
            self.worker_failure_callback(rq_job, None, RuntimeError, RuntimeError(), None)

        running_consultation.refresh_from_db()
        assert running_consultation.stage == self.reset_stage
        assert running_consultation.running_job is None
        assert _statuses(notify) == ["RUNNING", "FAILED"]
        assert notify.call_args.kwargs["job_id"] == "rq-job-id"

    @pytest.mark.django_db
    def test_coordinator_skips_deleted_or_wrong_stage_consultations(self, enqueue):
        deleted = ConsultationFactory(stage=self.running_stage)
        deleted_id = deleted.id
        deleted.delete()
        setup = ConsultationFactory(stage=Consultation.Stage.SETUP)

        assert self.coordinator(deleted_id, 1, *self.coordinator_args) == ""
        assert self.coordinator(setup.id, 1, *self.coordinator_args) == ""
        enqueue.assert_not_called()

    @pytest.mark.django_db
    def test_last_question_job_finalises_the_run_exactly_once(self, run, questions):
        with (
            patch(f"data_pipeline.jobs.{self.process}") as process,
            patch(f"data_pipeline.jobs.{self.finalise_job.__name__}") as finalise,
        ):
            self.question_job(run, questions[0].id)
            finalise.assert_not_called()
            self.question_job(run, questions[1].id)

        assert process.call_args_list == [
            call(question.id, **self.process_kwargs) for question in questions
        ]
        finalise.assert_called_once_with(run)

    @pytest.mark.django_db
    def test_killed_question_job_is_counted_by_failure_callback(self, run, questions):
        rq_job = SimpleNamespace(args=[run, questions[1].id])
        run.mark_done(str(questions[0].id))

        with patch(f"data_pipeline.jobs.{self.finalise_job.__name__}") as finalise:
            self.question_failure_callback(rq_job, None, RuntimeError, RuntimeError(), None)
            # A duplicate callback must not finalise again.
            self.question_failure_callback(rq_job, None, RuntimeError, RuntimeError(), None)

        finalise.assert_called_once_with(run)

    @pytest.mark.django_db
    def test_finalise_completes_the_run_once(self, running_consultation, run):
        with (
            patch("data_pipeline.jobs.process_assign_themes.delay"),
            patch("data_pipeline.jobs.notify_job_status") as notify,
        ):
            self.finalise_job(run)
            self.finalise_job(run)

        running_consultation.refresh_from_db()
        assert running_consultation.stage == self.completed_stage
        assert _statuses(notify) == ["SUCCEEDED"]
        assert run.connection.exists(run._total_key, run._done_key) == 0

    @pytest.mark.django_db
    def test_failed_questions_fail_the_run(self, running_consultation, run, questions):
        for index, question in enumerate(questions):
            run.mark_done(str(question.id), failed=index < self.failed_questions_to_fail_run)

        with (
            patch("data_pipeline.jobs.notify_job_status") as notify,
            pytest.raises(RuntimeError),
        ):
            self.finalise_job(run)

        running_consultation.refresh_from_db()
        assert running_consultation.stage == self.reset_stage
        assert running_consultation.running_job is None
        assert _statuses(notify) == ["FAILED"]
        assert run.connection.exists(run._total_key, run._done_key, run._failed_key) == 0


class TestFindThemesFanOut(FanOutJobTests):
    coordinator = staticmethod(process_find_themes)
    worker_failure_callback = staticmethod(reset_find_themes_after_worker_failure)
    question_job = staticmethod(process_find_themes_question)
    question_failure_callback = staticmethod(count_question_after_worker_failure)
    finalise_job = staticmethod(finalise_find_themes)
    process = "find_themes_for_question"
    process_kwargs: ClassVar = {"model_name": "gpt-4.1"}
    running_stage = cast(str, Consultation.Stage.FINDING_THEMES)
    running_job = Consultation.RunningJob.FIND_THEMES
    completed_stage = cast(str, Consultation.Stage.FINALISING_THEMES)
    reset_stage = cast(str, Consultation.Stage.SETUP)
    failed_questions_to_fail_run = 2  # Partial failures still complete with the themes found

    def make_excluded_questions(self, consultation):
        OpenQuestionFactory(consultation=consultation, number=3)  # No responses
        ResponseFactory(question=ClosedQuestionFactory(consultation=consultation, number=4))

    @pytest.mark.django_db
    def test_no_open_responses_returns_consultation_to_setup(self, running_consultation, enqueue):
        ResponseFactory(question=ClosedQuestionFactory(consultation=running_consultation))

        with patch("data_pipeline.jobs.notify_job_status") as notify:
            process_find_themes(running_consultation.id, user_id=1)

        enqueue.assert_not_called()
        running_consultation.refresh_from_db()
        assert running_consultation.stage == Consultation.Stage.SETUP
        assert _statuses(notify) == ["RUNNING", "FAILED"]

    @pytest.mark.django_db
    def test_partial_failure_still_finalises_and_reports_success(
        self, running_consultation, run, questions
    ):
        with (
            patch(
                "data_pipeline.jobs.find_themes_for_question",
                side_effect=[RuntimeError("LLM unavailable"), None],
            ),
            patch("data_pipeline.jobs.process_assign_themes.delay") as delay,
            patch("data_pipeline.jobs.notify_job_status") as notify,
            patch("data_pipeline.jobs.logger") as logger,
        ):
            with pytest.raises(RuntimeError, match="LLM unavailable"):
                process_find_themes_question(run, questions[0].id)
            process_find_themes_question(run, questions[1].id)

        logger.warning.assert_called_once_with(
            "Skipped questions: {failed_questions}", failed_questions=[str(questions[0].id)]
        )
        assert _statuses(notify) == ["SUCCEEDED"]
        delay.assert_called_once_with(running_consultation.id, 123, "candidate_themes", "gpt-4.1")
        running_consultation.refresh_from_db()
        assert running_consultation.stage == Consultation.Stage.FINALISING_THEMES


class TestAssignThemesFanOut(FanOutJobTests):
    coordinator = staticmethod(process_assign_themes)
    coordinator_args: ClassVar = ("selected_themes",)
    worker_failure_callback = staticmethod(reset_assign_themes_after_worker_failure)
    question_job = staticmethod(process_assign_themes_question)
    question_failure_callback = staticmethod(count_assign_question_after_worker_failure)
    finalise_job = staticmethod(finalise_assign_themes)
    process = "assign_themes_for_question"
    process_kwargs: ClassVar = {"model_name": "gpt-4.1", "assignment_target": "selected_themes"}
    options: ClassVar = {"assignment_target": "selected_themes"}
    running_stage = cast(str, Consultation.Stage.ASSIGNING_THEMES)
    running_job = Consultation.RunningJob.ASSIGN_THEMES
    completed_stage = cast(str, Consultation.Stage.ANALYSIS)
    reset_stage = cast(str, Consultation.Stage.FINALISING_THEMES)
    failed_questions_to_fail_run = 1  # Analysis must not start with unannotated questions

    def make_excluded_questions(self, consultation):
        QuestionFactory(consultation=consultation, number=3, has_free_text=False)

    @pytest.fixture
    def candidate_mapping(self):
        return ConsultationFactory(
            stage=Consultation.Stage.FINALISING_THEMES,
            running_job=Consultation.RunningJob.ASSIGN_THEMES,
        )

    @pytest.mark.django_db
    def test_without_questions_completes_immediately(self, running_consultation):
        with patch("data_pipeline.jobs.notify_job_status") as notify:
            result = process_assign_themes(running_consultation.id, 1)

        assert result == running_consultation.code
        running_consultation.refresh_from_db()
        assert running_consultation.stage == Consultation.Stage.ANALYSIS
        assert running_consultation.running_job is None
        assert _statuses(notify) == ["RUNNING", "SUCCEEDED"]

    @pytest.mark.django_db
    def test_candidate_run_completes_without_notifying(self, candidate_mapping):
        run = RunTracker.create(
            1,
            RunContext(
                candidate_mapping.id,
                123,
                "gpt-4.1",
                options={"assignment_target": "candidate_themes"},
            ),
        )

        with patch("data_pipeline.jobs.notify_job_status") as notify:
            finalise_assign_themes(run)

        candidate_mapping.refresh_from_db()
        assert candidate_mapping.stage == Consultation.Stage.FINALISING_THEMES
        assert candidate_mapping.running_job is None
        notify.assert_not_called()

    @pytest.mark.django_db
    def test_candidate_mapping_skips_a_selected_assignment_in_progress(
        self, running_consultation, enqueue
    ):
        result = process_assign_themes(running_consultation.id, 1, "candidate_themes")

        assert result == ""
        enqueue.assert_not_called()
        running_consultation.refresh_from_db()
        assert running_consultation.stage == Consultation.Stage.ASSIGNING_THEMES
        assert running_consultation.running_job == Consultation.RunningJob.ASSIGN_THEMES

    @pytest.mark.django_db
    def test_worker_failure_callback_does_not_notify_for_candidate_mapping(self, candidate_mapping):
        rq_job = SimpleNamespace(id="rq-job-id", args=[candidate_mapping.id, 1, "candidate_themes"])

        with patch("data_pipeline.jobs.notify_job_status") as notify:
            reset_assign_themes_after_worker_failure(
                rq_job, None, RuntimeError, RuntimeError(), None
            )

        candidate_mapping.refresh_from_db()
        assert candidate_mapping.running_job is None
        notify.assert_not_called()

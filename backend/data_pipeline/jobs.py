"""
RQ job wrappers for data pipeline operations.

These functions are designed to be executed asynchronously via RQ (Redis Queue).
"""

import datetime
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Literal, cast
from uuid import UUID

from django.conf import settings
from django.db import transaction
from rq import get_current_job

from consultations.models import Consultation, Question
from data_pipeline import batch
from data_pipeline.assign_themes import assign_themes as run_assign_themes
from data_pipeline.find_themes import find_themes_for_question
from data_pipeline.models import PipelineRun
from data_pipeline.notifications import JobStatus, JobType, notify_job_status
from data_pipeline.run_tracker import RunContext, RunTracker
from data_pipeline.sync.candidate_themes import (
    export_candidate_themes_to_s3,
    import_candidate_theme_responses_from_s3,
    import_candidate_themes_from_s3,
)
from data_pipeline.sync.consultation_inputs import export_consultation_inputs_to_s3
from data_pipeline.sync.response_annotations import import_response_annotations_from_s3
from rq_context import job

logger = settings.LOGGER

AssignmentTarget = Literal["selected_themes", "candidate_themes"]


@dataclass(frozen=True)
class AssignmentFlow:
    expected_stage: str
    completed_stage: str
    import_results: Callable[[str, str], None]


def _import_candidate_assignment(consultation_code: str, run_date: str) -> None:
    import_candidate_theme_responses_from_s3(consultation_code, run_date)


def _import_selected_assignment(consultation_code: str, run_date: str) -> None:
    import_response_annotations_from_s3(consultation_code, run_date)


# Candidate mapping supports representative responses during theme finalisation.
# Selected mapping produces the final annotations consumed by analysis.
ASSIGNMENT_FLOWS: dict[AssignmentTarget, AssignmentFlow] = {
    "candidate_themes": AssignmentFlow(
        expected_stage=cast(str, Consultation.Stage.FINALISING_THEMES),
        completed_stage=cast(str, Consultation.Stage.FINALISING_THEMES),
        import_results=_import_candidate_assignment,
    ),
    "selected_themes": AssignmentFlow(
        expected_stage=cast(str, Consultation.Stage.ASSIGNING_THEMES),
        completed_stage=cast(str, Consultation.Stage.ANALYSIS),
        import_results=_import_selected_assignment,
    ),
}


def notify_consultation_job(
    job_type: JobType,
    status: JobStatus,
    consultation: Consultation,
    user_id: int,
    job_id: str | None,
    run: PipelineRun | None = None,
) -> None:
    notify_job_status(
        job_type=job_type,
        status=status,
        consultation_code=consultation.code,
        consultation_name=consultation.title,
        user_id=user_id,
        job_id=job_id,
        run=run,
    )


def notify_job_failed(rq_job, job_type: JobType) -> None:
    consultation = Consultation.objects.filter(id=rq_job.args[0]).only("code", "title").first()
    if consultation is None:
        return
    notify_consultation_job(job_type, "FAILED", consultation, rq_job.args[1], rq_job.id)


def reset_find_themes_after_worker_failure(rq_job, connection, exception_type, value, traceback):
    """Recover state and notify on failure, including when RQ terminates the job before its
    own cleanup can run."""
    consultation_id = rq_job.args[0]
    Consultation.objects.filter(id=consultation_id, stage=Consultation.Stage.FINDING_THEMES).update(
        stage=Consultation.Stage.SETUP, running_job=None
    )
    notify_job_failed(rq_job, "FIND_THEMES")


def _reset_assign_themes(consultation_id: UUID, assignment_target: AssignmentTarget) -> None:
    flow = ASSIGNMENT_FLOWS[assignment_target]
    # Guard on the flow's expected stage so a stale job cannot roll back newer work.
    Consultation.objects.filter(
        id=consultation_id,
        stage=flow.expected_stage,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    ).update(stage=Consultation.Stage.FINALISING_THEMES, running_job=None)


def reset_assign_themes_after_worker_failure(rq_job, connection, exception_type, value, traceback):
    """Return assignment to a retryable state and notify on failure, including when RQ
    terminates the job before its own cleanup can run."""
    assignment_target = rq_job.args[2] if len(rq_job.args) > 2 else "selected_themes"
    _reset_assign_themes(rq_job.args[0], assignment_target)
    if assignment_target == "selected_themes":
        notify_job_failed(rq_job, "ASSIGN_THEMES")


def complete_find_themes(
    consultation_code: str,
    run_date: str,
    user_id: int | str | None = None,
    model_name: str | None = None,
    allow_setup: bool = False,
) -> None:
    """Import discovered themes and start mapping without enqueueing another worker job.

    Worker runs only complete from FINDING_THEMES, so a run that was reset can't finish
    later; manual recovery sets allow_setup because the themes already exist in S3.
    """
    consultation = Consultation.objects.get(code=consultation_code)
    allowed_stages = [Consultation.Stage.FINDING_THEMES]
    if allow_setup:
        allowed_stages.append(Consultation.Stage.SETUP)
    if consultation.stage not in allowed_stages:
        logger.warning(
            "Consultation {consultation_code} cannot complete find-themes from stage {stage}",
            consultation_code=consultation_code,
            stage=consultation.stage,
        )
        return

    import_candidate_themes_from_s3(consultation_code, run_date)
    export_candidate_themes_to_s3(consultation)

    resolved_user_id = int(user_id) if user_id is not None else consultation.created_by_id
    if resolved_user_id is None:
        raise ValueError(
            f"No user available to start candidate-theme mapping for '{consultation_code}'"
        )
    resolved_model_name = model_name or consultation.model_name or Consultation.ModelName.GPT_41
    with transaction.atomic():
        # Conditional update so a duplicate completion can't submit mapping twice.
        moved = Consultation.objects.filter(pk=consultation.pk, stage__in=allowed_stages).update(
            stage=Consultation.Stage.FINALISING_THEMES, running_job=None
        )
        if not moved:
            return
    try:
        process_assign_themes.delay(
            consultation.id,
            resolved_user_id,
            "candidate_themes",
            resolved_model_name,
        )
    except Exception:
        # Candidate themes are already imported, so retain them in the retryable
        # finalisation stage just as we do when the mapping worker itself fails.
        _reset_assign_themes(consultation.id, "candidate_themes")
        raise


def _publish(
    status: Literal["RUNNING", "SUCCEEDED", "FAILED"], consultation: Consultation, user_id: int
) -> None:
    """Emit the lifecycle event from whichever job ends up owning that transition."""
    rq_job = get_current_job()
    publish_find_themes_event(
        status=status,
        consultation_code=consultation.code,
        consultation_name=consultation.title,
        user_id=user_id,
        job_id=rq_job.id if rq_job else None,
        context_id=get_or_create_context_id(),
    )


def _reset_to_setup(consultation_id: UUID) -> None:
    """Returning to setup gives users an explicit retry path after a failed run."""
    Consultation.objects.filter(id=consultation_id, stage=Consultation.Stage.FINDING_THEMES).update(
        stage=Consultation.Stage.SETUP, running_job=None
    )


def finalise_find_themes(run: RunTracker) -> None:
    """Import every question's themes once the last question job has reported in."""
    context = run.context
    try:
        consultation = Consultation.objects.get(id=context.consultation_id)
    except Consultation.DoesNotExist:
        logger.info(
            "Consultation {consultation_id} no longer exists; skipping find-themes completion",
            consultation_id=context.consultation_id,
        )
        run.clear()
        return
    try:
        if run.all_failed():
            # Completing would import nothing and leave the user with an empty theme set.
            raise RuntimeError(f"Every question failed in run {run}")
        if skipped_questions := run.failed_items():
            logger.warning(
                "Skipped questions: {skipped_questions}", skipped_questions=skipped_questions
            )
        complete_find_themes(
            consultation.code, context.run_date, context.user_id, context.model_name
        )
        _publish("SUCCEEDED", consultation, context.user_id)
    except Exception:
        logger.exception(
            "Find-themes completion failed for consultation_id={consultation_id}",
            consultation_id=consultation.id,
        )
        _reset_to_setup(consultation.id)
        _publish("FAILED", consultation, context.user_id)
        raise
    finally:
        run.clear()


def _question_job_died(rq_job, connection, exception_type, value, traceback):
    """Count questions killed by a timeout or lost worker, whose own `finally` never ran."""
    run, question_directory = rq_job.args
    run.mark_failed(question_directory)
    run.report_done(question_directory, partial(finalise_find_themes, run))


# shortcut: a worker killed outright (e.g. by a deploy mid-run) is only noticed by rq after
# this timeout, so the consultation stays in FINDING_THEMES until then; add a stuck-run
# sweep, or shorten the timeout once real question durations are known.
@job("pipeline", timeout=86400, on_failure=_question_job_died)  # One question can take hours.
def process_find_themes_question(run: RunTracker, question_directory: str) -> None:
    """Find themes for one question; a failure is logged and leaves that question out.

    Swallowing the error keeps one bad question from sinking the rest of the run.
    """
    context = run.context
    with run.reporting(question_directory, partial(finalise_find_themes, run)):
        try:
            code = Consultation.objects.values_list("code", flat=True).get(
                id=context.consultation_id
            )
            find_themes_for_question(code, question_directory, context.model_name, context.run_date)
        except Exception:
            logger.exception(
                "Failed to find themes for {question_directory} in run {run}",
                question_directory=question_directory,
                run=run,
            )
            run.mark_failed(question_directory)


@job(
    "default",
    timeout=86400,
    on_failure=reset_find_themes_after_worker_failure,
)
def process_find_themes(consultation_id: UUID, user_id: int) -> str:
    """Export inputs and fan out one job per question; the last question job finishes the run."""
    consultation = None

    try:
        try:
            consultation = Consultation.objects.get(id=consultation_id)
        except Consultation.DoesNotExist:
            logger.info(
                "Consultation {consultation_id} no longer exists; skipping find-themes",
                consultation_id=consultation_id,
            )
            return ""
        if consultation.stage != Consultation.Stage.FINDING_THEMES:
            logger.warning(
                "Consultation {consultation_id} not in FINDING_THEMES; skipping find-themes",
                consultation_id=consultation_id,
                stage=consultation.stage,
            )
            return ""
        consultation_code = consultation.code
        model_name = consultation.model_name or Consultation.ModelName.GPT_41
        logger.set_context_field("consultation_id", str(consultation.id))
        notify_consultation_job("FIND_THEMES", "RUNNING", consultation, user_id, job_id)
        question_parts = export_consultation_inputs_to_s3(consultation, consultation_code)
        logger.info(
            "Mirrored {question_parts} question parts to s3 for consultation '{consultation_code}'",
            question_parts=question_parts,
            consultation_code=consultation_code,
        )
        # A unique run prefix stops retries importing stale files from an earlier run.
        run_date = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d_%H-%M-%S-%f")
        # Filter for only open questions as they are the focus of finding themes.
        question_directories = [
            f"question_part_{number}"
            for number in consultation.question_set.filter(
                type=Question.QuestionType.OPEN, response__isnull=False
            )
            .order_by("number")
            .values_list("number", flat=True)
            .distinct()
        ]
        if not question_directories:
            complete_find_themes(consultation_code, run_date, user_id, model_name)
            notify_consultation_job("FIND_THEMES", "SUCCEEDED", consultation, user_id, job_id, run)
            return consultation_code
        run = RunTracker.create(
            len(question_directories),
            RunContext(consultation.id, run_date, user_id, str(model_name)),
        )
        for question_directory in question_directories:
            process_find_themes_question.enqueue(run, question_directory)
        return consultation_code
    except Exception:
        logger.exception(
            "Find-themes worker job failed for consultation_id={consultation_id}",
            consultation_id=consultation_id,
        )
        # Returning to setup gives users an explicit retry path after a failed worker job.
        with transaction.atomic():
            Consultation.objects.filter(
                id=consultation_id, stage=Consultation.Stage.FINDING_THEMES
            ).update(stage=Consultation.Stage.SETUP, running_job=None)
        raise


@job(
    "default",
    timeout=86400,
    on_failure=reset_assign_themes_after_worker_failure,
)  # Theme assignment can run for several hours.
def process_assign_themes(
    consultation_id: UUID,
    user_id: int,
    assignment_target: AssignmentTarget = "selected_themes",
    model_name: str | None = None,
) -> str:
    """Run either candidate or selected theme assignment.

    Candidate assignment runs immediately after finding themes so representative
    responses are available while users finalise themes. Selected assignment runs
    after finalisation and creates the annotations used for analysis.
    """
    rq_job = get_current_job()
    job_id = rq_job.id if rq_job else None
    # Candidate-theme mapping is an internal step of find-themes, which has its own messages.
    notifies_slack = assignment_target == "selected_themes"

    try:
        consultation = Consultation.objects.get(id=consultation_id)
    except Consultation.DoesNotExist:
        logger.info(
            "Consultation {consultation_id} no longer exists; skipping assign-themes",
            consultation_id=consultation_id,
        )
        return ""

    flow = ASSIGNMENT_FLOWS[assignment_target]
    if consultation.stage != flow.expected_stage:
        logger.warning(
            "Consultation {consultation_id} not in {expected_stage}; skipping assign-themes",
            consultation_id=consultation_id,
            expected_stage=flow.expected_stage,
            stage=consultation.stage,
        )
        return ""

    consultation_code = consultation.code
    resolved_model_name = model_name or consultation.model_name or Consultation.ModelName.GPT_41
    logger.set_context_field("consultation_id", str(consultation.id))
    if notifies_slack:
        notify_consultation_job("ASSIGN_THEMES", "RUNNING", consultation, user_id, job_id)

    try:
        run = run_assign_themes(consultation_code, resolved_model_name)
        flow.import_results(consultation_code, run.run_date)
        # The selected importer advances to ANALYSIS; candidate mapping stays in FINALISING_THEMES.
        Consultation.objects.filter(
            id=consultation_id,
            stage=flow.completed_stage,
            running_job=Consultation.RunningJob.ASSIGN_THEMES,
        ).update(running_job=None)
        if notifies_slack:
            notify_consultation_job(
                "ASSIGN_THEMES", "SUCCEEDED", consultation, user_id, job_id, run
            )
        return consultation_code
    except Exception:
        logger.exception(
            "Assign-themes worker job failed for consultation_id={consultation_id}",
            consultation_id=consultation_id,
        )
        _reset_assign_themes(consultation_id, assignment_target)
=======
        _reset_to_setup(consultation_id)
        if consultation is not None:
            _publish("FAILED", consultation, user_id)
>>>>>>> 4cb7c70d4 (backend/data_pipeline: Run find themes as one job per question. process_find_themes is now a coordinator: it exports the inputs, creates a)
        raise


@job("default", timeout=86400)  # 1 day
def import_consultation(
    consultation_name: str,
    consultation_code: str,
    user_id: UUID,
) -> UUID:
    """Import consultation setup data from S3."""
    from data_pipeline.sync.consultation_setup import (
        import_consultation_from_s3,
    )

    try:
        return import_consultation_from_s3(
            consultation_code=consultation_code,
            consultation_title=consultation_name,
            user_id=user_id,
        )
    except Exception:
        logger.exception(
            "import_consultation job failed for consultation_code={consultation_code} "
            "(consultation_name={consultation_name}, user_id={user_id})",
            consultation_code=consultation_code,
            consultation_name=consultation_name,
            user_id=user_id,
        )
        raise


@job("default", timeout=3600)
def import_candidate_themes(
    consultation_code: str,
    run_date: str,
    user_id: str | None = None,
    model_name: str | None = None,
) -> None:
    """Admin recovery wrapper for completing an existing S3 find-themes run."""
    complete_find_themes(
        consultation_code=consultation_code,
        run_date=run_date,
        user_id=user_id,
        model_name=model_name,
        allow_setup=True,
    )


@job("default", timeout=14400)
def import_response_annotations(
    consultation_code: str,
    run_date: str,
) -> None:
    """Import response annotations from S3 (assign-themes batch job output)."""
    from consultations.models import Consultation
    from data_pipeline.sync.response_annotations import (
        import_response_annotations_from_s3,
    )

    try:
        import_response_annotations_from_s3(
            consultation_code=consultation_code,
            timestamp=run_date,
        )
    except Exception:
        logger.exception(
            "import_response_annotations job failed for consultation_code={consultation_code}, "
            "run_date={run_date}",
            consultation_code=consultation_code,
            run_date=run_date,
        )
        raise
    finally:
        try:
            consultation = Consultation.objects.get(code=consultation_code)
            consultation.running_job = None
            consultation.save(update_fields=["running_job"])
        except Exception:
            logger.exception(
                "Failed to update running_job value for consultation_code={consultation_code} "
                "while importing response annotations",
                consultation_code=consultation_code,
            )


@job("default", timeout=3600)
def import_candidate_theme_responses(
    consultation_code: str,
    run_date: str,
) -> None:
    """Import candidate theme response mappings from S3 (assign-themes batch job output during finalising)."""
    from data_pipeline.sync.candidate_themes import (
        import_candidate_theme_responses_from_s3,
    )

    try:
        import_candidate_theme_responses_from_s3(
            consultation_code=consultation_code,
            timestamp=run_date,
        )
    except Exception:
        logger.exception(
            "import_candidate_theme_responses job failed for consultation_code={consultation_code}, "
            "run_date={run_date}",
            consultation_code=consultation_code,
            run_date=run_date,
        )
        raise

"""
RQ job wrappers for data pipeline operations.

These functions are designed to be executed asynchronously via RQ (Redis Queue).
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Literal, cast
from uuid import UUID

from django.conf import settings
from django.db import transaction
from rq import get_current_job

from consultations.models import Consultation, Question
from data_pipeline.assign_themes import assign_themes_for_question
from data_pipeline.find_themes import find_themes_for_question
from data_pipeline.notifications import JobStatus, JobType, notify_job_status
from data_pipeline.run_tracker import RunContext, RunTracker
from data_pipeline.sync.candidate_themes import (
    export_candidate_themes_to_s3,
    import_candidate_themes_from_s3,
)
from rq_context import job

logger = settings.LOGGER

AssignmentTarget = Literal["selected_themes", "candidate_themes"]


@dataclass(frozen=True)
class AssignmentFlow:
    expected_stage: str
    completed_stage: str


# Candidate mapping supports representative responses during theme finalisation.
# Selected mapping produces the final annotations consumed by analysis.
ASSIGNMENT_FLOWS: dict[AssignmentTarget, AssignmentFlow] = {
    "candidate_themes": AssignmentFlow(
        expected_stage=cast(str, Consultation.Stage.FINALISING_THEMES),
        completed_stage=cast(str, Consultation.Stage.FINALISING_THEMES),
    ),
    "selected_themes": AssignmentFlow(
        expected_stage=cast(str, Consultation.Stage.ASSIGNING_THEMES),
        completed_stage=cast(str, Consultation.Stage.ANALYSIS),
    ),
}


def notify_consultation_job(
    job_type: JobType,
    status: JobStatus,
    consultation: Consultation,
    user_id: int,
    job_id: str | None,
) -> None:
    notify_job_status(
        job_type=job_type,
        status=status,
        consultation_code=consultation.code,
        consultation_name=consultation.title,
        user_id=user_id,
        job_id=job_id,
    )


def notify_job_failed(rq_job, job_type: JobType) -> None:
    consultation = Consultation.objects.filter(id=rq_job.args[0]).only("code", "title").first()
    if consultation is None:
        return
    notify_consultation_job(job_type, "FAILED", consultation, rq_job.args[1], rq_job.id)


def _reset_to_setup(consultation_id: UUID) -> None:
    """Returning to setup gives users an explicit retry path after a failed run."""
    Consultation.objects.filter(id=consultation_id, stage=Consultation.Stage.FINDING_THEMES).update(
        stage=Consultation.Stage.SETUP, running_job=None
    )


def reset_find_themes_after_worker_failure(rq_job, connection, exception_type, value, traceback):
    """Recover state and notify on failure, including when RQ terminates the job before its
    own cleanup can run."""
    _reset_to_setup(rq_job.args[0])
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


def complete_legacy_find_themes(
    consultation_code: str,
    run_date: str,
    user_id: int | str | None = None,
    model_name: str | None = None,
    allow_setup: bool = False,
) -> None:
    """Import discovered themes and queue candidate-theme mapping.

    Worker runs only complete from FINDING_THEMES, so a run that was reset can't finish
    later; manual recovery sets allow_setup because the themes already exist in S3.
    This compatibility entry point is not used by active database-backed runs.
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
            stage=Consultation.Stage.FINALISING_THEMES,
            running_job=Consultation.RunningJob.ASSIGN_THEMES,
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
    return


def _finalise_run(
    run: RunTracker,
    job_type: JobType,
    complete: Callable[[Consultation, str | None], None],
    reset: Callable[[UUID], None],
    notify_failure: bool = True,
) -> None:
    """Shared completion for fan-out runs, so every job type handles a deleted consultation,
    a failed completion and the run's Redis keys the same way."""
    context = run.context
    rq_job = get_current_job()
    job_id = rq_job.id if rq_job else None
    try:
        consultation = Consultation.objects.get(id=context.consultation_id)
    except Consultation.DoesNotExist:
        logger.info(
            "Consultation {consultation_id} no longer exists; skipping {job_type} completion",
            consultation_id=context.consultation_id,
            job_type=job_type,
        )
        run.clear()
        return
    try:
        complete(consultation, job_id)
    except Exception:
        logger.exception(
            "{job_type} completion failed for consultation_id={consultation_id}",
            job_type=job_type,
            consultation_id=consultation.id,
        )
        reset(consultation.id)
        # The question jobs' on_failure doesn't notify, so completion reports its own failure.
        if notify_failure:
            notify_consultation_job(job_type, "FAILED", consultation, context.user_id, job_id)
        raise
    finally:
        run.clear()


def _complete_find_themes(run: RunTracker, consultation: Consultation, job_id: str | None) -> None:
    context = run.context
    if run.all_failed():
        # Completing would import nothing and leave the user with an empty theme set.
        raise RuntimeError(f"Every question failed in run {run}")
    moved = Consultation.objects.filter(
        pk=consultation.pk, stage=Consultation.Stage.FINDING_THEMES
    ).update(
        stage=Consultation.Stage.FINALISING_THEMES,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    )
    if not moved:
        return
    try:
        process_assign_themes.delay(
            consultation.id,
            context.user_id,
            "candidate_themes",
            context.model_name,
        )
    except Exception:
        _reset_assign_themes(consultation.id, "candidate_themes")
        raise
    if failed_questions := run.failed_items():
        logger.warning("Skipped questions: {failed_questions}", failed_questions=failed_questions)
    notify_consultation_job("FIND_THEMES", "SUCCEEDED", consultation, context.user_id, job_id)


def finalise_find_themes(run: RunTracker) -> None:
    """Advance once the last database-backed question job has reported in."""
    _finalise_run(run, "FIND_THEMES", partial(_complete_find_themes, run), _reset_to_setup)


def _count_killed_question(rq_job, finalise: Callable[[RunTracker], None]) -> None:
    """Count a question killed by a timeout or lost worker, whose own `finally` never ran."""
    run, question_id = rq_job.args
    run.report_done(str(question_id), partial(finalise, run), failed=True)


def _process_question(
    run: RunTracker,
    question_id: UUID,
    finalise: Callable[[RunTracker], None],
    process: Callable[[UUID], None],
) -> None:
    """Run one question of a fan-out run and report it, so the last question finalises.

    The error is re-raised so the question shows as a failed rq job; other questions are
    separate jobs, so they carry on regardless.
    """
    context = run.context
    with run.reporting(str(question_id), partial(finalise, run)):
        try:
            belongs_to_run = Question.objects.filter(
                id=question_id, consultation_id=context.consultation_id
            ).exists()
            if not belongs_to_run:
                raise ValueError(
                    f"Question {question_id} does not belong to consultation "
                    f"{context.consultation_id}"
                )
            process(question_id)
        except Exception:
            logger.exception(
                "Failed to process question {question_id} in run {run}",
                question_id=question_id,
                run=run,
            )
            raise


def count_question_after_worker_failure(rq_job, connection, exception_type, value, traceback):
    _count_killed_question(rq_job, finalise_find_themes)


# shortcut: a worker killed outright (e.g. by a deploy mid-run) is only noticed by rq after
# this timeout, so the consultation stays in FINDING_THEMES until then; add a stuck-run
# sweep, or shorten the timeout once real question durations are known.
@job("pipeline", timeout=86400, on_failure=count_question_after_worker_failure)  # Can take hours.
def process_find_themes_question(run: RunTracker, question_id: UUID) -> None:
    """Find themes for one question; a failure leaves that question out of the run."""
    _process_question(
        run,
        question_id,
        finalise_find_themes,
        partial(find_themes_for_question, model_name=run.context.model_name),
    )


@job(
    "default",
    timeout=86400,
    on_failure=reset_find_themes_after_worker_failure,
)
def process_find_themes(consultation_id: UUID, user_id: int) -> str:
    """Fan out one database-backed job per question; the last job finishes the run."""
    consultation = None
    rq_job = get_current_job()
    job_id = rq_job.id if rq_job else None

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
        model_name = consultation.model_name or Consultation.ModelName.GPT_41
        logger.set_context_field("consultation_id", str(consultation.id))
        notify_consultation_job("FIND_THEMES", "RUNNING", consultation, user_id, job_id)
        question_ids = list(
            consultation.question_set.filter(
                type=Question.QuestionType.OPEN, response__isnull=False
            )
            .order_by("number")
            .values_list("id", flat=True)
            .distinct()
        )
        if not question_ids:
            _reset_to_setup(consultation.id)
            notify_consultation_job("FIND_THEMES", "FAILED", consultation, user_id, job_id)
            return consultation.code
        run = RunTracker.create(
            len(question_ids), RunContext(consultation.id, user_id, str(model_name))
        )
        for question_id in question_ids:
            process_find_themes_question.enqueue(run, question_id)
        return consultation.code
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


def _complete_assign_themes(
    run: RunTracker, consultation: Consultation, job_id: str | None
) -> None:
    context = run.context
    assignment_target = cast(AssignmentTarget, context.options["assignment_target"])
    if failed_questions := run.failed_items():
        # Analysis must not start with unannotated questions; a retry skips persisted ones.
        raise RuntimeError(f"Failed to assign themes for questions: {failed_questions}")
    flow = ASSIGNMENT_FLOWS[assignment_target]
    moved = Consultation.objects.filter(
        id=consultation.id,
        stage=flow.expected_stage,
        running_job=Consultation.RunningJob.ASSIGN_THEMES,
    ).update(stage=flow.completed_stage, running_job=None)
    # Candidate-theme mapping is an internal step of find-themes, which has its own messages.
    if moved and assignment_target == "selected_themes":
        notify_consultation_job("ASSIGN_THEMES", "SUCCEEDED", consultation, context.user_id, job_id)


def finalise_assign_themes(run: RunTracker) -> None:
    """Advance once the last assign-themes question job has reported in."""
    assignment_target = cast(AssignmentTarget, run.context.options["assignment_target"])
    _finalise_run(
        run,
        "ASSIGN_THEMES",
        partial(_complete_assign_themes, run),
        partial(_reset_assign_themes, assignment_target=assignment_target),
        notify_failure=assignment_target == "selected_themes",
    )


def count_assign_question_after_worker_failure(
    rq_job, connection, exception_type, value, traceback
):
    _count_killed_question(rq_job, finalise_assign_themes)


# shortcut: same late detection of killed workers as process_find_themes_question.
@job("pipeline", timeout=86400, on_failure=count_assign_question_after_worker_failure)
def process_assign_themes_question(run: RunTracker, question_id: UUID) -> None:
    """Assign themes for one question; any failure fails the run once every question reports."""
    _process_question(
        run,
        question_id,
        finalise_assign_themes,
        partial(
            assign_themes_for_question,
            model_name=run.context.model_name,
            assignment_target=cast(AssignmentTarget, run.context.options["assignment_target"]),
        ),
    )


@job(
    "default",
    timeout=86400,
    on_failure=reset_assign_themes_after_worker_failure,
)
def process_assign_themes(
    consultation_id: UUID,
    user_id: int,
    assignment_target: AssignmentTarget = "selected_themes",
    model_name: str | None = None,
) -> str:
    """Fan out candidate or selected theme assignment as one job per question.

    Candidate assignment runs immediately after finding themes so representative
    responses are available while users finalise themes. Selected assignment runs
    after finalisation and creates the annotations used for analysis. The last
    question job finishes the run.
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

    resolved_model_name = model_name or consultation.model_name or Consultation.ModelName.GPT_41
    logger.set_context_field("consultation_id", str(consultation.id))
    if notifies_slack:
        notify_consultation_job("ASSIGN_THEMES", "RUNNING", consultation, user_id, job_id)

    try:
        question_ids = list(
            consultation.question_set.filter(has_free_text=True)
            .order_by("number")
            .values_list("id", flat=True)
        )
        run = RunTracker.create(
            len(question_ids),
            RunContext(
                consultation.id,
                user_id,
                str(resolved_model_name),
                options={"assignment_target": assignment_target},
            ),
        )
        if not question_ids:
            finalise_assign_themes(run)
        for question_id in question_ids:
            process_assign_themes_question.enqueue(run, question_id)
        return consultation.code
    except Exception:
        logger.exception(
            "Assign-themes worker job failed for consultation_id={consultation_id}",
            consultation_id=consultation_id,
        )
        _reset_assign_themes(consultation_id, assignment_target)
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
    complete_legacy_find_themes(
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

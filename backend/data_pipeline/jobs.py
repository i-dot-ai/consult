"""
RQ job wrappers for data pipeline operations.

These functions are designed to be executed asynchronously via RQ (Redis Queue).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, cast
from uuid import UUID

from django.conf import settings
from django.db import transaction
from rq import get_current_job

from consultations.models import Consultation
from data_pipeline.assign_themes import assign_themes as run_assign_themes
from data_pipeline.find_themes import find_themes as run_find_themes
from data_pipeline.notifications import JobStatus, JobType, notify_job_status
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


def notify_job_failed(rq_job, job_type: JobType) -> None:
    consultation = Consultation.objects.filter(id=rq_job.args[0]).only("code", "title").first()
    if consultation is None:
        return
    notify_job_status(
        job_type=job_type,
        status="FAILED",
        consultation_code=consultation.code,
        consultation_name=consultation.title,
        user_id=rq_job.args[1],
        job_id=rq_job.id,
    )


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
) -> None:
    """Import discovered themes and start mapping without enqueueing another worker job."""
    consultation = Consultation.objects.get(code=consultation_code)
    allowed_stages = {Consultation.Stage.SETUP, Consultation.Stage.FINDING_THEMES}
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
        consultation.stage = Consultation.Stage.FINALISING_THEMES
        consultation.running_job = Consultation.RunningJob.ASSIGN_THEMES
        consultation.save(update_fields=["stage", "running_job"])
    try:
        process_assign_themes.delay(
            consultation.id,
            resolved_user_id,
            "candidate_themes",
            resolved_model_name,
        )
    except Exception:
        Consultation.objects.filter(
            id=consultation.id,
            stage=Consultation.Stage.FINALISING_THEMES,
            running_job=Consultation.RunningJob.ASSIGN_THEMES,
        ).update(stage=Consultation.Stage.SETUP, running_job=None)
        raise


@job(
    "default",
    timeout=86400,
    on_failure=reset_find_themes_after_worker_failure,
)  # Theme discovery can run for several hours.
def process_find_themes(consultation_id: UUID, user_id: int) -> str:
    """Run theme discovery, persist its results, then start candidate-theme mapping."""
    rq_job = get_current_job()
    job_id = rq_job.id if rq_job else None

    def notify(status: JobStatus, skipped_questions: list[str] | None = None) -> None:
        notify_job_status(
            job_type="FIND_THEMES",
            status=status,
            consultation_code=consultation.code,
            consultation_name=consultation.title,
            user_id=user_id,
            job_id=job_id,
            skipped_questions=skipped_questions,
        )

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
        notify("RUNNING")
        question_parts = export_consultation_inputs_to_s3(consultation, consultation_code)
        logger.info(
            "Mirrored {question_parts} question parts to s3 for consultation '{consultation_code}'",
            question_parts=question_parts,
            consultation_code=consultation_code,
        )
        run = run_find_themes(consultation_code, model_name)
        complete_find_themes(
            consultation_code=consultation_code,
            run_date=run.run_date,
            user_id=user_id,
            model_name=model_name,
        )
        notify("SUCCEEDED", skipped_questions=run.skipped_questions)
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

    def notify(status: JobStatus, skipped_questions: list[str] | None = None) -> None:
        # Candidate-theme mapping is an internal step of find-themes, which has its own messages.
        if assignment_target != "selected_themes":
            return
        notify_job_status(
            job_type="ASSIGN_THEMES",
            status=status,
            consultation_code=consultation.code,
            consultation_name=consultation.title,
            user_id=user_id,
            job_id=job_id,
            skipped_questions=skipped_questions,
        )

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
    notify("RUNNING")

    try:
        run = run_assign_themes(consultation_code, resolved_model_name)
        flow.import_results(consultation_code, run.run_date)
        # The selected importer advances to ANALYSIS; candidate mapping stays in FINALISING_THEMES.
        Consultation.objects.filter(
            id=consultation_id,
            stage=flow.completed_stage,
            running_job=Consultation.RunningJob.ASSIGN_THEMES,
        ).update(running_job=None)
        notify("SUCCEEDED", skipped_questions=run.skipped_questions)
        return consultation_code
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
    complete_find_themes(
        consultation_code=consultation_code,
        run_date=run_date,
        user_id=user_id,
        model_name=model_name,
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

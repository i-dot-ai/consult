from uuid import UUID

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import connection

from consultations import models
from ingest.consultation_file import import_consultation_data, open_consultation_file
from rq_context import job

logger = settings.LOGGER


def mark_import_failed_after_worker_failure(
    rq_job, redis_connection, exception_type, value, traceback
):
    """Record the failure when RQ terminates the job before its own except block can run."""
    file_upload = (
        models.FileUpload.objects.filter(
            id=rq_job.args[0], status=models.FileUpload.Status.PROCESSING
        )
        .select_related("consultation")
        .first()
    )
    if file_upload is None:
        return
    file_upload.status = models.FileUpload.Status.FAILED
    file_upload.error_message = "The import was stopped before it finished."
    file_upload.save(update_fields=["status", "error_message"])
    models.Consultation.objects.filter(
        id=file_upload.consultation_id,
        survey_import_status=models.Consultation.SurveyImportStatus.FILE_UPLOADING,
    ).update(survey_import_status=models.Consultation.SurveyImportStatus.IMPORT_FAILED)


@job("default", timeout=86400, on_failure=mark_import_failed_after_worker_failure)
def add_consultation_job(file_upload_id: UUID) -> None:
    """Import consultation data from a raw file uploaded to storage."""
    file_upload = models.FileUpload.objects.select_related("consultation").get(id=file_upload_id)
    consultation = file_upload.consultation
    file_upload.status = models.FileUpload.Status.PROCESSING
    file_upload.error_message = ""
    file_upload.save(update_fields=["status", "error_message"])

    try:
        with default_storage.open(file_upload.s3_key, "rb") as uploaded_file:
            question_texts, response_rows = open_consultation_file(
                uploaded_file, file_upload.s3_key, consultation.data_source
            )
            import_consultation_data(consultation, question_texts, response_rows)
    except Exception as error:
        logger.exception(
            "add_consultation job failed for consultation_id={consultation_id}, "
            "file_upload_id={file_upload_id}",
            consultation_id=consultation.id,
            file_upload_id=file_upload.id,
        )
        file_upload.status = models.FileUpload.Status.FAILED
        file_upload.error_message = str(error)
        file_upload.save(update_fields=["status", "error_message"])
        consultation.survey_import_status = models.Consultation.SurveyImportStatus.IMPORT_FAILED
        consultation.save(update_fields=["survey_import_status"])
        raise

    file_upload.status = models.FileUpload.Status.COMPLETED
    file_upload.save(update_fields=["status"])
    consultation.survey_import_status = models.Consultation.SurveyImportStatus.PENDING_QUESTIONS
    consultation.save(update_fields=["survey_import_status"])


def delete_question_related_table(table: str, consultation_id: UUID):
    logger.info("Deleting records from table={table}", table=table)

    with connection.cursor() as cursor:
        sql = f"""
        DELETE FROM {table}
        WHERE question_id IN (
            SELECT id FROM consultations_question
            WHERE consultation_id = %s
        )"""  # nosec B608
        cursor.execute(sql, [consultation_id])


def delete_response_related_table(table: str, consultation_id: UUID):
    logger.info("Deleting records from table={table}", table=table)

    with connection.cursor() as cursor:
        sql = f"""
        DELETE FROM {table}
        WHERE response_id IN (
            SELECT r.id from consultations_response r
            JOIN consultations_question q ON r.question_id = q.id
            WHERE q.consultation_id = %s
        )"""  # nosec B608
        cursor.execute(sql, [consultation_id])


def delete_consultation_related_table(table: str, consultation_id: UUID):
    """Delete records from a table that directly references consultation_id"""
    logger.info("Deleting records from table={table}", table=table)

    with connection.cursor() as cursor:
        cursor.execute(
            f"DELETE FROM {table} WHERE consultation_id = %s",  # nosec B608
            [consultation_id],
        )


def delete_respondent_related_table(table: str, consultation_id: UUID):
    """Delete records from a table that references respondent_id"""
    logger.info("Deleting records from table={table}", table=table)

    with connection.cursor() as cursor:
        sql = f"""
        DELETE FROM {table}
        WHERE respondent_id IN (
            SELECT id FROM consultations_respondent
            WHERE consultation_id = %s
        )"""  # nosec B608
        cursor.execute(sql, [consultation_id])


def delete_response_annotation_themes(consultation_id: UUID):
    """Delete response annotation themes for a consultation"""
    with connection.cursor() as cursor:
        cursor.execute(  # nosec B608
            """
        DELETE FROM consultations_responseannotationtheme
        WHERE response_annotation_id IN (
            SELECT a.id from consultations_responseannotation a
            JOIN consultations_response r ON a.response_id = r.id
            JOIN consultations_question q ON r.question_id = q.id
            WHERE q.consultation_id = %s
        )""",
            [consultation_id],
        )


def delete_responses_in_batches(consultation_id: UUID, batch_size: int = 1000):
    """Delete responses in batches to avoid memory issues"""
    while True:
        with connection.cursor() as cursor:
            cursor.execute(  # nosec B608
                """
            DELETE FROM consultations_response
            WHERE ctid IN (
                SELECT cr.ctid
                FROM consultations_response cr
                JOIN consultations_question cq ON cr.question_id = cq.id
                WHERE cq.consultation_id = %s
                LIMIT %s
            );
            """,
                [consultation_id, batch_size],
            )
            logger.info("Deleted {batch_size} responses", batch_size=batch_size)

            if cursor.rowcount == 0:
                break


@job("default", timeout=28_800)  # 8 hours
def delete_consultation_job(consultation_id: UUID):
    """
    RQ job to delete a consultation and all related data.

    This job is executed asynchronously on the worker container.

    Args:
        consultation_id: UUID of the consultation to delete
    """

    try:
        # Fetch the consultation from database
        consultation = models.Consultation.objects.get(id=consultation_id)
        consultation_title = consultation.title
        consultation.running_job = models.Consultation.RunningJob.DELETE_CONSULTATION
        consultation.save(update_fields=["running_job"])
    except models.Consultation.DoesNotExist:
        logger.error(
            "Consultation {consultation_id} not found, may have already been deleted",
            consultation_id=consultation_id,
        )
        return

    try:
        # Delete related objects in order to avoid foreign key constraints
        logger.info(
            "Deleting consultation '{consultation_title}' (ID: {consultation_id})",
            consultation_title=consultation_title,
            consultation_id=consultation_id,
        )

        # Delete in dependency order to avoid foreign key violations
        logger.info("Deleting response annotation themes...")
        delete_response_annotation_themes(consultation_id)

        delete_response_related_table("consultations_candidatethemeresponse", consultation_id)
        delete_response_related_table("consultations_responseannotation", consultation_id)
        delete_response_related_table("consultations_responsereadby", consultation_id)

        logger.info("Deleting responses...")
        delete_responses_in_batches(consultation_id)

        delete_question_related_table("consultations_candidatetheme", consultation_id)
        delete_question_related_table("consultations_selectedtheme", consultation_id)

        delete_respondent_related_table("consultations_respondent_demographics", consultation_id)

        delete_consultation_related_table("consultations_question", consultation_id)
        delete_consultation_related_table("consultations_respondent", consultation_id)

        logger.info("Deleting consultation...")
        consultation.delete()

        logger.info(
            "Successfully deleted consultation '{consultation_title}' (ID: {consultation_id})",
            consultation_title=consultation_title,
            consultation_id=consultation_id,
        )

    except Exception:
        logger.exception(
            "Error deleting consultation '{consultation_title}' (ID: {consultation_id})",
            consultation_title=consultation_title,
            consultation_id=consultation_id,
        )
        raise

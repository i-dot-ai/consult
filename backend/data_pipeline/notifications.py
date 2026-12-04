import json
from typing import Literal

import urllib3
from django.conf import settings

from hosting_environment import HostingEnvironment

logger = settings.LOGGER
http = urllib3.PoolManager()

JobType = Literal["FIND_THEMES", "ASSIGN_THEMES"]
JobStatus = Literal["RUNNING", "SUCCEEDED", "FAILED"]


def build_slack_message(
    *,
    job_type: JobType,
    status: JobStatus,
    consultation_code: str,
    consultation_name: str,
    user_id: int | str,
    job_id: str | None,
    skipped_questions: list[str] | None = None,
) -> dict:
    titles = {
        "FIND_THEMES": {
            "RUNNING": "🚀 Finding themes for",
            "SUCCEEDED": "✅ Found themes for",
            "FAILED": "❌ Failed to find themes for",
        },
        "ASSIGN_THEMES": {
            "RUNNING": "🚀 Assigning themes for",
            "SUCCEEDED": "✅ Assigned themes for",
            "FAILED": "❌ Failed to assign themes for",
        },
    }
    title = f"{titles[job_type][status]} {consultation_name}"
    blocks: list[dict] = [
        {"type": "header", "text": {"type": "plain_text", "text": title}},
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Environment:*\n{settings.ENVIRONMENT}"},
                {"type": "mrkdwn", "text": f"*Consultation:*\n{consultation_code}"},
                {"type": "mrkdwn", "text": f"*User ID:*\n{user_id}"},
                {"type": "mrkdwn", "text": f"*Job ID:*\n`{job_id}`"},
            ],
        },
    ]
    if skipped_questions:
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "⚠️ *Skipped questions (failed and left out of this run):*\n"
                    + ", ".join(f"`{question}`" for question in skipped_questions),
                },
            }
        )
    if status == "SUCCEEDED":
        output_folder = "sign_off" if job_type == "FIND_THEMES" else "mapping"
        s3_url = (
            f"https://s3.console.aws.amazon.com/s3/buckets/{settings.AWS_BUCKET_NAME}"
            f"?prefix=app_data/consultations/{consultation_code}/outputs/{output_folder}/"
            f"&region={settings.AWS_REGION}"
        )
        blocks.append(
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "View data in S3"},
                        "url": s3_url,
                    }
                ],
            }
        )
    return {"text": title, "blocks": blocks}


def notify_job_status(
    *,
    job_type: JobType,
    status: JobStatus,
    consultation_code: str,
    consultation_name: str,
    user_id: int | str,
    job_id: str | None,
    skipped_questions: list[str] | None = None,
) -> None:
    """Never raises: a notification must not change the outcome of the job it reports on."""
    if not HostingEnvironment.is_deployed():
        return
    webhook_url = settings.THEMEFINDER_SLACK_WEBHOOK_URL
    if not webhook_url:
        logger.warning(
            "THEMEFINDER_SLACK_WEBHOOK_URL is not set; skipping {job_type} {status} "
            "notification for {consultation_code}",
            job_type=job_type,
            status=status,
            consultation_code=consultation_code,
        )
        return
    message = build_slack_message(
        job_type=job_type,
        status=status,
        consultation_code=consultation_code,
        consultation_name=consultation_name,
        user_id=user_id,
        job_id=job_id,
        skipped_questions=skipped_questions,
    )
    try:
        response = http.request(
            "POST",
            webhook_url,
            body=json.dumps(message).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        if response.status != 200:
            logger.error(
                "Slack webhook returned {status_code} for {job_type} {status} notification "
                "for {consultation_code}: {body}",
                status_code=response.status,
                job_type=job_type,
                status=status,
                consultation_code=consultation_code,
                body=response.data.decode("utf-8", errors="replace") if response.data else "",
            )
    except Exception:
        logger.exception(
            "Failed to send {job_type} {status} notification for {consultation_code}",
            job_type=job_type,
            status=status,
            consultation_code=consultation_code,
        )

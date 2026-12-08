import json
from unittest.mock import Mock, patch

from data_pipeline.models import PipelineRun
from data_pipeline.notifications import MESSAGE_TITLES, notify_job_status

RUN_DATE = "2026-12-07_09-00-00-000000"


def notify(**overrides):
    kwargs = {
        "job_type": "FIND_THEMES",
        "status": "RUNNING",
        "consultation_code": "consultation-code",
        "consultation_name": "Consultation",
        "user_id": 123,
        "job_id": "rq-job-id",
    }
    kwargs.update(overrides)
    notify_job_status(**kwargs)


def posted_message(http):
    request = http.request.call_args
    assert request.args[:2] == ("POST", "https://hooks.example.test/slack")
    assert request.kwargs["headers"] == {"Content-Type": "application/json"}
    assert request.kwargs["timeout"].total == 10
    return json.loads(request.kwargs["body"])


@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_running_message_has_title_and_fields_but_no_buttons(is_deployed, http, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    settings.ENVIRONMENT = "preprod"
    http.request.return_value = Mock(status=200)

    notify()

    message = posted_message(http)
    assert message["text"] == f"{MESSAGE_TITLES['FIND_THEMES']['RUNNING']} Consultation"
    assert [block["type"] for block in message["blocks"]] == ["header", "section"]
    assert [field["text"] for field in message["blocks"][1]["fields"]] == [
        "*Environment:*\npreprod",
        "*Consultation:*\nconsultation-code",
        "*User ID:*\n123",
        "*Job ID:*\n`rq-job-id`",
    ]


@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_succeeded_message_links_to_the_job_output_in_s3(is_deployed, http, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    settings.AWS_BUCKET_NAME = "consult-bucket"
    settings.AWS_REGION = "eu-west-2"
    http.request.return_value = Mock(status=200)

    notify(job_type="ASSIGN_THEMES", status="SUCCEEDED", run=PipelineRun(run_date=RUN_DATE))

    message = posted_message(http)
    assert message["text"] == f"{MESSAGE_TITLES['ASSIGN_THEMES']['SUCCEEDED']} Consultation"
    button = message["blocks"][2]["elements"][0]
    assert button["text"]["text"] == "View data in S3"
    assert button["url"] == (
        f"https://s3.console.aws.amazon.com/s3/buckets/{settings.AWS_BUCKET_NAME}"
        f"?prefix=app_data/consultations/consultation-code/outputs/mapping/{RUN_DATE}/"
        f"&region={settings.AWS_REGION}"
    )


@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_succeeded_message_without_a_run_has_no_output_link(is_deployed, http, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    http.request.return_value = Mock(status=200)

    notify(status="SUCCEEDED")

    assert [block["type"] for block in posted_message(http)["blocks"]] == ["header", "section"]


@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_succeeded_message_lists_skipped_questions_before_the_s3_link(is_deployed, http, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    http.request.return_value = Mock(status=200)

    notify(
        status="SUCCEEDED",
        run=PipelineRun(
            run_date=RUN_DATE, skipped_questions=["question_part_3", "question_part_7"]
        ),
    )

    blocks = posted_message(http)["blocks"]
    assert [block["type"] for block in blocks] == ["header", "section", "section", "actions"]
    assert blocks[2]["text"]["text"] == (
        "⚠️ *Skipped questions (failed and left out of this run):*\n"
        "`question_part_3`, `question_part_7`"
    )


@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_find_themes_output_lives_under_sign_off(is_deployed, http, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    http.request.return_value = Mock(status=200)

    notify(status="SUCCEEDED", run=PipelineRun(run_date=RUN_DATE))

    url = posted_message(http)["blocks"][2]["elements"][0]["url"]
    assert f"/outputs/sign_off/{RUN_DATE}/" in url


@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_failed_message_has_failure_title(is_deployed, http, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    http.request.return_value = Mock(status=200)

    notify(job_type="ASSIGN_THEMES", status="FAILED")

    assert (
        posted_message(http)["text"] == f"{MESSAGE_TITLES['ASSIGN_THEMES']['FAILED']} Consultation"
    )


@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=False)
def test_notifications_are_disabled_locally(is_deployed, http, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"

    notify()

    http.request.assert_not_called()


@patch("data_pipeline.notifications.logger")
@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_missing_webhook_is_logged_and_skipped(is_deployed, http, logger, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = ""

    notify()

    http.request.assert_not_called()
    logger.warning.assert_called_once()


@patch("data_pipeline.notifications.logger")
@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_rejected_webhook_call_is_logged_not_raised(is_deployed, http, logger, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    http.request.return_value = Mock(status=403, data=b"invalid_token")

    notify()

    logger.error.assert_called_once()
    assert logger.error.call_args.kwargs["status_code"] == 403
    assert logger.error.call_args.kwargs["body"] == "invalid_token"


@patch("data_pipeline.notifications.logger")
@patch("data_pipeline.notifications.http")
@patch("data_pipeline.notifications.HostingEnvironment.is_deployed", return_value=True)
def test_network_failure_is_logged_not_raised(is_deployed, http, logger, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    http.request.side_effect = ConnectionError("slack unreachable")

    notify()

    logger.exception.assert_called_once()

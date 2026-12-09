import json
from unittest.mock import Mock, patch

from data_pipeline.notifications import MESSAGE_TITLES, notify_job_status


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
def test_succeeded_message_has_title_and_fields_but_no_buttons(is_deployed, http, settings):
    settings.THEMEFINDER_SLACK_WEBHOOK_URL = "https://hooks.example.test/slack"
    http.request.return_value = Mock(status=200)

    notify(job_type="ASSIGN_THEMES", status="SUCCEEDED")

    message = posted_message(http)
    assert message["text"] == f"{MESSAGE_TITLES['ASSIGN_THEMES']['SUCCEEDED']} Consultation"
    assert [block["type"] for block in message["blocks"]] == ["header", "section"]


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

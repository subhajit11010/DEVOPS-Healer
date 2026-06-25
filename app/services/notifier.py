"""Notification Layer. Slack first (per brief's tech stack); email is a documented extension point."""
import json
import urllib.request

from app.core.config import settings


def send_slack_message(text: str) -> bool:
    if not settings.SLACK_WEBHOOK_URL:
        # TODO: real integration -- without a webhook configured we just log;
        # swap in `print`/logger for whatever logging setup the deployment uses.
        print(f"[notifier:mock] Slack message (no SLACK_WEBHOOK_URL set): {text}")
        return False

    data = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        settings.SLACK_WEBHOOK_URL, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except Exception as exc:  # noqa: BLE001
        print(f"[notifier] Slack send failed: {exc}")
        return False


def notify_new_recommendation(service_name: str, incident_id: str, hypothesis: str, action_type: str) -> None:
    send_slack_message(
        f":rotating_light: New incident on *{service_name}* (id: {incident_id})\n"
        f"Hypothesis: {hypothesis}\n"
        f"Recommended action: *{action_type}* -- awaiting approval."
    )

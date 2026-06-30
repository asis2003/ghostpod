"""
Alert dispatch. In demo mode this just logs and stores alerts in memory for
the dashboard to display ("Recent alerts" feed). Swap `send_webhook` for a
real `requests.post(SLACK_WEBHOOK_URL, json=...)` call in production.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone

from app.models.schemas import AlertPayload, PodRiskAssessment

ALERT_RISK_LEVELS = {"critical", "warning"}
_recent_alerts: deque[AlertPayload] = deque(maxlen=50)
_last_alert_per_pod: dict[str, str] = {}  # pod_key -> last alerted risk_level, avoids spamming every poll


def _pod_key(assessment: PodRiskAssessment) -> str:
    return f"{assessment.namespace}/{assessment.pod_name}"


def maybe_alert(assessment: PodRiskAssessment) -> AlertPayload | None:
    """Fire an alert if risk crossed into critical/warning since the last check."""
    key = _pod_key(assessment)
    previous = _last_alert_per_pod.get(key)

    if assessment.risk_level not in ALERT_RISK_LEVELS:
        _last_alert_per_pod[key] = assessment.risk_level
        return None

    if previous == assessment.risk_level:
        return None  # already alerted at this level, don't spam

    _last_alert_per_pod[key] = assessment.risk_level

    eta = assessment.minutes_to_memory_breach or assessment.minutes_to_cpu_breach or 0.0
    resource = "memory" if assessment.minutes_to_memory_breach is not None else "cpu"

    payload = AlertPayload(
        pod_name=assessment.pod_name,
        namespace=assessment.namespace,
        risk_level=assessment.risk_level,
        minutes_to_breach=round(eta, 1),
        resource=resource,
        message=assessment.reason,
    )
    send_webhook(payload)
    _recent_alerts.appendleft(payload)
    return payload


def send_webhook(payload: AlertPayload) -> None:
    """
    Stub for real alerting. Replace with e.g.:

        import requests
        requests.post(SLACK_WEBHOOK_URL, json={"text": format_slack_message(payload)})

    Kept as a no-op + log line here so the demo runs with zero external dependencies.
    """
    print(f"[ALERT][{payload.risk_level.upper()}] {payload.namespace}/{payload.pod_name}: {payload.message}")


def get_recent_alerts() -> list[AlertPayload]:
    return list(_recent_alerts)

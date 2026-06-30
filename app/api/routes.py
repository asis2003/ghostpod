from __future__ import annotations

from fastapi import APIRouter

from app.core import alerting
from app.core.collector import RollingMetricsStore
from app.core.trend_engine import assess_pod
from app.models.schemas import PodRiskAssessment

router = APIRouter()

# Populated by main.py at startup with the shared store instance.
metrics_store: RollingMetricsStore | None = None


def init_routes(store: RollingMetricsStore) -> None:
    global metrics_store
    metrics_store = store


@router.get("/api/pods", response_model=list[PodRiskAssessment])
def get_pod_assessments():
    if metrics_store is None:
        return []

    assessments = []
    for key, window in metrics_store.all_windows().items():
        if not window:
            continue
        assessment = assess_pod(window)
        alerting.maybe_alert(assessment)
        assessments.append(assessment)

    # Most at-risk first: critical > warning > watch > healthy, then by soonest ETA
    risk_order = {"critical": 0, "warning": 1, "watch": 2, "healthy": 3}
    assessments.sort(
        key=lambda a: (
            risk_order.get(a.risk_level, 4),
            a.minutes_to_memory_breach if a.minutes_to_memory_breach is not None else float("inf"),
        )
    )
    return assessments


@router.get("/api/alerts")
def get_alerts():
    return alerting.get_recent_alerts()

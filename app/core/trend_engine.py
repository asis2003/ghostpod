"""
Trend engine: fits a simple linear regression over a rolling window of
resource samples and extrapolates forward to estimate time-to-breach.

Deliberately uses plain linear regression (not a heavyweight ML model) —
the point of GhostPod is that even simple trend extrapolation beats static
thresholds for early warning. This keeps the logic auditable and fast
enough to run on every poll cycle for every pod in a large cluster.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from app.models.schemas import TrendResult, PodRiskAssessment, PodMetricSample


# Risk thresholds, in minutes-to-breach
CRITICAL_THRESHOLD_MIN = 5
WARNING_THRESHOLD_MIN = 15
WATCH_THRESHOLD_MIN = 30

# Minimum R^2 to trust a trend enough to alert on it. Low R^2 means the
# resource usage is noisy/oscillating (e.g. healthy GC sawtooth) rather
# than genuinely trending — this is what prevents false positives on
# normal oscillating workloads.
MIN_CONFIDENT_R_SQUARED = 0.6


@dataclass
class ResourceSeries:
    timestamps_min: np.ndarray  # minutes since first sample
    values: np.ndarray
    limit: float


def _fit_trend(series: ResourceSeries) -> TrendResult:
    """Fit y = slope*x + intercept via least squares, return slope per minute."""
    x = series.timestamps_min
    y = series.values

    if len(x) < 3 or np.allclose(x, x[0]):
        # Not enough variance in time to fit a meaningful trend yet.
        return TrendResult(
            slope_per_minute=0.0,
            r_squared=0.0,
            current_value=float(y[-1]) if len(y) else 0.0,
            limit_value=series.limit,
        )

    slope, intercept = np.polyfit(x, y, 1)
    y_pred = slope * x + intercept
    ss_res = np.sum((y - y_pred) ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

    return TrendResult(
        slope_per_minute=float(slope),
        r_squared=float(max(0.0, r_squared)),
        current_value=float(y[-1]),
        limit_value=series.limit,
    )


def _minutes_to_breach(trend: TrendResult) -> float | None:
    """
    Extrapolate the fitted line forward to estimate when it crosses the limit.
    Returns None if the trend isn't rising, or isn't confident enough to trust.
    """
    if trend.slope_per_minute <= 0:
        return None
    if trend.r_squared < MIN_CONFIDENT_R_SQUARED:
        return None

    remaining = trend.limit_value - trend.current_value
    if remaining <= 0:
        return 0.0  # already over limit

    return remaining / trend.slope_per_minute


def _classify_risk(mem_eta: float | None, cpu_eta: float | None) -> tuple[str, str]:
    candidates = [eta for eta in (mem_eta, cpu_eta) if eta is not None]
    if not candidates:
        return "healthy", "No concerning upward trend detected on memory or CPU."

    eta = min(candidates)
    resource = "memory" if eta == mem_eta else "cpu"

    if eta <= CRITICAL_THRESHOLD_MIN:
        return "critical", f"{resource} projected to hit its limit in ~{eta:.1f} min — imminent OOMKill/throttle risk."
    if eta <= WARNING_THRESHOLD_MIN:
        return "warning", f"{resource} trending toward its limit in ~{eta:.1f} min."
    if eta <= WATCH_THRESHOLD_MIN:
        return "watch", f"{resource} climbing steadily, ~{eta:.1f} min to limit if trend continues."
    return "healthy", f"{resource} trending up slightly but {eta:.1f} min to limit is not urgent."


def assess_pod(samples: Sequence[PodMetricSample]) -> PodRiskAssessment:
    """
    Given a time-ordered window of samples for a single pod, compute the
    full risk assessment: memory trend, CPU trend, and overall risk level.
    """
    if not samples:
        raise ValueError("assess_pod requires at least one sample")

    pod_name = samples[0].pod_name
    namespace = samples[0].namespace
    t0 = samples[0].timestamp

    minutes = np.array([(s.timestamp - t0).total_seconds() / 60.0 for s in samples])
    mem_values = np.array([s.memory_used_mb for s in samples])
    cpu_values = np.array([s.cpu_used_millicores for s in samples])
    mem_limit = samples[-1].memory_limit_mb
    cpu_limit = samples[-1].cpu_limit_millicores

    mem_series = ResourceSeries(minutes, mem_values, mem_limit)
    cpu_series = ResourceSeries(minutes, cpu_values, cpu_limit)

    mem_trend = _fit_trend(mem_series)
    cpu_trend = _fit_trend(cpu_series)

    mem_eta = _minutes_to_breach(mem_trend)
    cpu_eta = _minutes_to_breach(cpu_trend)

    risk_level, reason = _classify_risk(mem_eta, cpu_eta)

    return PodRiskAssessment(
        pod_name=pod_name,
        namespace=namespace,
        memory_trend=mem_trend,
        cpu_trend=cpu_trend,
        minutes_to_memory_breach=mem_eta,
        minutes_to_cpu_breach=cpu_eta,
        risk_level=risk_level,
        reason=reason,
    )

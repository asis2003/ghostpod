from datetime import datetime, timedelta, timezone

from app.core.trend_engine import assess_pod
from app.models.schemas import PodMetricSample


def make_samples(memory_values, memory_limit=512, cpu_values=None, cpu_limit=500):
    base = datetime.now(timezone.utc)
    cpu_values = cpu_values or [100] * len(memory_values)
    return [
        PodMetricSample(
            pod_name="test-pod",
            namespace="default",
            timestamp=base + timedelta(minutes=i),
            memory_used_mb=mem,
            memory_limit_mb=memory_limit,
            cpu_used_millicores=cpu,
            cpu_limit_millicores=cpu_limit,
        )
        for i, (mem, cpu) in enumerate(zip(memory_values, cpu_values))
    ]


def test_steady_leak_predicts_breach():
    # Memory climbing ~20MB/min toward a 512MB limit -- a real leak.
    values = [100 + 20 * i for i in range(10)]
    samples = make_samples(values)

    result = assess_pod(samples)

    assert result.risk_level in ("watch", "warning", "critical")
    assert result.minutes_to_memory_breach is not None
    assert result.minutes_to_memory_breach > 0


def test_flat_usage_is_healthy():
    values = [200, 201, 199, 200, 202, 198, 200, 201, 199, 200]
    samples = make_samples(values)

    result = assess_pod(samples)

    assert result.risk_level == "healthy"
    assert result.minutes_to_memory_breach is None


def test_oscillating_sawtooth_does_not_false_positive():
    # Healthy GC sawtooth: rises then drops repeatedly, never trending up overall.
    values = [100, 120, 140, 160, 100, 120, 140, 160, 100, 120]
    samples = make_samples(values)

    result = assess_pod(samples)

    # Low R^2 on a noisy/cyclical pattern should prevent a confident breach prediction.
    assert result.risk_level == "healthy"


def test_already_over_limit_returns_zero_eta():
    values = [400, 450, 500, 530, 540]
    samples = make_samples(values, memory_limit=512)

    result = assess_pod(samples)

    assert result.minutes_to_memory_breach == 0.0
    assert result.risk_level == "critical"

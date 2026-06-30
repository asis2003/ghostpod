"""
Simulates a realistic mix of Kubernetes pods for demo purposes:

- A slow memory leak pod (steady linear growth -> eventual OOMKill)
- A sudden spike pod (sharp jump simulating a request flood)
- A healthy oscillating pod (GC sawtooth pattern -- should NOT alert)
- A CPU throttling creep pod (gradual climb toward CPU limit)

Implements the same interface a real metrics source would (see
app/core/collector.py MetricsSource protocol), so swapping this out for
metrics-server or Prometheus requires no changes elsewhere in the app.
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone

from app.models.schemas import PodMetricSample


class PodScenario:
    def __init__(self, pod_name: str, namespace: str, memory_limit_mb: float, cpu_limit_millicores: float):
        self.pod_name = pod_name
        self.namespace = namespace
        self.memory_limit_mb = memory_limit_mb
        self.cpu_limit_millicores = cpu_limit_millicores

    def memory_at(self, t_minutes: float) -> float:
        raise NotImplementedError

    def cpu_at(self, t_minutes: float) -> float:
        raise NotImplementedError


class SlowLeakPod(PodScenario):
    """Steady linear memory growth -- the textbook leak."""

    def memory_at(self, t_minutes: float) -> float:
        base = self.memory_limit_mb * 0.3
        growth_rate = self.memory_limit_mb * 0.012  # ~1.2% of limit per minute
        noise = random.uniform(-3, 3)
        return min(base + growth_rate * t_minutes + noise, self.memory_limit_mb * 1.02)

    def cpu_at(self, t_minutes: float) -> float:
        return self.cpu_limit_millicores * 0.25 + random.uniform(-10, 10)


class SuddenSpikePod(PodScenario):
    """Flat baseline, then a sharp spike starting at t=8 minutes."""

    def memory_at(self, t_minutes: float) -> float:
        baseline = self.memory_limit_mb * 0.35 + random.uniform(-2, 2)
        if t_minutes < 8:
            return baseline
        spike_progress = min((t_minutes - 8) / 4.0, 1.0)
        return baseline + spike_progress * self.memory_limit_mb * 0.55

    def cpu_at(self, t_minutes: float) -> float:
        return self.cpu_limit_millicores * 0.3 + random.uniform(-15, 15)


class HealthyOscillatingPod(PodScenario):
    """GC sawtooth -- rises and drops in a cycle, never approaching the limit."""

    def memory_at(self, t_minutes: float) -> float:
        cycle = t_minutes % 6.0
        base = self.memory_limit_mb * 0.4
        sawtooth = (cycle / 6.0) * self.memory_limit_mb * 0.15
        return base + sawtooth + random.uniform(-2, 2)

    def cpu_at(self, t_minutes: float) -> float:
        return self.cpu_limit_millicores * 0.2 + 20 * math.sin(t_minutes) + random.uniform(-5, 5)


class CpuThrottleCreepPod(PodScenario):
    """Gradual CPU climb -- simulates an inefficient retry loop building up."""

    def memory_at(self, t_minutes: float) -> float:
        return self.memory_limit_mb * 0.45 + random.uniform(-3, 3)

    def cpu_at(self, t_minutes: float) -> float:
        base = self.cpu_limit_millicores * 0.3
        growth_rate = self.cpu_limit_millicores * 0.018
        return min(base + growth_rate * t_minutes + random.uniform(-8, 8), self.cpu_limit_millicores * 1.05)


def build_default_fleet() -> list[PodScenario]:
    return [
        SlowLeakPod("payments-worker-7d8f9", "production", memory_limit_mb=512, cpu_limit_millicores=500),
        SuddenSpikePod("checkout-api-2c4e1", "production", memory_limit_mb=1024, cpu_limit_millicores=1000),
        HealthyOscillatingPod("auth-service-9a1b3", "production", memory_limit_mb=256, cpu_limit_millicores=250),
        CpuThrottleCreepPod("notification-consumer-5f6a2", "production", memory_limit_mb=384, cpu_limit_millicores=300),
        HealthyOscillatingPod("inventory-sync-3e7d4", "production", memory_limit_mb=512, cpu_limit_millicores=400),
    ]


def sample_fleet_at(fleet: list[PodScenario], t_minutes: float, start_time: datetime) -> list[PodMetricSample]:
    """Generate one sample per pod in the fleet at the given simulated minute offset."""
    timestamp = start_time + timedelta(minutes=t_minutes)
    return [
        PodMetricSample(
            pod_name=pod.pod_name,
            namespace=pod.namespace,
            timestamp=timestamp,
            memory_used_mb=round(pod.memory_at(t_minutes), 2),
            memory_limit_mb=pod.memory_limit_mb,
            cpu_used_millicores=round(pod.cpu_at(t_minutes), 2),
            cpu_limit_millicores=pod.cpu_limit_millicores,
        )
        for pod in fleet
    ]

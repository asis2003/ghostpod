"""
Metrics collector: maintains a rolling in-memory window of samples per pod
and exposes them for the trend engine. In production this would be backed
by a poll loop hitting metrics-server or a PromQL range query -- the
MetricsSource protocol below is the seam where that swap happens.
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Deque, Protocol

from app.models.schemas import PodMetricSample

# Keep the last N minutes of samples per pod. 15s poll interval * 40 = 10 min window.
WINDOW_SIZE = 40


class MetricsSource(Protocol):
    """Implement this against metrics-server or Prometheus to go from mock to real."""

    def poll(self) -> list[PodMetricSample]:
        ...


class RollingMetricsStore:
    """Thread-safe-enough for asyncio single-loop use: holds a deque per pod key."""

    def __init__(self, window_size: int = WINDOW_SIZE):
        self.window_size = window_size
        self._windows: dict[str, Deque[PodMetricSample]] = defaultdict(
            lambda: deque(maxlen=self.window_size)
        )

    @staticmethod
    def _key(sample: PodMetricSample) -> str:
        return f"{sample.namespace}/{sample.pod_name}"

    def add_samples(self, samples: list[PodMetricSample]) -> None:
        for sample in samples:
            self._windows[self._key(sample)].append(sample)

    def get_window(self, namespace: str, pod_name: str) -> list[PodMetricSample]:
        return list(self._windows.get(f"{namespace}/{pod_name}", []))

    def all_pod_keys(self) -> list[str]:
        return list(self._windows.keys())

    def all_windows(self) -> dict[str, list[PodMetricSample]]:
        return {key: list(window) for key, window in self._windows.items()}

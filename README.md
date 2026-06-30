# GhostPod — Real-Time Kubernetes Resource Leak Detector

GhostPod watches pod memory and CPU usage trends live and predicts **which pods will OOMKill or get evicted in the next N minutes** — before it happens. Instead of relying on static thresholds (alert fires only after the pod has already crossed 90% memory), GhostPod fits a trend line over each pod's recent resource usage and extrapolates forward to estimate **time-to-breach**.

This solves the classic SRE pain point: *"the alert fired after the crash, not before."*

## How it works

1. **Metrics collector** polls pod CPU/memory usage on an interval (mocked here, swappable for `metrics-server` / Prometheus).
2. **Time-series buffer** keeps a rolling window of recent samples per pod (in-memory, last N minutes).
3. **Trend engine** fits a linear regression over the rolling window to compute the growth rate (MB/min or % CPU/min).
4. **Risk predictor** extrapolates the trend against the pod's configured memory/CPU limit and computes **estimated minutes until breach**.
5. **Dashboard** shows all pods sorted by risk, with a live-updating heatmap.
6. **Alert webhook** (Slack-style) fires when a pod's time-to-breach drops under a configurable threshold (e.g. 10 minutes).

## Why trend extrapolation instead of static thresholds

A static threshold (e.g. "alert if memory > 85%") only tells you a pod is *already* in trouble. Two pods can both sit at 85% memory, but one has been flat for 6 hours (no risk) and the other gained 30% in the last 5 minutes (about to OOMKill). GhostPod distinguishes these by looking at the **rate of change**, not just the current value — predicting incidents minutes before they happen instead of reacting after.

## Project structure

```
ghostpod/
├── app/
│   ├── main.py              FastAPI app + routes
│   ├── core/
│   │   ├── trend_engine.py  Linear regression / extrapolation logic
│   │   ├── collector.py     Metrics polling loop
│   │   └── alerting.py      Webhook dispatch
│   ├── api/
│   │   └── routes.py        REST + WebSocket endpoints
│   └── models/
│       └── schemas.py       Pydantic models
├── mock_data/
│   └── pod_simulator.py     Simulates realistic pod memory leak / spike scenarios
├── static/                  Dashboard JS/CSS
├── templates/                Dashboard HTML
├── scripts/
│   └── run_demo.sh
├── docs/
│   └── architecture.md
└── tests/
    └── test_trend_engine.py
```

## Running locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000` for the live dashboard.

## Swapping mock data for real Kubernetes

Replace `mock_data/pod_simulator.py` with a real implementation of the `MetricsSource` interface in `app/core/collector.py` that queries `metrics-server` (via the Kubernetes Python client) or Prometheus (via PromQL `container_memory_working_set_bytes`). No other code changes needed — the trend engine and predictor work on the same `PodMetricSample` schema regardless of source.

## Scenarios simulated

- **Slow memory leak** — steady linear growth until OOMKill
- **Sudden spike** — sharp jump simulating a bad request flood
- **Healthy oscillation** — normal sawtooth pattern from GC cycles (should NOT trigger alerts — this is the key test of trend-vs-threshold logic)
- **CPU throttling creep** — gradual CPU climb toward the configured limit

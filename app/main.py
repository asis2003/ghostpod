"""
GhostPod -- Real-Time Kubernetes Resource Leak Detector

Entry point: starts a background task that simulates polling pod metrics
every 15s (the same cadence a real metrics-server poll loop would use),
feeds samples into the rolling store, and serves a dashboard + REST API
for live risk assessments.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from fastapi.responses import HTMLResponse

from app.api.routes import router, init_routes
from app.core.collector import RollingMetricsStore
from mock_data.pod_simulator import build_default_fleet, sample_fleet_at

POLL_INTERVAL_SECONDS = 3  # sped up for demo purposes; real deployments would use 15s

store = RollingMetricsStore()
fleet = build_default_fleet()
sim_start_time = datetime.now(timezone.utc)
sim_minute_counter = {"t": 0.0}


async def polling_loop():
    """Background task simulating a real metrics polling loop."""
    while True:
        samples = sample_fleet_at(fleet, sim_minute_counter["t"], sim_start_time)
        store.add_samples(samples)
        sim_minute_counter["t"] += 0.5  # each tick simulates 30s of cluster time
        await asyncio.sleep(POLL_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_routes(store)
    task = asyncio.create_task(polling_loop())
    yield
    task.cancel()


app = FastAPI(title="GhostPod", lifespan=lifespan)
app.include_router(router)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})

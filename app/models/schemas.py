"""
Data models shared across the collector, trend engine, and API layer.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class PodMetricSample(BaseModel):
    """A single point-in-time resource reading for a pod."""
    pod_name: str
    namespace: str
    timestamp: datetime
    memory_used_mb: float
    memory_limit_mb: float
    cpu_used_millicores: float
    cpu_limit_millicores: float


class TrendResult(BaseModel):
    """Output of the trend engine for one resource dimension."""
    slope_per_minute: float
    r_squared: float
    current_value: float
    limit_value: float


class PodRiskAssessment(BaseModel):
    """Final risk verdict for a pod, combining memory + CPU trends."""
    pod_name: str
    namespace: str
    memory_trend: TrendResult
    cpu_trend: TrendResult
    minutes_to_memory_breach: Optional[float] = Field(
        default=None, description="Estimated minutes until memory limit is hit, null if not trending up"
    )
    minutes_to_cpu_breach: Optional[float] = None
    risk_level: str = Field(description="healthy | watch | warning | critical")
    reason: str


class AlertPayload(BaseModel):
    pod_name: str
    namespace: str
    risk_level: str
    minutes_to_breach: float
    resource: str
    message: str

"""Pydantic models for the Rollback Decision skill."""

from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum


class Decision(str, Enum):
    ROLLBACK = "rollback"
    CONTINUE = "continue"


class Urgency(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RollbackDecisionInput(BaseModel):
    error_rate_before: float = Field(ge=0.0, description="Error rate before deployment (%)")
    error_rate_after: float = Field(ge=0.0, description="Error rate after deployment (%)")
    latency_p95_before: float = Field(ge=0.0, description="P95 latency before (ms)")
    latency_p95_after: float = Field(ge=0.0, description="P95 latency after (ms)")
    cpu_usage: float = Field(ge=0.0, le=100.0, description="Current CPU usage (%)")
    active_alerts: List[str] = Field(default_factory=list)
    log_snippet: str = ""


class RollbackDecisionOutput(BaseModel):
    decision: Decision
    confidence: float = Field(ge=0.0, le=1.0)
    urgency: Urgency
    contributing_factors: List[str]

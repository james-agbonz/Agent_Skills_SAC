"""Pydantic models for the Deployment Planning skill."""

from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DeploymentPlanningInput(BaseModel):
    repo_name: str
    branch: str
    commit_sha: str
    changed_files: List[str]
    has_db_migration: bool = False
    dependent_services: List[str] = Field(default_factory=list)
    environment: str = "production"


class DeploymentStep(BaseModel):
    order: int
    action: str
    target: str
    risk_level: RiskLevel
    rollback_action: Optional[str] = None


class DeploymentPlanningOutput(BaseModel):
    steps: List[DeploymentStep]
    overall_risk: RiskLevel
    estimated_downtime_minutes: int = 0
    requires_maintenance_window: bool = False

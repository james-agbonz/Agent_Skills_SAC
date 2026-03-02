"""Pydantic models for the Failure Analysis skill."""

from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum


class FailureCategory(str, Enum):
    DEPENDENCY_ERROR = "dependency_error"
    SYNTAX_ERROR = "syntax_error"
    TEST_FAILURE = "test_failure"
    TIMEOUT = "timeout"
    OOM = "out_of_memory"
    PERMISSION_ERROR = "permission_error"
    NETWORK_ERROR = "network_error"
    CONFIGURATION_ERROR = "configuration_error"
    INFRASTRUCTURE_ERROR = "infrastructure_error"
    UNKNOWN = "unknown"


class FailureAnalysisInput(BaseModel):
    build_id: str
    pipeline_stage: str  # e.g. "build", "test", "deploy", "lint"
    log_snippet: str
    exit_code: int
    changed_files: List[str] = Field(default_factory=list)


class FailureAnalysisOutput(BaseModel):
    failure_category: FailureCategory
    root_cause: str
    recommended_action: str
    is_flaky: bool = False
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)

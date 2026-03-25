"""Pydantic models for the FastAPI request/response layer."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class RunRequest(BaseModel):
    skill: str
    case_id: Optional[str] = None       # if None, use custom_input
    custom_input: Optional[Dict[str, Any]] = None
    vendor: str = "ollama"
    model: Optional[str] = None
    temperature: float = 0.0
    few_shot: bool = True
    reflect: bool = False


class RunResult(BaseModel):
    skill: str
    vendor: str
    model: Optional[str]
    temperature: float
    few_shot: bool
    reflect: bool
    case_id: Optional[str]
    case_name: Optional[str]
    parsed: Optional[Dict[str, Any]]
    raw_response: str
    json_parse_ok: bool
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_s: float
    cost_usd: Optional[float]
    emissions_kg_co2: Optional[float]
    correctness: Optional[Dict[str, Any]]     # vs deterministic baseline
    prometheus_validation: Optional[Dict[str, Any]]
    reflection_used: bool = False
    reflection_changed: bool = False


class ExperimentRequest(BaseModel):
    vendor: str = "ollama"
    model: Optional[str] = None
    skills: List[str] = ["deployment_planning", "failure_analysis", "rollback_decision"]
    n_runs: int = 3
    temperature: float = 0.0
    few_shot: bool = True
    reflect: bool = False


class JobStatus(BaseModel):
    job_id: str
    status: str          # "pending" | "running" | "done" | "error"
    progress: int        # 0–100
    message: str
    result_file: Optional[str] = None
    error: Optional[str] = None


class SkillInfo(BaseModel):
    name: str
    case_count: int
    key_fields: List[str]
    decision_field: str


class ModelInfo(BaseModel):
    vendor: str
    model_id: Optional[str]
    label: str

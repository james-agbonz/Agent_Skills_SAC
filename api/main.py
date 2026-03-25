"""
FastAPI backend for the Agent Skills comparative study dashboard.

Endpoints:
  POST /run              — run a single case against a model (sync)
  WS   /ws/run           — stream live agent token output
  GET  /results          — list past result files
  GET  /results/{id}     — get a specific result file
  GET  /skills           — list available skills + case counts
  GET  /fixtures/{skill} — get test cases for a skill
  GET  /models           — list known models per vendor
  POST /experiment       — launch async experiment (returns job_id)
  GET  /experiment/{id}  — poll async job status
  GET  /metrics          — Prometheus scrape endpoint
"""

from __future__ import annotations

import asyncio
import glob
import json
import os
import sys
import time
import traceback
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pricing import compute_cost_usd
from validation import PrometheusValidator
from exp_runner import SKILLS, score_correctness, serialize_output

from .models import (
    ExperimentRequest, JobStatus, ModelInfo, RunRequest, RunResult, SkillInfo,
)
from .job_runner import create_job, get_job, list_jobs, run_experiment_async

app = FastAPI(
    title="Agent Skills API",
    description="Comparative study: LLM agents vs deterministic systems",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.join(os.path.dirname(__file__), "..")
FIXTURES_DIR = os.path.join(BASE_DIR, "fixtures")
RESULTS_DIR = os.path.join(BASE_DIR, "results")

_prometheus = PrometheusValidator()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_fixture(skill: str) -> List[Dict]:
    path = os.path.join(FIXTURES_DIR, f"{skill}_cases.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"No fixture for skill: {skill}")
    with open(path) as f:
        return json.load(f)


def _run_single(req: RunRequest) -> RunResult:
    """Execute one agent call and return a RunResult."""
    if req.skill not in SKILLS:
        raise HTTPException(status_code=400, detail=f"Unknown skill: {req.skill}. Valid: {list(SKILLS.keys())}")

    skill_cfg = SKILLS[req.skill]
    input_cls = skill_cfg["input_cls"]
    agent_fn = skill_cfg["agent_fn"]
    det_fn = skill_cfg["det_fn"]
    key_fields = skill_cfg["key_fields"]
    decision_field = skill_cfg["decision_field"]

    # Resolve input
    case_name = None
    if req.case_id:
        cases = _load_fixture(req.skill)
        case = next((c for c in cases if c["id"] == req.case_id), None)
        if case is None:
            raise HTTPException(status_code=404, detail=f"Case {req.case_id} not found in {req.skill}")
        raw_input = case["input"]
        case_name = case.get("name")
    elif req.custom_input:
        raw_input = req.custom_input
    else:
        raise HTTPException(status_code=400, detail="Provide case_id or custom_input")

    inp = input_cls(**raw_input)

    # Run deterministic baseline
    det_output = serialize_output(det_fn(inp))

    # Run agent
    kwargs: Dict[str, Any] = {
        "vendor": req.vendor,
        "temperature": req.temperature,
        "few_shot": req.few_shot,
        "reflect": req.reflect,
    }
    if req.model:
        kwargs["model"] = req.model

    agent_result = agent_fn(inp, **kwargs)

    # Cost
    cost = compute_cost_usd(
        req.vendor, req.model,
        agent_result.get("input_tokens", 0),
        agent_result.get("output_tokens", 0),
    )

    # Correctness vs deterministic baseline
    correctness = score_correctness(det_output, agent_result.get("parsed"), key_fields)

    # Prometheus validation
    prom_result = None
    if req.skill in ("rollback_decision", "failure_analysis"):
        agent_decision = (agent_result.get("parsed") or {}).get(decision_field, "")
        prom_result = _prometheus.validate(req.skill, raw_input, agent_decision)

    return RunResult(
        skill=req.skill,
        vendor=req.vendor,
        model=req.model,
        temperature=req.temperature,
        few_shot=req.few_shot,
        reflect=req.reflect,
        case_id=req.case_id,
        case_name=case_name,
        parsed=agent_result.get("parsed"),
        raw_response=agent_result.get("raw_response", ""),
        json_parse_ok=agent_result.get("json_parse_ok", False),
        input_tokens=agent_result.get("input_tokens", 0),
        output_tokens=agent_result.get("output_tokens", 0),
        total_tokens=agent_result.get("total_tokens", 0),
        latency_s=agent_result.get("latency_s", 0.0),
        cost_usd=round(cost, 8) if cost is not None else None,
        emissions_kg_co2=agent_result.get("emissions_kg_co2"),
        correctness=correctness,
        prometheus_validation=prom_result,
        reflection_used=agent_result.get("reflection_used", False),
        reflection_changed=agent_result.get("reflection_changed", False),
    )


# ── Routes ────────────────────────────────────────────────────────────────────

@app.post("/run", response_model=RunResult)
def run_case(req: RunRequest):
    """Run a single test case against a chosen model (synchronous)."""
    return _run_single(req)


@app.websocket("/ws/run")
async def ws_run(websocket: WebSocket):
    """
    WebSocket endpoint for live-streaming agent output.

    Client sends a JSON RunRequest; server responds with incremental text
    chunks and a final JSON result message.

    Protocol:
        client → {"skill": ..., "vendor": ..., ...}
        server → {"type": "token", "text": "..."}  (repeated)
        server → {"type": "result", "data": {...}}
        server → {"type": "error", "message": "..."}
    """
    await websocket.accept()
    try:
        raw = await websocket.receive_text()
        req = RunRequest(**json.loads(raw))

        # Stream a "thinking" indicator while the agent runs
        await websocket.send_json({"type": "token", "text": "⏳ Calling agent..."})

        loop = asyncio.get_event_loop()
        result: RunResult = await loop.run_in_executor(None, lambda: _run_single(req))

        # Stream the raw response token by token (word chunks)
        raw_text = result.raw_response or ""
        words = raw_text.split(" ")
        for chunk in words:
            await websocket.send_json({"type": "token", "text": chunk + " "})
            await asyncio.sleep(0.01)  # pacing

        await websocket.send_json({"type": "result", "data": result.model_dump()})

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass


@app.get("/skills", response_model=List[SkillInfo])
def list_skills():
    """List available skills with case counts and field info."""
    result = []
    for name, cfg in SKILLS.items():
        try:
            cases = _load_fixture(name)
            count = len(cases)
        except Exception:
            count = 0
        result.append(SkillInfo(
            name=name,
            case_count=count,
            key_fields=cfg["key_fields"],
            decision_field=cfg["decision_field"],
        ))
    return result


@app.get("/fixtures/{skill}")
def get_fixtures(skill: str):
    """Return all test cases for a skill."""
    return _load_fixture(skill)


@app.get("/models", response_model=List[ModelInfo])
def list_models():
    """Return known models per vendor."""
    return [
        ModelInfo(vendor="ollama", model_id=None, label="Ollama (local default)"),
        ModelInfo(vendor="ollama", model_id="qwen2", label="Ollama — Qwen2"),
        ModelInfo(vendor="claude", model_id="claude-sonnet-4-20250514", label="Claude Sonnet 4"),
        ModelInfo(vendor="claude", model_id="claude-opus-4-20250514", label="Claude Opus 4"),
        ModelInfo(vendor="nvidia", model_id="qwen/qwen3-235b-a22b", label="NVIDIA Qwen3-235b"),
        ModelInfo(vendor="nvidia", model_id="nvidia/llama-3.3-nemotron-super-49b-v1", label="NVIDIA Nemotron-49b"),
        ModelInfo(vendor="nvidia", model_id="mistralai/devstral-2-123b-instruct-2512", label="NVIDIA Devstral-123b"),
        ModelInfo(vendor="nvidia", model_id="mistralai/mistral-small-24b-instruct", label="NVIDIA Mistral-Small-24b"),
        ModelInfo(vendor="nvidia", model_id="google/gemma-2-27b-it", label="NVIDIA Gemma-2-27b"),
        ModelInfo(vendor="gemini", model_id="gemini-2.0-flash", label="Gemini 2.0 Flash"),
        ModelInfo(vendor="gemini", model_id="gemini-1.5-pro", label="Gemini 1.5 Pro"),
    ]


@app.get("/results")
def list_results():
    """List all past experiment result files."""
    os.makedirs(RESULTS_DIR, exist_ok=True)
    files = sorted(
        glob.glob(os.path.join(RESULTS_DIR, "comparative_study_*.json")),
        reverse=True,
    )
    out = []
    for f in files:
        stat = os.stat(f)
        try:
            with open(f) as fh:
                meta = json.load(fh).get("metadata", {})
        except Exception:
            meta = {}
        out.append({
            "id": os.path.basename(f).replace(".json", ""),
            "filename": os.path.basename(f),
            "size_kb": round(stat.st_size / 1024, 1),
            "vendor": meta.get("vendor"),
            "model": meta.get("model"),
            "timestamp": meta.get("timestamp"),
            "skills": meta.get("skills", []),
            "few_shot": meta.get("few_shot", True),
            "reflect": meta.get("reflect", False),
        })
    return out


@app.get("/results/{result_id}")
def get_result(result_id: str):
    """Return a specific result file by ID (filename without .json)."""
    # Sanitize to prevent path traversal
    safe = os.path.basename(result_id)
    path = os.path.join(RESULTS_DIR, f"{safe}.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Result not found")
    with open(path) as f:
        return json.load(f)


@app.post("/experiment")
async def start_experiment(req: ExperimentRequest):
    """Launch an async experiment. Returns a job_id to poll."""
    for s in req.skills:
        if s not in SKILLS:
            raise HTTPException(status_code=400, detail=f"Unknown skill: {s}")

    job_id = create_job()
    asyncio.create_task(
        run_experiment_async(
            job_id=job_id,
            vendor=req.vendor,
            model=req.model,
            skills=req.skills,
            n_runs=req.n_runs,
            temperature=req.temperature,
            few_shot=req.few_shot,
            reflect=req.reflect,
        )
    )
    return {"job_id": job_id, "status": "pending"}


@app.get("/experiment/{job_id}", response_model=JobStatus)
def get_experiment_status(job_id: str):
    """Poll the status of an async experiment job."""
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.get("/metrics")
def metrics():
    """
    Prometheus text-format metrics endpoint.
    Scraped by prometheus/prometheus.yml.
    Uses prometheus-fastapi-instrumentator if installed; otherwise returns basic stats.
    """
    try:
        from prometheus_fastapi_instrumentator import Instrumentator
        # Instrumentator is set up at startup — just return its registry
        from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
        from fastapi.responses import Response
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
    except ImportError:
        return {"status": "prometheus_fastapi_instrumentator not installed"}


@app.get("/health")
def health():
    return {"status": "ok", "prometheus_available": _prometheus.is_available()}

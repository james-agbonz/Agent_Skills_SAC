"""
Async job runner for experiment tasks.

Uses a simple in-memory dict — jobs survive the request cycle but not
a server restart. For persistence, results are written to disk by
exp_runner._save_and_log as usual.
"""

from __future__ import annotations

import asyncio
import traceback
import uuid
from typing import Dict

from .models import JobStatus

# job_id → JobStatus
_JOBS: Dict[str, JobStatus] = {}


def create_job() -> str:
    job_id = str(uuid.uuid4())
    _JOBS[job_id] = JobStatus(
        job_id=job_id,
        status="pending",
        progress=0,
        message="Queued",
    )
    return job_id


def get_job(job_id: str) -> JobStatus | None:
    return _JOBS.get(job_id)


def list_jobs() -> list[JobStatus]:
    return list(_JOBS.values())


async def run_experiment_async(
    job_id: str,
    vendor: str,
    model: str | None,
    skills: list[str],
    n_runs: int,
    temperature: float,
    few_shot: bool,
    reflect: bool,
) -> None:
    """
    Run a full experiment in a background asyncio task.
    Updates job status in _JOBS as it progresses.
    """
    import sys
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

    from exp_runner import run_skill_experiment, _save_and_log

    job = _JOBS[job_id]
    job.status = "running"
    job.message = "Starting experiment..."
    job.progress = 0

    all_results = []
    total = len(skills)

    try:
        for i, skill_name in enumerate(skills, 1):
            job.message = f"Running skill {i}/{total}: {skill_name}"
            job.progress = int((i - 1) / total * 90)

            # Run in thread pool so we don't block the event loop
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                lambda sn=skill_name: run_skill_experiment(
                    skill_name=sn,
                    vendor=vendor,
                    temperature=temperature,
                    n_runs=n_runs,
                    model=model,
                    few_shot=few_shot,
                    reflect=reflect,
                ),
            )
            all_results.append(result)

        job.message = "Saving results..."
        job.progress = 95

        import os
        results_dir = os.path.join(os.path.dirname(__file__), "..", "results")
        os.makedirs(results_dir, exist_ok=True)

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: _save_and_log(
                all_results, vendor, model, [temperature], n_runs,
                "results", few_shot=few_shot, reflect=reflect,
            ),
        )

        job.status = "done"
        job.progress = 100
        job.message = "Experiment complete."

    except Exception as exc:
        job.status = "error"
        job.error = traceback.format_exc()
        job.message = f"Error: {exc}"

"""Agent-based failure analysis using LLM."""

import json
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from agents.base_agent import run_agent_skill, load_skill
from schemas.failure_analysis import FailureAnalysisInput


def analyze_failure(inp: FailureAnalysisInput, vendor: str = "ollama",
                    temperature: float = 0.0, model: str = None,
                    few_shot: bool = True) -> dict:
    """
    Analyze a pipeline failure via LLM reasoning.

    Returns the raw agent result dict with parsed JSON and metadata.
    """
    system_prompt = load_skill("failure_analysis", include_examples=few_shot)

    prompt = f"""Analyze the following CI/CD pipeline failure.

Input:
- Build ID: {inp.build_id}
- Pipeline stage: {inp.pipeline_stage}
- Exit code: {inp.exit_code}
- Changed files: {json.dumps(inp.changed_files)}
- Log snippet:
```
{inp.log_snippet}
```"""

    kwargs = {}
    if model:
        kwargs["model"] = model

    result = run_agent_skill(
        prompt=prompt,
        vendor=vendor,
        temperature=temperature,
        system=system_prompt,
        **kwargs,
    )
    return result

"""Agent-based rollback decision using LLM."""

import json
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from agents.base_agent import run_agent_skill, run_agent_skill_with_reflection, load_skill
from schemas.rollback_decision import RollbackDecisionInput


def decide_rollback(inp: RollbackDecisionInput, vendor: str = "ollama",
                    temperature: float = 0.0, model: str = None,
                    few_shot: bool = True, reflect: bool = False) -> dict:
    """
    Make a rollback decision via LLM reasoning.

    Returns the raw agent result dict with parsed JSON and metadata.
    """
    system_prompt = load_skill("rollback_decision", include_examples=few_shot)

    prompt = f"""Analyze the following post-deployment metrics and decide whether to rollback.

Input metrics:
- Error rate before deployment: {inp.error_rate_before}%
- Error rate after deployment: {inp.error_rate_after}%
- P95 latency before: {inp.latency_p95_before}ms
- P95 latency after: {inp.latency_p95_after}ms
- Current CPU usage: {inp.cpu_usage}%
- Active alerts: {json.dumps(inp.active_alerts)}
- Log snippet:
```
{inp.log_snippet}
```"""

    kwargs = {}
    if model:
        kwargs["model"] = model

    fn = run_agent_skill_with_reflection if reflect else run_agent_skill
    result = fn(
        prompt=prompt,
        vendor=vendor,
        temperature=temperature,
        system=system_prompt,
        **kwargs,
    )
    return result

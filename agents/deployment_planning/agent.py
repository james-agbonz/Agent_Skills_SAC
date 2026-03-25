"""Agent-based deployment planning using LLM."""

import json
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from agents.base_agent import run_agent_skill, run_agent_skill_with_reflection, load_skill
from schemas.deployment_planning import DeploymentPlanningInput


def plan_deployment(inp: DeploymentPlanningInput, vendor: str = "ollama",
                    temperature: float = 0.0, model: str = None,
                    few_shot: bool = True, reflect: bool = False) -> dict:
    """
    Generate a deployment plan via LLM reasoning.

    Returns the raw agent result dict with parsed JSON and metadata.
    """
    system_prompt = load_skill("deployment_planning", include_examples=few_shot)

    prompt = f"""Analyze the following deployment request and produce a deployment plan.

Input:
- Repository: {inp.repo_name}
- Branch: {inp.branch}
- Commit: {inp.commit_sha}
- Changed files: {json.dumps(inp.changed_files)}
- Has DB migration: {inp.has_db_migration}
- Dependent services: {json.dumps(inp.dependent_services)}
- Environment: {inp.environment}"""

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

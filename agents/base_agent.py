"""
Base agent utilities shared across all skill agents.

Provides:
- JSON response parsing (from LLM raw text)
- Standard agent execution wrapper with token tracking
"""

import json
import re
import time
from pathlib import Path
from typing import Dict, Optional, Callable

from .vendor_factory import call_llm

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"


def load_skill(skill_name: str, include_examples: Optional[bool] = None) -> str:
    """Load SKILL.md as the system prompt, optionally appending examples.md."""
    skill_dir = SKILLS_DIR / skill_name
    skill_md = skill_dir / "SKILL.md"
    config_path = skill_dir / "config.json"
    examples_md = skill_dir / "examples.md"

    system_prompt = skill_md.read_text(encoding="utf-8")

    if include_examples is None:
        if config_path.exists():
            config = json.loads(config_path.read_text(encoding="utf-8"))
            include_examples = config.get("include_examples", False)
        else:
            include_examples = False

    if include_examples and examples_md.exists():
        system_prompt += "\n\n" + examples_md.read_text(encoding="utf-8")

    return system_prompt


def parse_json_response(text: str) -> Optional[Dict]:
    """
    Extract the first JSON object from LLM output.
    Mirrors refactored_architecture/pricing_agent.py:111-120.
    """
    if not text:
        return None
    try:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        return None
    except Exception:
        return None


def run_agent_skill(
    prompt: str,
    vendor: str = "ollama",
    temperature: float = 0.0,
    system: str = "",
    **kwargs,
) -> Dict:
    """
    Execute an agent skill call and return standardized results.

    Returns:
        {
            "parsed": dict | None,       # Parsed JSON from LLM
            "raw_response": str,          # Raw LLM text
            "json_parse_ok": bool,
            "input_tokens": int,
            "output_tokens": int,
            "total_tokens": int,
            "latency_s": float,
        }
    """
    start = time.time()
    llm_result = call_llm(prompt, vendor=vendor, temperature=temperature,
                          system=system, **kwargs)
    latency = time.time() - start

    raw = llm_result["content"] or ""
    parsed = parse_json_response(raw)

    return {
        "parsed": parsed,
        "raw_response": raw,
        "json_parse_ok": parsed is not None,
        "input_tokens": llm_result["input_tokens"],
        "output_tokens": llm_result["output_tokens"],
        "total_tokens": llm_result["total_tokens"],
        "latency_s": round(latency, 4),
    }


REFLECTION_CRITIQUE_PROMPT = """You just produced this output:

{draft_json}

Critique it briefly: Did you miss any edge cases? Is every field correct and consistent?
If the output is already correct, respond with exactly: LGTM
If you found issues, respond with REVISED OUTPUT followed by the corrected JSON object."""


def run_agent_skill_with_reflection(
    prompt: str,
    vendor: str = "ollama",
    temperature: float = 0.0,
    system: str = "",
    **kwargs,
) -> Dict:
    """
    Execute an agent skill call with a self-critique reflection pass.

    The agent produces a draft, critiques it, and refines if needed.
    Returns the same shape as run_agent_skill, with extra fields:
        "reflection_used": bool
        "reflection_changed": bool   # True if critique led to a different output
        "draft_raw_response": str
        "total_tokens": int          # sum across both LLM calls
    """
    # Pass 1: initial draft
    draft = run_agent_skill(prompt, vendor=vendor, temperature=temperature,
                            system=system, **kwargs)

    draft_json_str = draft["raw_response"].strip()

    # Pass 2: self-critique
    critique_prompt = REFLECTION_CRITIQUE_PROMPT.format(draft_json=draft_json_str)
    start = time.time()
    critique_result = call_llm(critique_prompt, vendor=vendor,
                               temperature=temperature, system=system, **kwargs)
    critique_latency = time.time() - start
    critique_text = (critique_result["content"] or "").strip()

    # If the model says LGTM, keep the draft
    if critique_text.upper().startswith("LGTM"):
        result = dict(draft)
        result["reflection_used"] = True
        result["reflection_changed"] = False
        result["draft_raw_response"] = draft_json_str
        result["input_tokens"] += critique_result["input_tokens"]
        result["output_tokens"] += critique_result["output_tokens"]
        result["total_tokens"] += critique_result["total_tokens"]
        result["latency_s"] = round(draft["latency_s"] + critique_latency, 4)
        return result

    # Otherwise try to parse the revised JSON from the critique response
    revised_parsed = parse_json_response(critique_text)
    if revised_parsed is not None:
        return {
            "parsed": revised_parsed,
            "raw_response": critique_text,
            "json_parse_ok": True,
            "input_tokens": draft["input_tokens"] + critique_result["input_tokens"],
            "output_tokens": draft["output_tokens"] + critique_result["output_tokens"],
            "total_tokens": draft["total_tokens"] + critique_result["total_tokens"],
            "latency_s": round(draft["latency_s"] + critique_latency, 4),
            "reflection_used": True,
            "reflection_changed": True,
            "draft_raw_response": draft_json_str,
        }

    # Critique didn't produce valid JSON — fall back to draft
    result = dict(draft)
    result["reflection_used"] = True
    result["reflection_changed"] = False
    result["draft_raw_response"] = draft_json_str
    result["input_tokens"] += critique_result["input_tokens"]
    result["output_tokens"] += critique_result["output_tokens"]
    result["total_tokens"] += critique_result["total_tokens"]
    result["latency_s"] = round(draft["latency_s"] + critique_latency, 4)
    return result

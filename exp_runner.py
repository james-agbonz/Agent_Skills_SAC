"""
Experiment runner for the comparative study.

Runs all 3 skills × selected vendors, comparing deterministic vs agent outputs.
Captures latency, correctness, consistency, and token usage metrics.

Usage:
    python exp_runner.py                           # default: ollama, 5 runs
    python exp_runner.py --vendor claude --runs 20  # Claude, 20 runs
    python exp_runner.py --sweep                    # temperature sweep (0.0, 0.3, 0.5, 0.7, 1.0)
"""

import argparse
import json
import os
import statistics
import sys
import time
import tracemalloc
from datetime import datetime
from typing import Dict, List

import numpy as np
import requests
from codecarbon import EmissionsTracker
from scipy import stats as scipy_stats

sys.path.insert(0, os.path.dirname(__file__))

from pricing import compute_cost_usd

from schemas.deployment_planning import DeploymentPlanningInput
from schemas.failure_analysis import FailureAnalysisInput
from schemas.rollback_decision import RollbackDecisionInput

from deterministic.deployment_planning import plan_deployment as det_plan_deployment
from deterministic.failure_analysis import analyze_failure as det_analyze_failure
from deterministic.rollback_decision import decide_rollback as det_decide_rollback

from agents.deployment_planning.agent import plan_deployment as agent_plan_deployment
from agents.failure_analysis.agent import analyze_failure as agent_analyze_failure
from agents.rollback_decision.agent import decide_rollback as agent_decide_rollback


# ── Statistical helpers ───────────────────────────────────────────────────────

def correctness_stats(scores: list) -> Dict:
    """Compute 95% CI and one-sample t-test vs perfect score (1.0)."""
    n = len(scores)
    if n < 2:
        return {"correctness_ci_95": None, "correctness_p_value": None,
                "significantly_below_perfect": None}
    mean = float(np.mean(scores))
    sem = float(scipy_stats.sem(scores))
    if sem == 0.0:
        return {"correctness_ci_95": [round(mean, 4), round(mean, 4)],
                "correctness_p_value": None,
                "significantly_below_perfect": False if mean >= 1.0 else None}
    ci = scipy_stats.t.interval(0.95, df=n - 1, loc=mean, scale=sem)
    _, p_value = scipy_stats.ttest_1samp(scores, 1.0)
    return {
        "correctness_ci_95": [round(float(ci[0]), 4), round(float(ci[1]), 4)],
        "correctness_p_value": round(float(p_value), 4),
        "significantly_below_perfect": bool(p_value < 0.05 and mean < 1.0),
    }


# ── Skill Registry ──────────────────────────────────────────────────────────

SKILLS = {
    "deployment_planning": {
        "fixture": "fixtures/deployment_planning_cases.json",
        "input_cls": DeploymentPlanningInput,
        "det_fn": det_plan_deployment,
        "agent_fn": agent_plan_deployment,
        "key_fields": ["overall_risk", "requires_maintenance_window"],
        "decision_field": "overall_risk",
    },
    "failure_analysis": {
        "fixture": "fixtures/failure_analysis_cases.json",
        "input_cls": FailureAnalysisInput,
        "det_fn": det_analyze_failure,
        "agent_fn": agent_analyze_failure,
        "key_fields": ["failure_category", "is_flaky"],
        "decision_field": "failure_category",
    },
    "rollback_decision": {
        "fixture": "fixtures/rollback_decision_cases.json",
        "input_cls": RollbackDecisionInput,
        "det_fn": det_decide_rollback,
        "agent_fn": agent_decide_rollback,
        "key_fields": ["decision", "urgency"],
        "decision_field": "decision",
    },
}


def load_fixtures(fixture_path: str) -> List[Dict]:
    """Load test cases from JSON fixture file."""
    with open(os.path.join(os.path.dirname(__file__), fixture_path)) as f:
        return json.load(f)


def serialize_output(obj) -> Dict:
    """Convert Pydantic model or dict to plain dict for comparison."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    if hasattr(obj, "dict"):
        return obj.dict()
    return dict(obj)


def score_correctness(det_output: Dict, agent_parsed: Dict, key_fields: List[str]) -> Dict:
    """
    Score how well agent output matches deterministic baseline.

    Returns:
        {"overall": 0.0-1.0, "field_scores": {field: 0 or 1}, "decision_match": bool}
    """
    if agent_parsed is None:
        return {"overall": 0.0, "field_scores": {}, "decision_match": False}

    field_scores = {}
    for field in key_fields:
        det_val = det_output.get(field)
        agent_val = agent_parsed.get(field)
        if det_val is not None and agent_val is not None:
            # Normalize to string for comparison (handles enums)
            det_str = str(det_val).lower().strip()
            agent_str = str(agent_val).lower().strip()
            field_scores[field] = 1.0 if det_str == agent_str else 0.0
        else:
            field_scores[field] = 0.0

    overall = sum(field_scores.values()) / len(field_scores) if field_scores else 0.0
    decision_match = field_scores.get(key_fields[0], 0.0) == 1.0 if key_fields else False

    return {
        "overall": round(overall, 3),
        "field_scores": field_scores,
        "decision_match": decision_match,
    }


def run_skill_experiment(
    skill_name: str,
    vendor: str,
    temperature: float,
    n_runs: int,
    model: str = None,
    few_shot: bool = True,
    reflect: bool = False,
) -> Dict:
    """Run a full experiment for one skill."""
    skill = SKILLS[skill_name]
    cases = load_fixtures(skill["fixture"])
    input_cls = skill["input_cls"]
    det_fn = skill["det_fn"]
    agent_fn = skill["agent_fn"]
    key_fields = skill["key_fields"]

    case_results = []

    for case in cases:
        print(f"  Case {case['id']}: {case['name']}")
        inp = input_cls(**case["input"])

        # Run deterministic (with memory profiling)
        det_tracker = EmissionsTracker(
            project_name=f"det_{skill_name}_{case['id']}",
            save_to_file=False, log_level="error",
        )
        det_tracker.start()
        det_start = time.time()
        tracemalloc.start()
        det_output = serialize_output(det_fn(inp))
        _, det_peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        det_latency = time.time() - det_start
        det_emissions_kg = det_tracker.stop() or 0.0
        det_energy_wh = (det_tracker.final_emissions_data.energy_consumed or 0.0) * 1000
        det_peak_kb = det_peak_bytes / 1024

        # Run agent N times
        agent_runs = []
        for run_idx in range(n_runs):
            try:
                agent_kwargs = {"vendor": vendor, "temperature": temperature,
                               "few_shot": few_shot, "reflect": reflect}
                if model:
                    agent_kwargs["model"] = model

                # Retry once on timeout/connection errors
                agent_tracker = EmissionsTracker(
                    project_name=f"agent_{skill_name}_{case['id']}_r{run_idx}",
                    save_to_file=False, log_level="error",
                )
                agent_tracker.start()
                agent_result = None
                try:
                    for attempt in range(2):
                        try:
                            tracemalloc.start()
                            agent_result = agent_fn(inp, **agent_kwargs)
                            _, agent_peak_bytes = tracemalloc.get_traced_memory()
                            tracemalloc.stop()
                            break
                        except (requests.exceptions.ReadTimeout,
                                requests.exceptions.ConnectTimeout,
                                requests.exceptions.ConnectionError) as e:
                            tracemalloc.stop()
                            if attempt == 0:
                                print(f"    Run {run_idx+1}: timeout, retrying in 5s...")
                                time.sleep(5)
                                continue
                            raise
                    agent_emissions_kg = agent_tracker.stop() or 0.0
                except Exception:
                    if tracemalloc.is_tracing():
                        tracemalloc.stop()
                    agent_tracker.stop()
                    raise
                agent_energy_wh = (agent_tracker.final_emissions_data.energy_consumed or 0.0) * 1000
                agent_result["emissions_kg_co2"] = round(agent_emissions_kg, 9)
                agent_result["energy_wh"] = round(agent_energy_wh, 6)
                agent_result["peak_memory_kb"] = round(agent_peak_bytes / 1024, 2)

                # Cost per call
                cost = compute_cost_usd(
                    vendor, model,
                    agent_result.get("input_tokens", 0),
                    agent_result.get("output_tokens", 0),
                )
                agent_result["cost_usd"] = round(cost, 8) if cost is not None else None

                correctness = score_correctness(det_output, agent_result.get("parsed"), key_fields)
                agent_result["correctness"] = correctness
                agent_runs.append(agent_result)

                status = "OK" if correctness["decision_match"] else "MISMATCH"
                cost_str = f"${cost:.6f}" if cost is not None else "N/A"
                print(f"    Run {run_idx+1}: {status} "
                      f"(score={correctness['overall']:.2f}, "
                      f"tokens={agent_result.get('total_tokens', 0)}, "
                      f"latency={agent_result.get('latency_s', 0)*1000:.0f}ms, "
                      f"cost={cost_str})")
            except Exception as e:
                if tracemalloc.is_tracing():
                    tracemalloc.stop()
                print(f"    Run {run_idx+1}: ERROR — {e}")
                agent_runs.append({
                    "parsed": None,
                    "json_parse_ok": False,
                    "correctness": {"overall": 0.0, "field_scores": {}, "decision_match": False},
                    "total_tokens": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "latency_s": 0,
                    "emissions_kg_co2": 0.0,
                    "energy_wh": 0.0,
                    "peak_memory_kb": 0.0,
                    "cost_usd": None,
                    "error": str(e),
                })

        # Compute case-level summary
        successful = [r for r in agent_runs if r.get("json_parse_ok", False)]
        latencies = [r["latency_s"] for r in successful] if successful else [0]

        # Cost aggregation
        costs = [r["cost_usd"] for r in agent_runs if r.get("cost_usd") is not None]
        avg_cost = round(statistics.mean(costs), 8) if costs else None
        total_cost = round(sum(costs), 8) if costs else None

        # CI stats
        correctness_scores = [r["correctness"]["overall"] for r in agent_runs]
        ci_stats = correctness_stats(correctness_scores)

        # Memory aggregation
        mem_values = [r.get("peak_memory_kb", 0.0) for r in agent_runs
                      if r.get("peak_memory_kb") is not None]

        case_summary = {
            "case_id": case["id"],
            "case_name": case["name"],
            "expected": case.get("expected", {}),
            "deterministic_output": det_output,
            "deterministic_latency_ms": round(det_latency * 1000, 4),
            "det_peak_memory_kb": round(det_peak_kb, 2),
            "n_runs": n_runs,
            "json_parse_rate": len(successful) / n_runs if n_runs > 0 else 0,
            "avg_correctness": round(
                statistics.mean([r["correctness"]["overall"] for r in agent_runs]), 3
            ),
            "decision_match_rate": round(
                sum(1 for r in agent_runs if r["correctness"]["decision_match"]) / n_runs, 3
            ) if n_runs > 0 else 0,
            "unique_outputs": len(set(
                json.dumps(r.get("parsed"), sort_keys=True, default=str)
                for r in successful
            )) if successful else 0,
            "consistency": round(
                1.0 / len(set(
                    json.dumps(r.get("parsed"), sort_keys=True, default=str)
                    for r in successful
                )), 3
            ) if successful else 0,
            "agent_avg_latency_ms": round(statistics.mean(latencies) * 1000, 2),
            "agent_p95_latency_ms": round(
                sorted(latencies)[min(int(len(latencies) * 0.95), len(latencies) - 1)] * 1000, 2
            ) if latencies else 0,
            "agent_avg_tokens": round(statistics.mean(
                [r.get("total_tokens", 0) for r in successful]
            ), 1) if successful else 0,
            "avg_cost_per_call_usd": avg_cost,
            "total_cost_usd": total_cost,
            "avg_agent_peak_memory_kb": round(statistics.mean(mem_values), 2) if mem_values else 0.0,
            "det_emissions_kg_co2": round(det_emissions_kg, 9),
            "det_energy_wh": round(det_energy_wh, 6),
            "total_agent_emissions_kg_co2": round(
                sum(r.get("emissions_kg_co2", 0.0) for r in agent_runs), 9
            ),
            "avg_agent_emissions_per_run_kg_co2": round(
                statistics.mean([r.get("emissions_kg_co2", 0.0) for r in agent_runs]), 9
            ) if agent_runs else 0.0,
            "total_agent_energy_wh": round(
                sum(r.get("energy_wh", 0.0) for r in agent_runs), 6
            ),
            "agent_runs": agent_runs,
        }
        case_summary.update(ci_stats)
        case_results.append(case_summary)

    # Skill-level aggregation
    all_latencies = [c["agent_avg_latency_ms"] for c in case_results]
    all_correctness = [c["avg_correctness"] for c in case_results]
    all_decision_match = [c["decision_match_rate"] for c in case_results]
    all_parse_rates = [c["json_parse_rate"] for c in case_results]
    all_avg_emissions = [c["avg_agent_emissions_per_run_kg_co2"] for c in case_results]
    all_total_emissions = [c["total_agent_emissions_kg_co2"] for c in case_results]

    # Cost summary (skip None)
    skill_costs = [c["avg_cost_per_call_usd"] for c in case_results
                   if c.get("avg_cost_per_call_usd") is not None]
    skill_total_costs = [c["total_cost_usd"] for c in case_results
                         if c.get("total_cost_usd") is not None]

    # Memory summary
    all_mem = [c["avg_agent_peak_memory_kb"] for c in case_results
               if c.get("avg_agent_peak_memory_kb") is not None]

    # Skill-level CI (aggregate per-case means as sample)
    skill_ci = correctness_stats(all_correctness)

    summary = {
        "avg_correctness": round(statistics.mean(all_correctness), 3),
        "avg_decision_match_rate": round(statistics.mean(all_decision_match), 3),
        "avg_json_parse_rate": round(statistics.mean(all_parse_rates), 3),
        "avg_agent_latency_ms": round(statistics.mean(all_latencies), 2),
        "avg_det_latency_ms": round(statistics.mean(
            [c["deterministic_latency_ms"] for c in case_results]
        ), 4),
        "avg_tokens_per_call": round(statistics.mean(
            [c["agent_avg_tokens"] for c in case_results]
        ), 1),
        "avg_emissions_per_call_kg_co2": round(statistics.mean(all_avg_emissions), 9),
        "total_skill_emissions_kg_co2": round(sum(all_total_emissions), 9),
        "avg_cost_per_call_usd": round(statistics.mean(skill_costs), 8) if skill_costs else None,
        "total_cost_usd": round(sum(skill_total_costs), 8) if skill_total_costs else None,
        "avg_agent_peak_memory_kb": round(statistics.mean(all_mem), 2) if all_mem else 0.0,
    }
    summary.update(skill_ci)

    return {
        "skill": skill_name,
        "vendor": vendor,
        "model": model,
        "temperature": temperature,
        "few_shot": few_shot,
        "reflect": reflect,
        "n_runs_per_case": n_runs,
        "n_cases": len(cases),
        "summary": summary,
        "cases": case_results,
    }


def print_summary_table(results: List[Dict]):
    """Print a formatted comparison table."""
    print(f"\n{'='*130}")
    print(f"{'COMPARATIVE STUDY RESULTS':^130}")
    print(f"{'='*130}")
    print(f"{'Skill':<25} {'Vendor':<10} {'Model':<28} {'Temp':>5} {'Correct':>9} {'Decision':>9} "
          f"{'Parse%':>7} {'Det ms':>8} {'Agent ms':>10} {'Tokens':>8} {'CO2(ng/call)':>13} {'Cost(USD)':>12}")
    print(f"{'-'*25} {'-'*10} {'-'*28} {'-'*5} {'-'*9} {'-'*9} {'-'*7} {'-'*8} {'-'*10} {'-'*8} {'-'*13} {'-'*12}")

    for r in results:
        s = r["summary"]
        model_str = (r.get('model') or 'default')[:28]
        cost = s.get("avg_cost_per_call_usd")
        cost_str = f"${cost:.6f}" if cost is not None else "N/A"
        print(f"{r['skill']:<25} {r['vendor']:<10} {model_str:<28} {r['temperature']:>5.1f} "
              f"{s['avg_correctness']:>8.1%} {s['avg_decision_match_rate']:>8.1%} "
              f"{s['avg_json_parse_rate']:>6.0%} "
              f"{s['avg_det_latency_ms']:>8.3f} {s['avg_agent_latency_ms']:>10.1f} "
              f"{s['avg_tokens_per_call']:>8.0f} "
              f"{s['avg_emissions_per_call_kg_co2']*1e9:>13.2f} "
              f"{cost_str:>12}")

    print(f"{'='*130}")

    # Deterministic vs Probabilistic summary
    print(f"\n{'DETERMINISTIC vs PROBABILISTIC':^115}")
    print(f"{'='*115}")
    print(f"{'Dimension':<30} {'Microservice (Deterministic)':<35} {'Agent (Probabilistic)':<35}")
    print(f"{'-'*30} {'-'*35} {'-'*35}")
    print(f"{'Logic location':<30} {'Hard-coded rules in Python':<35} {'Prompt + LLM reasoning':<35}")
    print(f"{'Output':<30} {'Same result every time':<35} {'May vary per invocation':<35}")
    print(f"{'Avg latency':<30} {'Sub-millisecond':<35} "
          f"{statistics.mean([r['summary']['avg_agent_latency_ms'] for r in results]):.0f}ms average".ljust(35))
    avg_correctness = statistics.mean([r['summary']['avg_correctness'] for r in results])
    print(f"{'Correctness':<30} {'100% (is baseline)':<35} {f'{avg_correctness:.1%} match rate':<35}")
    avg_tokens = statistics.mean([r['summary']['avg_tokens_per_call'] for r in results])
    print(f"{'Token cost':<30} {'0':<35} {f'~{avg_tokens:.0f} tokens/call':<35}")
    avg_co2_ng = statistics.mean([r['summary']['avg_emissions_per_call_kg_co2'] for r in results]) * 1e9
    total_co2_mg = sum(r['summary']['total_skill_emissions_kg_co2'] for r in results) * 1e6
    print(f"{'Carbon/call':<30} {'~0 (CPU only)':<35} {f'~{avg_co2_ng:.2f} ng CO2/call':<35}")
    print(f"{'Total CO2 (local)':<30} {'(negligible)':<35} {f'{total_co2_mg:.4f} mg CO2':<35}")
    print(f"{'Failure mode':<30} {'Crashes (exception)':<35} {'Wrong answer (hallucination)':<35}")
    print(f"{'Testing':<30} {'Unit tests with assertions':<35} {'Consistency + correctness score':<35}")
    print(f"{'='*115}")


def append_experiment_log(results: List[Dict], vendor: str, model: str,
                          temperatures: List[float], n_runs: int):
    """Append a summary entry to EXPERIMENTS.md lab notebook."""
    experiments_path = os.path.join(os.path.dirname(__file__), "EXPERIMENTS.md")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    model_label = model or "default"

    lines = []

    # Create header if file doesn't exist
    if not os.path.exists(experiments_path):
        lines.append("# Experiment Log\n\n")
        lines.append("Auto-generated lab notebook from `exp_runner.py` runs.\n\n")

    lines.append(f"---\n\n")
    lines.append(f"## Run: {timestamp}\n\n")
    lines.append(f"- **Vendor**: {vendor}\n")
    lines.append(f"- **Model**: {model_label}\n")
    lines.append(f"- **Temperatures**: {temperatures}\n")
    lines.append(f"- **Runs per case**: {n_runs}\n\n")

    # Per-skill summary table
    lines.append(f"| Skill | Decision Match | Avg Correctness | Avg Latency (ms) | Avg Tokens | CO2 (ng/call) | Total CO2 (mg) | Cost (USD/call) |\n")
    lines.append(f"|-------|---------------|-----------------|-------------------|------------|---------------|----------------|------------------|\n")

    total_correctness = []
    total_tokens = []
    for r in results:
        s = r["summary"]
        cost = s.get("avg_cost_per_call_usd")
        cost_str = f"${cost:.6f}" if cost is not None else "N/A"
        lines.append(
            f"| {r['skill']} | {s['avg_decision_match_rate']:.1%} "
            f"| {s['avg_correctness']:.1%} "
            f"| {s['avg_agent_latency_ms']:.0f} "
            f"| {s['avg_tokens_per_call']:.0f} "
            f"| {s['avg_emissions_per_call_kg_co2']*1e9:.2f} "
            f"| {s['total_skill_emissions_kg_co2']*1e6:.4f} "
            f"| {cost_str} |\n"
        )
        total_correctness.append(s["avg_correctness"])
        total_tokens.append(s["avg_tokens_per_call"])

    # Overall summary
    if total_correctness:
        avg_c = statistics.mean(total_correctness)
        avg_t = statistics.mean(total_tokens)
        total_exp_co2_mg = sum(r["summary"]["total_skill_emissions_kg_co2"] for r in results) * 1e6
        total_costs = [r["summary"]["avg_cost_per_call_usd"] for r in results
                       if r["summary"].get("avg_cost_per_call_usd") is not None]
        cost_summary = f" | **Avg cost/call**: ${statistics.mean(total_costs):.6f}" if total_costs else ""
        lines.append(f"\n**Overall accuracy**: {avg_c:.1%} | **Avg tokens**: {avg_t:.0f} | **Total CO2**: {total_exp_co2_mg:.4f} mg{cost_summary}\n\n")

    with open(experiments_path, "a", encoding="utf-8") as f:
        f.writelines(lines)

    print(f"Experiment log appended to {experiments_path}")


# ── Known NVIDIA NIM model IDs ───────────────────────────────────────────────
NVIDIA_MODELS = {
    "nemotron-49b":      "nvidia/llama-3.3-nemotron-super-49b-v1",
    "devstral-123b":     "mistralai/devstral-2-123b-instruct-2512",
    "qwen3-235b":        "qwen/qwen3-235b-a22b",
    "mistral-small-24b": "mistralai/mistral-small-24b-instruct",
    "gemma2-27b":        "google/gemma-2-27b-it",
}


def _save_and_log(all_results, vendor, model, temperatures, n_runs, output_dir, few_shot=True, reflect=False):
    """Save one results JSON and append to EXPERIMENTS.md."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    model_slug = (model or "default").replace("/", "-").replace(".", "_")[:40]
    output_file = os.path.join(
        os.path.dirname(__file__),
        output_dir,
        f"comparative_study_{vendor}_{model_slug}_{timestamp}.json",
    )

    # Aggregate total cost
    all_costs = [r["summary"]["avg_cost_per_call_usd"] for r in all_results
                 if r["summary"].get("avg_cost_per_call_usd") is not None]

    with open(output_file, "w") as f:
        json.dump({
            "metadata": {
                "vendor": vendor,
                "model": model,
                "temperatures": temperatures,
                "runs_per_case": n_runs,
                "few_shot": few_shot,
                "reflect": reflect,
                "skills": [r["skill"] for r in all_results],
                "timestamp": timestamp,
                "total_experiment_emissions_kg_co2": round(
                    sum(r["summary"]["total_skill_emissions_kg_co2"] for r in all_results), 9
                ),
                "total_experiment_energy_wh": round(
                    sum(sum(c.get("total_agent_energy_wh", 0.0) for c in r["cases"])
                        for r in all_results), 6
                ),
                "total_experiment_cost_usd": round(sum(all_costs), 8) if all_costs else None,
            },
            "results": all_results,
        }, f, indent=2, default=str)
    print(f"\nResults saved to {output_file}")
    append_experiment_log(all_results, vendor, model, temperatures, n_runs)


def main():
    parser = argparse.ArgumentParser(description="Comparative Study Experiment Runner")
    parser.add_argument("--vendor", default="ollama",
                        choices=["ollama", "claude", "nvidia", "gemini", "zen"])
    parser.add_argument("--model", default=None,
                        help="Single model override (e.g. nvidia/llama-3.3-nemotron-super-49b-v1)")
    parser.add_argument("--models", nargs="+", default=None,
                        help=(
                            "Run multiple models in sequence, one results file each. "
                            "Use shorthand keys or full NIM IDs. "
                            f"Known shorthands: {list(NVIDIA_MODELS.keys())}"
                        ))
    parser.add_argument("--runs", type=int, default=5, help="Runs per test case")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--skills", nargs="+", default=list(SKILLS.keys()),
                        choices=list(SKILLS.keys()), help="Which skills to run")
    parser.add_argument("--sweep", action="store_true",
                        help="Run temperature sweep (0.0, 0.3, 0.5, 0.7, 1.0)")
    parser.add_argument("--zero-shot", action="store_true",
                        help="Disable few-shot examples in agent prompts (zero-shot mode)")
    parser.add_argument("--reflect", action="store_true",
                        help="Enable reflection loop: agent self-critiques and refines its answer")
    parser.add_argument("--output-dir", default="results", help="Output directory")
    args = parser.parse_args()

    few_shot = not args.zero_shot
    reflect = args.reflect

    os.makedirs(os.path.join(os.path.dirname(__file__), args.output_dir), exist_ok=True)
    temperatures = [0.0, 0.3, 0.5, 0.7, 1.0] if args.sweep else [args.temperature]

    # Resolve model list: --models takes precedence over --model
    if args.models:
        model_list = [NVIDIA_MODELS.get(m, m) for m in args.models]
    else:
        model_list = [args.model]  # may be None → vendor default

    for model in model_list:
        model_label = model or "default"
        if len(model_list) > 1:
            print(f"\n{'='*70}")
            print(f"  MODEL: {model_label}")
            print(f"{'='*70}")

        all_results = []
        for temp in temperatures:
            for skill_name in args.skills:
                print(f"\n{'#'*70}")
                print(f"# Skill: {skill_name} | Vendor: {args.vendor} | Model: {model_label} | Temp: {temp}")
                print(f"{'#'*70}")

                result = run_skill_experiment(
                    skill_name=skill_name,
                    vendor=args.vendor,
                    temperature=temp,
                    n_runs=args.runs,
                    model=model,
                    few_shot=few_shot,
                    reflect=reflect,
                )
                all_results.append(result)

        print_summary_table(all_results)
        _save_and_log(all_results, args.vendor, model, temperatures, args.runs,
                      args.output_dir, few_shot=few_shot, reflect=reflect)


if __name__ == "__main__":
    main()

# seen

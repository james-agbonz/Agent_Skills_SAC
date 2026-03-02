"""
Retroactively enrich existing result JSONs with:
  - cost_usd per agent run (from token counts × pricing)
  - avg_cost_per_call_usd / total_cost_usd per case
  - avg_cost_per_call_usd in skill summary
  - correctness_ci_95, correctness_p_value, significantly_below_perfect per case

Saves enriched copies alongside originals with _enriched suffix.

Usage:
    python enrich_results.py                          # process comparative_study/results/*.json
    python enrich_results.py --results-dir results/   # custom results dir
    python enrich_results.py --overwrite              # overwrite originals instead
"""

import argparse
import glob
import json
import os
import sys

import numpy as np
from scipy import stats

sys.path.insert(0, os.path.dirname(__file__))
from pricing import compute_cost_usd


def correctness_stats(scores: list[float]) -> dict:
    """Compute 95% CI and one-sample t-test vs perfect (1.0) for a list of scores."""
    n = len(scores)
    if n < 2:
        return {
            "correctness_ci_95": None,
            "correctness_p_value": None,
            "significantly_below_perfect": None,
        }
    mean = float(np.mean(scores))
    sem = float(stats.sem(scores))
    if sem == 0.0:
        # All identical — CI collapses to point, p-value undefined
        return {
            "correctness_ci_95": [round(mean, 4), round(mean, 4)],
            "correctness_p_value": None,
            "significantly_below_perfect": False if mean >= 1.0 else None,
        }
    ci = stats.t.interval(0.95, df=n - 1, loc=mean, scale=sem)
    t_stat, p_value = stats.ttest_1samp(scores, 1.0)
    return {
        "correctness_ci_95": [round(float(ci[0]), 4), round(float(ci[1]), 4)],
        "correctness_p_value": round(float(p_value), 4),
        "significantly_below_perfect": bool(p_value < 0.05 and mean < 1.0),
    }


def enrich_case(case: dict, vendor: str, model: str | None) -> dict:
    """Add cost_usd to each agent run and compute case-level cost + CI stats."""
    agent_runs = case.get("agent_runs", [])

    # Enrich each run with cost_usd
    for run in agent_runs:
        if run.get("cost_usd") is None:  # don't overwrite if already present
            input_tokens = run.get("input_tokens", 0)
            output_tokens = run.get("output_tokens", 0)
            cost = compute_cost_usd(vendor, model, input_tokens, output_tokens)
            run["cost_usd"] = round(cost, 8) if cost is not None else None

    # Case-level cost aggregates
    costs = [r["cost_usd"] for r in agent_runs if r.get("cost_usd") is not None]
    if costs:
        case["avg_cost_per_call_usd"] = round(float(np.mean(costs)), 8)
        case["total_cost_usd"] = round(float(sum(costs)), 8)
    else:
        case["avg_cost_per_call_usd"] = None
        case["total_cost_usd"] = None

    # Correctness CI stats (uses overall correctness score per run)
    scores = [r.get("correctness", {}).get("overall", 0.0) for r in agent_runs]
    ci_stats = correctness_stats(scores)
    case.update(ci_stats)

    return case


def enrich_result_block(result: dict) -> dict:
    """Enrich a single skill result block (15 cases)."""
    vendor = result.get("vendor", "")
    model = result.get("model")

    enriched_cases = [enrich_case(c, vendor, model) for c in result.get("cases", [])]
    result["cases"] = enriched_cases

    # Update skill summary with avg cost
    all_costs = [c["avg_cost_per_call_usd"] for c in enriched_cases
                 if c.get("avg_cost_per_call_usd") is not None]
    if all_costs:
        result["summary"]["avg_cost_per_call_usd"] = round(float(np.mean(all_costs)), 8)
        result["summary"]["total_cost_usd"] = round(float(sum(
            c["total_cost_usd"] for c in enriched_cases
            if c.get("total_cost_usd") is not None
        )), 8)
    else:
        result["summary"]["avg_cost_per_call_usd"] = None
        result["summary"]["total_cost_usd"] = None

    # Skill-level CI: aggregate per-case means as the sample
    case_means = [c["avg_correctness"] for c in enriched_cases]
    result["summary"].update(correctness_stats(case_means))

    return result


def enrich_file(input_path: str, output_path: str):
    """Load, enrich, and save one result JSON."""
    with open(input_path, encoding="utf-8") as f:
        data = json.load(f)

    results = data.get("results", [])
    data["results"] = [enrich_result_block(r) for r in results]
    data["metadata"]["enriched"] = True

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)

    print(f"  Enriched → {os.path.basename(output_path)}")


def main():
    parser = argparse.ArgumentParser(description="Enrich result JSONs with cost + CI stats")
    parser.add_argument("--results-dir", default="results",
                        help="Directory containing comparative_study_*.json files")
    parser.add_argument("--overwrite", action="store_true",
                        help="Overwrite originals instead of writing *_enriched.json copies")
    parser.add_argument("--skip-enriched", action="store_true", default=True,
                        help="Skip files already ending in _enriched.json (default: True)")
    args = parser.parse_args()

    results_dir = os.path.join(os.path.dirname(__file__), args.results_dir)
    pattern = os.path.join(results_dir, "comparative_study_*.json")
    files = sorted(glob.glob(pattern))

    # Skip already-enriched files
    if args.skip_enriched:
        files = [f for f in files if not f.endswith("_enriched.json")]

    if not files:
        print(f"No result files found in {results_dir}")
        return

    print(f"Found {len(files)} result file(s) to enrich:")
    for input_path in files:
        if args.overwrite:
            output_path = input_path
        else:
            base, ext = os.path.splitext(input_path)
            output_path = base + "_enriched" + ext
        enrich_file(input_path, output_path)

    print(f"\nDone. {len(files)} file(s) enriched.")


if __name__ == "__main__":
    main()

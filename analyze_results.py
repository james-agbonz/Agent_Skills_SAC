"""
Analyze comparative study results: produce a ranked model comparison and per-case insights.

Outputs:
  - analysis.md              — Human-readable Markdown report
  - analysis_summary.csv     — One row per vendor+model combo

CLI:
    python analyze_results.py
    python analyze_results.py --results-dir results/ --output analysis.md
    python analyze_results.py --reward-weights 0.5 0.2 0.15 0.15
                                               α    β    γ     δ
      where Reward = α·correctness − β·(agent_lat/det_lat_ratio)
                   − γ·cost_normalized − δ·co2_normalized
    python analyze_results.py --reward-preset accuracy
    python analyze_results.py --reward-preset balanced

Usage examples:
    python analyze_results.py --vendor nvidia
    python analyze_results.py --reward-weights 0.7 0.1 0.1 0.1   # accuracy-heavy
    python analyze_results.py --reward-preset speed               # speed-first preset
"""

import argparse
import csv
import glob
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))


# ── Reward weight presets ─────────────────────────────────────────────────────

REWARD_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "accuracy": (0.70, 0.10, 0.10, 0.10),
    "speed":    (0.30, 0.50, 0.10, 0.10),
    "cost":     (0.30, 0.10, 0.50, 0.10),
    "green":    (0.30, 0.10, 0.10, 0.50),
    "balanced": (0.50, 0.20, 0.15, 0.15),
}


# ── Data loading (mirrors visualize_results.py logic) ────────────────────────

def load_all_results(results_dir: str, vendor_filter: str | None = None) -> pd.DataFrame:
    """Load result JSONs into a flat DataFrame (one row per skill×vendor×model×temp×few_shot)."""
    pattern = os.path.join(results_dir, "comparative_study_*.json")
    files = sorted(glob.glob(pattern))
    files = [f for f in files if not f.endswith("_enriched.json")]

    rows = []
    seen: dict[tuple, str] = {}

    for filepath in files:
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        meta = data.get("metadata", {})
        file_vendor = meta.get("vendor", "")
        file_model = meta.get("model")
        file_ts = meta.get("timestamp", "")
        meta_few_shot = meta.get("few_shot", True)

        if vendor_filter and file_vendor.lower() != vendor_filter.lower():
            continue

        for result in data.get("results", []):
            skill = result.get("skill", "")
            vendor = result.get("vendor", file_vendor)
            model = result.get("model", file_model)
            temp = result.get("temperature", 0.0)
            few_shot = result.get("few_shot", meta_few_shot)
            summary = result.get("summary", {})

            key = (vendor, model or "", temp, skill, few_shot)
            if key in seen and seen[key] >= file_ts:
                continue
            seen[key] = file_ts

            rows.append({
                "skill": skill,
                "vendor": vendor,
                "model": model or "",
                "temperature": temp,
                "few_shot": few_shot,
                "avg_correctness": summary.get("avg_correctness", 0.0),
                "avg_decision_match_rate": summary.get("avg_decision_match_rate", 0.0),
                "avg_agent_latency_ms": summary.get("avg_agent_latency_ms", 0.0),
                "avg_det_latency_ms": summary.get("avg_det_latency_ms", 0.001),
                "avg_tokens_per_call": summary.get("avg_tokens_per_call", 0.0),
                "avg_emissions_per_call_kg_co2": summary.get("avg_emissions_per_call_kg_co2", 0.0),
                "avg_cost_per_call_usd": summary.get("avg_cost_per_call_usd"),
                "timestamp": file_ts,
            })

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df = df.sort_values("timestamp").drop_duplicates(
        subset=["vendor", "model", "temperature", "skill", "few_shot"], keep="last"
    )
    return df.reset_index(drop=True)


def load_cases(results_dir: str, vendor_filter: str | None = None) -> list[dict]:
    """Load all individual case results (flattened across files)."""
    pattern = os.path.join(results_dir, "comparative_study_*.json")
    files = sorted(glob.glob(pattern))
    files = [f for f in files if not f.endswith("_enriched.json")]

    cases = []
    seen: dict[tuple, str] = {}

    for filepath in files:
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        meta = data.get("metadata", {})
        file_vendor = meta.get("vendor", "")
        file_ts = meta.get("timestamp", "")
        meta_few_shot = meta.get("few_shot", True)

        if vendor_filter and file_vendor.lower() != vendor_filter.lower():
            continue

        for result in data.get("results", []):
            skill = result.get("skill", "")
            vendor = result.get("vendor", file_vendor)
            model = result.get("model")
            temp = result.get("temperature", 0.0)
            few_shot = result.get("few_shot", meta_few_shot)

            for case in result.get("cases", []):
                key = (vendor, model or "", temp, skill, case.get("case_id", ""), few_shot)
                if key in seen and seen[key] >= file_ts:
                    continue
                seen[key] = file_ts

                # Per-run field scores (for per-field failure analysis)
                field_scores_agg: dict[str, list[float]] = defaultdict(list)
                for run in case.get("agent_runs", []):
                    for field, score in run.get("correctness", {}).get("field_scores", {}).items():
                        field_scores_agg[field].append(float(score))

                cases.append({
                    "skill": skill,
                    "vendor": vendor,
                    "model": model or "",
                    "temperature": temp,
                    "few_shot": few_shot,
                    "case_id": case.get("case_id", ""),
                    "case_name": case.get("case_name", ""),
                    "avg_correctness": case.get("avg_correctness", 0.0),
                    "decision_match_rate": case.get("decision_match_rate", 0.0),
                    "consistency": case.get("consistency", 1.0),  # CLEAR: confidence proxy
                    "field_scores_agg": {
                        f: float(np.mean(v)) for f, v in field_scores_agg.items()
                    },
                    "input": case.get("expected", {}),
                })

    return cases


# ── Analysis helpers ──────────────────────────────────────────────────────────

def _safe_div(a: float, b: float, default: float = 0.0) -> float:
    return a / b if b != 0 else default


def _normalize(series: pd.Series) -> pd.Series:
    """Min-max normalize a pandas Series to [0, 1]."""
    mn, mx = series.min(), series.max()
    if mx == mn:
        return pd.Series([0.5] * len(series), index=series.index)
    return (series - mn) / (mx - mn)


def compute_composite_scores(
    df_model: pd.DataFrame,
    weights: tuple[float, float, float, float],
) -> pd.DataFrame:
    """
    Compute composite reward for each (vendor, model) combo.

    Reward(α,β,γ,δ) = α·correctness − β·lat_ratio_norm − γ·cost_norm − δ·co2_norm

    lat_ratio = avg_agent_latency_ms / avg_det_latency_ms
    Normalization: each component normalized to [0,1] across models.
    Higher is better.
    """
    alpha, beta, gamma, delta = weights

    df = df_model.copy()
    df["lat_ratio"] = df["avg_agent_latency_ms"] / df["avg_det_latency_ms"].clip(lower=0.001)

    # Handle missing cost: fill with mean of available, or 0 if all missing
    if df["avg_cost_per_call_usd"].isna().all():
        df["avg_cost_per_call_usd"] = 0.0
    else:
        df["avg_cost_per_call_usd"] = df["avg_cost_per_call_usd"].fillna(
            df["avg_cost_per_call_usd"].mean()
        )

    df["correctness_norm"] = _normalize(df["avg_correctness"])
    df["lat_ratio_norm"] = _normalize(df["lat_ratio"])
    df["cost_norm"] = _normalize(df["avg_cost_per_call_usd"])
    df["co2_norm"] = _normalize(df["avg_emissions_per_call_kg_co2"])

    df["composite_score"] = (
        alpha * df["correctness_norm"]
        - beta * df["lat_ratio_norm"]
        - gamma * df["cost_norm"]
        - delta * df["co2_norm"]
    )
    return df.sort_values("composite_score", ascending=False)


def best_per_metric(df_model: pd.DataFrame) -> dict[str, str]:
    """Return the display label of the best model per metric."""
    def best(col: str, ascending: bool = False) -> str:
        col_df = df_model.dropna(subset=[col])
        if col_df.empty:
            return "N/A"
        idx = col_df[col].idxmin() if ascending else col_df[col].idxmax()
        row = col_df.loc[idx]
        return f"{row['vendor']}/{row['model'] or 'default'}"

    return {
        "Best correctness": best("avg_correctness"),
        "Best decision match": best("avg_decision_match_rate"),
        "Lowest latency": best("avg_agent_latency_ms", ascending=True),
        "Lowest CO2/call": best("avg_emissions_per_call_kg_co2", ascending=True),
        "Lowest cost/call": best("avg_cost_per_call_usd", ascending=True),
    }


def temperature_sensitivity(df: pd.DataFrame) -> pd.DataFrame:
    """
    For models with sweep data (multiple temperatures), compute correctness std dev
    across temperatures as a proxy for temperature sensitivity.
    Uses few-shot data when available, else falls back to all data.
    """
    # Prefer few-shot data for this analysis
    df_fs = df[df["few_shot"] == True] if "few_shot" in df.columns else df
    if df_fs.empty:
        df_fs = df

    multi_temp = (
        df_fs.groupby(["vendor", "model"])["temperature"]
        .nunique()
        .loc[lambda s: s >= 2]
        .reset_index()
        .rename(columns={"temperature": "n_temps"})
    )
    if multi_temp.empty:
        return pd.DataFrame()

    records = []
    for _, row in multi_temp.iterrows():
        sub = df_fs[(df_fs["vendor"] == row["vendor"]) & (df_fs["model"] == row["model"])]
        # Average across skills for each temperature
        by_temp = sub.groupby("temperature")["avg_correctness"].mean()
        records.append({
            "vendor": row["vendor"],
            "model": row["model"],
            "n_temps": row["n_temps"],
            "correctness_std": round(float(by_temp.std()), 4),
            "correctness_range": round(float(by_temp.max() - by_temp.min()), 4),
            "temps_tested": sorted(by_temp.index.tolist()),
        })

    return pd.DataFrame(records).sort_values("correctness_std", ascending=True)


def case_difficulty(cases: list[dict]) -> pd.DataFrame:
    """Rank cases by avg correctness across all models (lowest = hardest)."""
    by_case: dict[str, list[float]] = defaultdict(list)
    by_case_name: dict[str, str] = {}
    by_case_skill: dict[str, str] = {}

    for c in cases:
        # Use few-shot cases for difficulty ranking (more data, established baseline)
        if not c.get("few_shot", True):
            continue
        key = f"{c['skill']}:{c['case_id']}"
        by_case[key].append(c["avg_correctness"])
        by_case_name[key] = c["case_name"]
        by_case_skill[key] = c["skill"]

    # Fall back to all cases if no few-shot data
    if not by_case:
        for c in cases:
            key = f"{c['skill']}:{c['case_id']}"
            by_case[key].append(c["avg_correctness"])
            by_case_name[key] = c["case_name"]
            by_case_skill[key] = c["skill"]

    records = [
        {
            "case_key": k,
            "skill": by_case_skill[k],
            "case_name": by_case_name[k],
            "avg_correctness_across_models": round(float(np.mean(v)), 3),
            "n_models": len(v),
        }
        for k, v in by_case.items()
    ]
    return pd.DataFrame(records).sort_values("avg_correctness_across_models")


def field_failure_analysis(cases: list[dict]) -> pd.DataFrame:
    """Which output fields are most often wrong across all models?"""
    field_scores: dict[str, list[float]] = defaultdict(list)

    for c in cases:
        for field, score in c["field_scores_agg"].items():
            field_scores[field].append(score)

    records = [
        {
            "field": f,
            "avg_score": round(float(np.mean(v)), 3),
            "fail_rate": round(1.0 - float(np.mean(v)), 3),
            "n_observations": len(v),
        }
        for f, v in field_scores.items()
    ]
    return pd.DataFrame(records).sort_values("fail_rate", ascending=False)


def compute_clear_metrics(cases: list[dict]) -> pd.DataFrame:
    """
    Compute CLEAR framework Confidence and Reliability axes from existing run data.

    No re-running required — derived from per-case consistency and correctness
    already recorded in result JSON files.

    Confidence (Assurance):
        Mean consistency score across cases per model.
        consistency = 1 / n_unique_outputs per case.
        1.0 = model always gives the same answer.  0.2 = 5 different answers across 5 runs.

    Reliability:
        1.0 - std_dev(avg_correctness across cases) per model.
        High reliability = stable performance across different test cases.
        Low reliability = model is unpredictable (great on some cases, terrible on others).
    """
    by_model: dict[tuple, dict[str, list]] = defaultdict(lambda: {"consistency": [], "correctness": []})

    for c in cases:
        key = (c["vendor"], c["model"], c.get("few_shot", True))
        by_model[key]["consistency"].append(c.get("consistency", 1.0))
        by_model[key]["correctness"].append(c.get("avg_correctness", 0.0))

    records = []
    for (vendor, model, few_shot), vals in by_model.items():
        consistency_vals = vals["consistency"]
        correctness_vals = vals["correctness"]
        confidence = float(np.mean(consistency_vals)) if consistency_vals else None
        reliability = (
            round(1.0 - float(np.std(correctness_vals)), 4)
            if len(correctness_vals) >= 2
            else None
        )
        records.append({
            "vendor": vendor,
            "model": model,
            "few_shot": few_shot,
            "confidence": round(confidence, 4) if confidence is not None else None,
            "reliability": reliability,
            "n_cases": len(correctness_vals),
        })

    return pd.DataFrame(records).sort_values("confidence", ascending=False)


def compute_fewshot_delta(
    df_model_fs: pd.DataFrame,
    df_model_zs: pd.DataFrame,
    weights: tuple[float, float, float, float],
) -> pd.DataFrame:
    """
    Compute per-model delta between few-shot and zero-shot correctness/reward.
    Returns DataFrame sorted by delta descending (biggest beneficiaries first).
    """
    if df_model_fs.empty or df_model_zs.empty:
        return pd.DataFrame()

    # Score each group independently (normalisation is within-group)
    fs_scored = compute_composite_scores(df_model_fs, weights)[
        ["vendor", "model", "avg_correctness", "composite_score"]
    ].rename(columns={"avg_correctness": "fs_correctness", "composite_score": "fs_reward"})

    zs_scored = compute_composite_scores(df_model_zs, weights)[
        ["vendor", "model", "avg_correctness", "composite_score"]
    ].rename(columns={"avg_correctness": "zs_correctness", "composite_score": "zs_reward"})

    merged = fs_scored.merge(zs_scored, on=["vendor", "model"], how="outer")
    merged["correctness_delta"] = merged["fs_correctness"] - merged["zs_correctness"]
    merged["reward_delta"] = merged["fs_reward"] - merged["zs_reward"]

    return merged.sort_values("correctness_delta", ascending=False).reset_index(drop=True)


# ── Markdown report builder ───────────────────────────────────────────────────

def _ranking_table_rows(ranked: pd.DataFrame) -> list[str]:
    """Return markdown table rows for a ranking DataFrame."""
    lines = []
    for rank, (_, row) in enumerate(ranked.iterrows(), 1):
        cost_str = f"${row['avg_cost_per_call_usd']:.6f}" if pd.notna(row.get("avg_cost_per_call_usd")) else "N/A"
        lines.append(
            f"| {rank} | {row['vendor']}/{row['model'] or 'default'} "
            f"| {row['avg_correctness']:.1%} "
            f"| {row['avg_decision_match_rate']:.1%} "
            f"| {row['avg_agent_latency_ms']:,.0f} "
            f"| {cost_str} "
            f"| {row['avg_emissions_per_call_kg_co2']*1e9:.2f} "
            f"| {row['composite_score']:.3f} |\n"
        )
    return lines


RANKING_HEADER = (
    "| Rank | Vendor/Model | Correctness | Decision Match | Latency (ms) "
    "| Cost (USD/call) | CO2 (ng/call) | Composite |\n"
    "|------|-------------|-------------|----------------|------------|"
    "-----------------|---------------|----------|\n"
)


def build_report(
    df: pd.DataFrame,
    df_model: pd.DataFrame,
    ranked: pd.DataFrame,
    cases: list[dict],
    weights: tuple[float, float, float, float],
    vendor_filter: str | None,
    clear_df: pd.DataFrame | None = None,
) -> str:
    lines = []
    alpha, beta, gamma, delta = weights

    lines.append("# Comparative Study Analysis Report\n")
    lines.append(f"Generated from {df['vendor'].nunique()} vendor(s), "
                 f"{df_model.shape[0]} model-skill combinations.\n")
    if vendor_filter:
        lines.append(f"> Filtered to vendor: **{vendor_filter}**\n")
    lines.append("\n")

    # ── Section 1: Model ranking ──────────────────────────────────────────────
    has_fs = "few_shot" in df_model.columns
    has_both = has_fs and df_model["few_shot"].nunique() > 1

    lines.append("## 1. Model Ranking (Composite Score)\n\n")
    lines.append(f"**Weights**: α={alpha} (correctness) β={beta} (latency) "
                 f"γ={gamma} (cost) δ={delta} (CO2)\n\n")

    if has_both:
        # Split into few-shot and zero-shot sub-tables
        df_fs = df_model[df_model["few_shot"] == True]
        df_zs = df_model[df_model["few_shot"] == False]

        lines.append("### 1a. Few-Shot Rankings\n\n")
        lines.append(RANKING_HEADER)
        ranked_fs = compute_composite_scores(df_fs, weights)
        lines.extend(_ranking_table_rows(ranked_fs))
        lines.append("\n")

        lines.append("### 1b. Zero-Shot Rankings\n\n")
        lines.append(RANKING_HEADER)
        ranked_zs = compute_composite_scores(df_zs, weights)
        lines.extend(_ranking_table_rows(ranked_zs))
        lines.append("\n")
    else:
        mode_label = ""
        if has_fs:
            mode_label = " (Few-Shot)" if df_model["few_shot"].iloc[0] else " (Zero-Shot)"
        lines.append(RANKING_HEADER)
        lines.extend(_ranking_table_rows(ranked))
        lines.append("\n")

    # ── Section 2: Best model per metric ─────────────────────────────────────
    lines.append("## 2. Best Model per Metric\n\n")
    bpm = best_per_metric(ranked)
    for metric, model_label in bpm.items():
        lines.append(f"- **{metric}**: {model_label}\n")
    lines.append("\n")

    # ── Section 3: Temperature sensitivity ───────────────────────────────────
    lines.append("## 3. Temperature Sensitivity\n\n")
    temp_df = temperature_sensitivity(df)
    if temp_df.empty:
        lines.append("_No temperature sweep data found. Run with `--sweep` to collect._\n\n")
    else:
        lines.append("Correctness std dev across temperatures (lower = more stable):\n\n")
        lines.append("| Vendor/Model | Temperatures | Correctness Std | Range |\n")
        lines.append("|-------------|-------------|-----------------|-------|\n")
        for _, row in temp_df.iterrows():
            lines.append(
                f"| {row['vendor']}/{row['model'] or 'default'} "
                f"| {row['temps_tested']} "
                f"| {row['correctness_std']:.4f} "
                f"| {row['correctness_range']:.4f} |\n"
            )
        lines.append("\n")

    # ── Section 4: Case difficulty ranking ───────────────────────────────────
    lines.append("## 4. Case Difficulty Ranking\n\n")
    lines.append("Cases ranked by avg correctness across all models (lowest = hardest):\n\n")
    diff_df = case_difficulty(cases)
    if diff_df.empty:
        lines.append("_No case data available._\n\n")
    else:
        lines.append("| Skill | Case | Avg Correctness | Models Tested |\n")
        lines.append("|-------|------|----------------|---------------|\n")
        for _, row in diff_df.head(15).iterrows():
            lines.append(
                f"| {row['skill']} "
                f"| {row['case_name']} "
                f"| {row['avg_correctness_across_models']:.1%} "
                f"| {row['n_models']} |\n"
            )
        lines.append("\n")

    # ── Section 5: Per-field failure analysis ─────────────────────────────────
    lines.append("## 5. Per-Field Failure Analysis\n\n")
    lines.append("Output fields ranked by failure rate across all models:\n\n")
    field_df = field_failure_analysis(cases)
    if field_df.empty:
        lines.append("_No field-level data available._\n\n")
    else:
        lines.append("| Field | Avg Score | Fail Rate | Observations |\n")
        lines.append("|-------|-----------|-----------|---------------|\n")
        for _, row in field_df.iterrows():
            lines.append(
                f"| {row['field']} "
                f"| {row['avg_score']:.1%} "
                f"| {row['fail_rate']:.1%} "
                f"| {row['n_observations']} |\n"
            )
        lines.append("\n")

    # ── Section 6: Reward weight sensitivity ─────────────────────────────────
    lines.append("## 6. Reward Weight Sensitivity\n\n")
    lines.append(
        "How does model ranking change under different operator priorities? "
        "(Top 3 per scenario)\n\n"
    )
    scenarios = {
        "Accuracy-first (α=0.8, β=0.1, γ=0.05, δ=0.05)": (0.8, 0.1, 0.05, 0.05),
        "Speed-first   (α=0.2, β=0.6, γ=0.1, δ=0.1)":    (0.2, 0.6, 0.1, 0.1),
        "Cost-first    (α=0.2, β=0.1, γ=0.6, δ=0.1)":    (0.2, 0.1, 0.6, 0.1),
        "Green-first   (α=0.2, β=0.1, γ=0.1, δ=0.6)":    (0.2, 0.1, 0.1, 0.6),
        "Balanced      (α=0.5, β=0.2, γ=0.15, δ=0.15)":  (0.5, 0.2, 0.15, 0.15),
    }
    for scenario_name, w in scenarios.items():
        ranked_s = compute_composite_scores(df_model, w)
        top3 = " > ".join(
            f"{r['vendor']}/{r['model'] or 'default'}"
            for _, r in ranked_s.head(3).iterrows()
        )
        lines.append(f"- **{scenario_name}**: {top3}\n")
    lines.append("\n")

    # ── Section 7: Few-Shot vs Zero-Shot Delta ────────────────────────────────
    if has_both:
        lines.append("## 7. Few-Shot vs Zero-Shot Delta\n\n")
        lines.append(
            "How much does each model benefit from few-shot examples? "
            "Delta = few-shot correctness − zero-shot correctness.\n"
            "Positive = model benefits from examples; near-zero = self-sufficient; "
            "negative = examples may hurt.\n\n"
        )

        df_fs_grp = df_model[df_model["few_shot"] == True]
        df_zs_grp = df_model[df_model["few_shot"] == False]
        delta_df = compute_fewshot_delta(df_fs_grp, df_zs_grp, weights)

        if delta_df.empty:
            lines.append("_Insufficient data for delta analysis._\n\n")
        else:
            lines.append(
                "| Model | FS Correct | ZS Correct | Delta | FS Reward | ZS Reward | Reward Δ |\n"
            )
            lines.append(
                "|-------|-----------|-----------|-------|-----------|-----------|----------|\n"
            )
            for _, row in delta_df.iterrows():
                fs_c = f"{row['fs_correctness']:.1%}" if pd.notna(row.get("fs_correctness")) else "N/A"
                zs_c = f"{row['zs_correctness']:.1%}" if pd.notna(row.get("zs_correctness")) else "N/A"
                delta_c = f"{row['correctness_delta']:+.1%}" if pd.notna(row.get("correctness_delta")) else "N/A"
                fs_r = f"{row['fs_reward']:.3f}" if pd.notna(row.get("fs_reward")) else "N/A"
                zs_r = f"{row['zs_reward']:.3f}" if pd.notna(row.get("zs_reward")) else "N/A"
                delta_r = f"{row['reward_delta']:+.3f}" if pd.notna(row.get("reward_delta")) else "N/A"
                lines.append(
                    f"| {row['vendor']}/{row['model'] or 'default'} "
                    f"| {fs_c} | {zs_c} | {delta_c} "
                    f"| {fs_r} | {zs_r} | {delta_r} |\n"
                )
            lines.append("\n")

            # Few-shot benefit ranking
            lines.append("### Few-Shot Benefit Analysis\n\n")
            lines.append("Models ranked by correctness gain from few-shot examples "
                         "(highest delta first):\n\n")
            benefit_df = delta_df.dropna(subset=["correctness_delta"]).sort_values(
                "correctness_delta", ascending=False
            )
            for rank, (_, row) in enumerate(benefit_df.iterrows(), 1):
                direction = "gains" if row["correctness_delta"] > 0.01 else (
                    "loses" if row["correctness_delta"] < -0.01 else "is self-sufficient"
                )
                lines.append(
                    f"{rank}. **{row['vendor']}/{row['model'] or 'default'}** — "
                    f"Δ={row['correctness_delta']:+.1%} ({direction} from examples)\n"
                )
            lines.append("\n")
    else:
        lines.append("## 7. Few-Shot vs Zero-Shot Delta\n\n")
        lines.append(
            "_Delta analysis requires both few-shot and zero-shot results. "
            "Run experiments with `--zero-shot` flag to populate this section._\n\n"
        )

    # ── Section 8: CLEAR Confidence & Reliability ─────────────────────────────
    lines.append("## 8. CLEAR Framework — Confidence & Reliability\n\n")
    lines.append(
        "**Confidence** = mean consistency across runs per case "
        "(1.0 = always the same answer, 0.2 = 5 different answers in 5 runs).\n"
        "**Reliability** = 1 − std_dev(correctness across cases) "
        "(1.0 = perfectly stable, lower = unpredictable).\n"
        "Both derived from existing run data — no re-running required.\n\n"
    )

    if clear_df is not None and not clear_df.empty:
        # Show few-shot rows if available, else all
        display_df = clear_df[clear_df["few_shot"] == True] if (clear_df["few_shot"] == True).any() else clear_df
        lines.append("| Vendor/Model | Confidence | Reliability | Cases |\n")
        lines.append("|-------------|-----------|-------------|-------|\n")
        for _, row in display_df.iterrows():
            conf = f"{row['confidence']:.3f}" if pd.notna(row.get("confidence")) else "N/A"
            rel = f"{row['reliability']:.3f}" if pd.notna(row.get("reliability")) else "N/A"
            lines.append(
                f"| {row['vendor']}/{row['model'] or 'default'} "
                f"| {conf} | {rel} | {int(row['n_cases'])} |\n"
            )
        lines.append("\n")
    else:
        lines.append("_No data available for CLEAR metrics._\n\n")

    return "".join(lines)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Analyze comparative study results")
    parser.add_argument("--results-dir", default="results",
                        help="Directory containing comparative_study_*.json files")
    parser.add_argument("--output", default="results/analysis.md",
                        help="Output Markdown file path (default: results/analysis.md)")
    parser.add_argument("--vendor", default=None,
                        help="Filter to a specific vendor")
    parser.add_argument(
        "--reward-weights", nargs=4, type=float, default=None,
        metavar=("ALPHA", "BETA", "GAMMA", "DELTA"),
        help="Composite reward weights: α·correctness − β·lat − γ·cost − δ·co2 "
             "(default: balanced preset 0.5 0.2 0.15 0.15)",
    )
    parser.add_argument(
        "--reward-preset", default=None,
        choices=list(REWARD_PRESETS.keys()),
        help=f"Named reward weight preset. Options: {', '.join(REWARD_PRESETS)}. "
             "Overridden by --reward-weights if both supplied.",
    )
    args = parser.parse_args()

    # Resolve weights: explicit > preset > default balanced
    if args.reward_weights is not None:
        weights = tuple(args.reward_weights)
    elif args.reward_preset is not None:
        weights = REWARD_PRESETS[args.reward_preset]
        print(f"Using preset '{args.reward_preset}': alpha={weights[0]} beta={weights[1]} "
              f"gamma={weights[2]} delta={weights[3]}")
    else:
        weights = REWARD_PRESETS["balanced"]

    results_dir = os.path.join(os.path.dirname(__file__), args.results_dir)
    output_path = os.path.join(os.path.dirname(__file__), args.output)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    print(f"Loading results from {results_dir} ...")
    df = load_all_results(results_dir, vendor_filter=args.vendor)

    if df.empty:
        print("No data found. Check --results-dir.")
        return

    cases = load_cases(results_dir, vendor_filter=args.vendor)
    print(f"Loaded {len(df)} result rows, {len(cases)} case-level records.\n")

    few_shot_counts = df["few_shot"].value_counts().to_dict() if "few_shot" in df.columns else {}
    if few_shot_counts:
        fs_n = few_shot_counts.get(True, 0)
        zs_n = few_shot_counts.get(False, 0)
        print(f"  Few-shot rows: {fs_n}  |  Zero-shot rows: {zs_n}\n")

    # Aggregate to one row per (vendor, model, few_shot) at temperature=0.0
    df0 = df[df["temperature"] == 0.0].copy()
    if df0.empty:
        df0 = df.copy()

    group_cols = ["vendor", "model", "few_shot"] if "few_shot" in df0.columns else ["vendor", "model"]

    df_model = (
        df0.groupby(group_cols)
        .agg(
            avg_correctness=("avg_correctness", "mean"),
            avg_decision_match_rate=("avg_decision_match_rate", "mean"),
            avg_agent_latency_ms=("avg_agent_latency_ms", "mean"),
            avg_det_latency_ms=("avg_det_latency_ms", "mean"),
            avg_tokens_per_call=("avg_tokens_per_call", "mean"),
            avg_emissions_per_call_kg_co2=("avg_emissions_per_call_kg_co2", "mean"),
            avg_cost_per_call_usd=("avg_cost_per_call_usd", "mean"),
        )
        .reset_index()
    )

    # For the primary ranking, use few-shot if available, else all
    if "few_shot" in df_model.columns and (df_model["few_shot"] == True).any():
        df_model_primary = df_model[df_model["few_shot"] == True]
    else:
        df_model_primary = df_model

    ranked = compute_composite_scores(df_model_primary, weights)

    # ── CLEAR metrics ──────────────────────────────────────────────────────────
    clear_df = compute_clear_metrics(cases)

    # ── Save analysis.md ──────────────────────────────────────────────────────
    report = build_report(df, df_model, ranked, cases, weights, args.vendor, clear_df=clear_df)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"Analysis report saved to {output_path}")

    # ── Save analysis_summary.csv ──────────────────────────────────────────────
    csv_path = os.path.join(os.path.dirname(output_path), "analysis_summary.csv")
    summary_cols = [
        "vendor", "model", "few_shot", "avg_correctness", "avg_decision_match_rate",
        "avg_agent_latency_ms", "avg_tokens_per_call",
        "avg_emissions_per_call_kg_co2", "avg_cost_per_call_usd", "composite_score",
    ]
    available = [c for c in summary_cols if c in ranked.columns]
    ranked_csv = ranked[available].copy()

    # Merge CLEAR metrics into summary CSV
    if not clear_df.empty:
        clear_cols = ["vendor", "model", "few_shot", "confidence", "reliability"]
        clear_merge = clear_df[clear_cols].copy()
        ranked_csv = ranked_csv.merge(clear_merge, on=["vendor", "model", "few_shot"], how="left")

    ranked_csv.to_csv(csv_path, index=False)
    print(f"Summary CSV saved to     {csv_path}")

    # ── Console preview ───────────────────────────────────────────────────────
    print("\n=== Top Models by Composite Score (Few-Shot) ===")
    for rank, (_, row) in enumerate(ranked.iterrows(), 1):
        cost_str = f"${row['avg_cost_per_call_usd']:.6f}" if pd.notna(row.get("avg_cost_per_call_usd")) else "N/A"
        print(f"  {rank}. {row['vendor']}/{row['model'] or 'default':<35} "
              f"correctness={row['avg_correctness']:.1%}  "
              f"latency={row['avg_agent_latency_ms']:,.0f}ms  "
              f"cost={cost_str}  "
              f"score={row['composite_score']:.3f}")


if __name__ == "__main__":
    main()

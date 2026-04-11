"""
Generate comparison charts from comparative study result JSONs.

Charts produced (saved as PNG):
  1. correctness_by_model.png              — Grouped bar: avg correctness per model per skill
  2. latency_comparison.png               — Bar (log scale): agent vs deterministic latency
  3. temperature_sweep.png                — Line: correctness vs temperature (sweep runs only)
  4. pareto_correctness_co2.png           — Scatter: correctness vs CO2/call (Pareto front highlighted)
  5. correctness_heatmap.png              — Heatmap: skill × model correctness matrix
  6. fewshot_vs_zeroshot_correctness.png  — Grouped bar: few-shot vs zero-shot correctness per model
  7. fewshot_delta_ranking.png            — Horizontal bar: model gain from few-shot examples
  8. reward_sensitivity_fewshot.png       — Slope/bump chart: reward ranking shift across presets

Usage:
    python visualize_results.py
    python visualize_results.py --results-dir results/ --output-dir charts/ --vendor nvidia
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")  # headless rendering
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
import seaborn as sns

sys.path.insert(0, os.path.dirname(__file__))


# ── Data loading ──────────────────────────────────────────────────────────────

def load_all_results(results_dir: str, vendor_filter: str | None = None) -> pd.DataFrame:
    """
    Load and flatten all result JSONs into per-(skill, vendor, model, temperature, few_shot) records.

    Returns a DataFrame with columns:
        skill, vendor, model, display_name, temperature, few_shot, avg_correctness,
        avg_decision_match_rate, avg_agent_latency_ms, avg_det_latency_ms,
        avg_tokens_per_call, avg_emissions_per_call_kg_co2, avg_cost_per_call_usd,
        timestamp, filename
    """
    pattern = os.path.join(results_dir, "comparative_study_*.json")
    files = sorted(glob.glob(pattern))
    files = [f for f in files if not f.endswith("_enriched.json")]

    rows = []
    seen: dict[tuple, str] = {}  # (vendor, model, temp, skill, few_shot) → timestamp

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
            # Keep latest timestamp for duplicates
            if key in seen and seen[key] >= file_ts:
                continue
            seen[key] = file_ts

            row = {
                "skill": skill,
                "vendor": vendor,
                "model": model or "",
                "display_name": make_display_name(vendor, model),
                "temperature": temp,
                "few_shot": few_shot,
                "avg_correctness": summary.get("avg_correctness", 0.0),
                "avg_decision_match_rate": summary.get("avg_decision_match_rate", 0.0),
                "avg_agent_latency_ms": summary.get("avg_agent_latency_ms", 0.0),
                "avg_det_latency_ms": summary.get("avg_det_latency_ms", 0.0),
                "avg_tokens_per_call": summary.get("avg_tokens_per_call", 0.0),
                "avg_emissions_per_call_kg_co2": summary.get("avg_emissions_per_call_kg_co2", 0.0),
                "avg_cost_per_call_usd": summary.get("avg_cost_per_call_usd"),
                "timestamp": file_ts,
                "filename": os.path.basename(filepath),
            }
            rows.append(row)

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    # Remove duplicate keys by keeping latest
    df = df.sort_values("timestamp").drop_duplicates(
        subset=["vendor", "model", "temperature", "skill", "few_shot"], keep="last"
    )
    return df.reset_index(drop=True)


def make_display_name(vendor: str, model: str | None) -> str:
    """Create a short, readable label for a vendor+model combo."""
    vendor_lower = (vendor or "").lower()
    model_str = (model or "").lower()

    if vendor_lower == "ollama":
        return "Ollama (local)"
    if vendor_lower == "gemini":
        if "flash" in model_str:
            return "Gemini Flash"
        if "pro" in model_str:
            return "Gemini Pro"
        return "Gemini"
    if vendor_lower == "claude":
        if "sonnet" in model_str:
            return "Claude Sonnet"
        if "haiku" in model_str:
            return "Claude Haiku"
        if "opus" in model_str:
            return "Claude Opus"
        return "Claude"
    if vendor_lower in ("zen",):
        if "sonnet" in model_str:
            return "Claude Sonnet"
        if "haiku" in model_str:
            return "Claude Haiku"
        if "gpt-5-nano" in model_str:
            return "Zen/GPT-5-Nano"
        if "opus" in model_str:
            return "Claude Opus"
        if "gpt" in model_str:
            return f"GPT ({model_str[:12]})"
        # Generic zen model
        return model_str[:20] if model_str else "Zen"
    if vendor_lower == "nvidia":
        if "gemma-2-27b" in model_str or "gemma-2" in model_str:
            return "NVIDIA/Gemma-27B"
        if "mistral-small" in model_str:
            return "NVIDIA/Mistral-Small"
        if "devstral" in model_str:
            return "NVIDIA/Devstral"
        if "qwen3-235b" in model_str or "qwen3" in model_str:
            return "NVIDIA/Qwen3-235B"
        if "nemotron" in model_str:
            return "NVIDIA/Nemotron-49B"
        if "kimi" in model_str:
            return "NVIDIA/Kimi"
        if "deepseek" in model_str:
            return "NVIDIA/DeepSeek-V3.2"
        if "gpt-oss" in model_str:
            return "NVIDIA/GPT-OSS-120B"
        return f"NVIDIA/{model or 'default'}"
    return f"{vendor}/{model or 'default'}"


# ── Chart helpers ─────────────────────────────────────────────────────────────

SKILL_LABELS = {
    "deployment_planning": "Deployment\nPlanning",
    "failure_analysis": "Failure\nAnalysis",
    "rollback_decision": "Rollback\nDecision",
}

PALETTE = sns.color_palette("tab10")
FS_COLOR = "#4C72B0"   # blue — few-shot
ZS_COLOR = "#DD8452"   # orange — zero-shot


def _ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def _normalize_series(s: pd.Series) -> pd.Series:
    mn, mx = s.min(), s.max()
    if mx == mn:
        return pd.Series([0.5] * len(s), index=s.index)
    return (s - mn) / (mx - mn)


def _compute_reward(df_model: pd.DataFrame, weights: tuple) -> pd.DataFrame:
    """Compute composite scores for a model-level DataFrame."""
    alpha, beta, gamma, delta = weights
    df = df_model.copy()
    df["lat_ratio"] = df["avg_agent_latency_ms"] / df["avg_det_latency_ms"].clip(lower=0.001)
    if df["avg_cost_per_call_usd"].isna().all():
        df["avg_cost_per_call_usd"] = 0.0
    else:
        df["avg_cost_per_call_usd"] = df["avg_cost_per_call_usd"].fillna(
            df["avg_cost_per_call_usd"].mean()
        )
    df["correctness_norm"] = _normalize_series(df["avg_correctness"])
    df["lat_ratio_norm"] = _normalize_series(df["lat_ratio"])
    df["cost_norm"] = _normalize_series(df["avg_cost_per_call_usd"])
    df["co2_norm"] = _normalize_series(df["avg_emissions_per_call_kg_co2"])
    df["composite_score"] = (
        alpha * df["correctness_norm"]
        - beta * df["lat_ratio_norm"]
        - gamma * df["cost_norm"]
        - delta * df["co2_norm"]
    )
    return df.sort_values("composite_score", ascending=False).reset_index(drop=True)


REWARD_PRESETS: dict[str, tuple] = {
    "accuracy": (0.70, 0.10, 0.10, 0.10),
    "speed":    (0.30, 0.50, 0.10, 0.10),
    "cost":     (0.30, 0.10, 0.50, 0.10),
    "green":    (0.30, 0.10, 0.10, 0.50),
    "balanced": (0.50, 0.20, 0.15, 0.15),
}


# ── Chart 1: Correctness by model (grouped bar) ───────────────────────────────

def plot_correctness_bars(df: pd.DataFrame, output_dir: str):
    """Grouped bar chart: avg correctness per display_name per skill (few-shot baseline)."""
    # Use only temperature=0.0, few-shot runs for baseline comparison
    df0 = df[(df["temperature"] == 0.0) & (df["few_shot"] == True)].copy()
    if df0.empty:
        df0 = df[df["temperature"] == 0.0].copy()
    if df0.empty:
        df0 = df.copy()

    skills = sorted(df0["skill"].unique())
    models = sorted(df0["display_name"].unique())
    n_skills = len(skills)
    n_models = len(models)

    if n_models == 0:
        return

    x = np.arange(n_skills)
    width = 0.8 / max(n_models, 1)

    fig, ax = plt.subplots(figsize=(max(10, n_models * 2), 6))
    for i, model in enumerate(models):
        vals = []
        for skill in skills:
            row = df0[(df0["display_name"] == model) & (df0["skill"] == skill)]
            vals.append(float(row["avg_correctness"].values[0]) if len(row) > 0 else 0.0)
        offset = (i - n_models / 2 + 0.5) * width
        bars = ax.bar(x + offset, vals, width * 0.9, label=model, color=PALETTE[i % len(PALETTE)])
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.01,
                    f"{v:.0%}", ha="center", va="bottom", fontsize=7)

    ax.set_xlabel("Skill")
    ax.set_ylabel("Avg Correctness")
    ax.set_title("Correctness by Model and Skill (temperature=0.0, few-shot)")
    ax.set_xticks(x)
    ax.set_xticklabels([SKILL_LABELS.get(s, s) for s in skills])
    ax.set_ylim(0, 1.15)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f"{y:.0%}"))
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    out = os.path.join(output_dir, "correctness_by_model.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Chart 2: Latency comparison (log-scale bar) ───────────────────────────────

def plot_latency_comparison(df: pd.DataFrame, output_dir: str):
    """Horizontal bar chart (log scale) comparing agent vs deterministic latency."""
    df0 = df[(df["temperature"] == 0.0) & (df["few_shot"] == True)].copy()
    if df0.empty:
        df0 = df[df["temperature"] == 0.0].copy()
    if df0.empty:
        df0 = df.copy()

    # Average across skills per model
    grouped = (
        df0.groupby("display_name")[["avg_agent_latency_ms", "avg_det_latency_ms"]]
        .mean()
        .sort_values("avg_agent_latency_ms", ascending=True)
    )

    if grouped.empty:
        return

    models = grouped.index.tolist()
    agent_lats = grouped["avg_agent_latency_ms"].tolist()
    det_lat = grouped["avg_det_latency_ms"].mean()  # essentially constant

    fig, ax = plt.subplots(figsize=(10, max(4, len(models) * 0.6 + 2)))
    y = np.arange(len(models))
    bars = ax.barh(y, agent_lats, color=PALETTE[0], label="Agent (LLM)")
    ax.axvline(x=det_lat if det_lat > 0 else 0.1, color="red", linestyle="--",
               linewidth=1.5, label=f"Deterministic (~{det_lat:.3f} ms)")

    for bar, v in zip(bars, agent_lats):
        ax.text(v * 1.05, bar.get_y() + bar.get_height() / 2,
                f"{v:,.0f} ms", va="center", fontsize=8)

    ax.set_xscale("log")
    ax.set_xlabel("Latency (ms) — log scale")
    ax.set_title("Agent vs Deterministic Latency (avg across skills, temp=0.0, few-shot)")
    ax.set_yticks(y)
    ax.set_yticklabels(models)
    ax.legend()
    ax.grid(axis="x", alpha=0.3)

    fig.tight_layout()
    out = os.path.join(output_dir, "latency_comparison.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Chart 3: Temperature sweep (line chart) ───────────────────────────────────

def plot_temperature_sweep(df: pd.DataFrame, output_dir: str):
    """Line chart: correctness vs temperature for models that have sweep data."""
    # Prefer few-shot data for sweep comparison
    df_use = df[df["few_shot"] == True].copy() if "few_shot" in df.columns else df.copy()
    if df_use.empty:
        df_use = df.copy()

    # Only keep models with at least 2 different temperatures
    multi_temp = (
        df_use.groupby("display_name")["temperature"]
        .nunique()
        .loc[lambda s: s >= 2]
        .index.tolist()
    )

    if not multi_temp:
        print("  Skipping temperature_sweep.png (no sweep data found)")
        return

    df_sweep = df_use[df_use["display_name"].isin(multi_temp)].copy()
    skills = sorted(df_sweep["skill"].unique())

    fig, axes = plt.subplots(1, len(skills), figsize=(5 * len(skills), 5), sharey=True)
    if len(skills) == 1:
        axes = [axes]

    for ax, skill in zip(axes, skills):
        df_skill = df_sweep[df_sweep["skill"] == skill]
        for i, model in enumerate(sorted(df_skill["display_name"].unique())):
            df_m = df_skill[df_skill["display_name"] == model].sort_values("temperature")
            ax.plot(df_m["temperature"], df_m["avg_correctness"],
                    marker="o", label=model, color=PALETTE[i % len(PALETTE)])

        ax.set_title(SKILL_LABELS.get(skill, skill))
        ax.set_xlabel("Temperature")
        ax.set_ylim(0, 1.05)
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f"{y:.0%}"))
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7)

    axes[0].set_ylabel("Avg Correctness")
    fig.suptitle("Correctness vs Temperature (per skill, few-shot)", fontsize=13)
    fig.tight_layout()

    out = os.path.join(output_dir, "temperature_sweep.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Chart 4: Pareto — correctness vs CO2 ─────────────────────────────────────

def _pareto_front(points: list[tuple[float, float]]) -> list[int]:
    """Return indices of Pareto-optimal points (max correctness, min CO2)."""
    n = len(points)
    dominated = [False] * n
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            # j dominates i if j is at least as good on both dims and better on one
            if (points[j][0] >= points[i][0] and points[j][1] <= points[i][1] and
                    (points[j][0] > points[i][0] or points[j][1] < points[i][1])):
                dominated[i] = True
                break
    return [i for i in range(n) if not dominated[i]]


def plot_pareto(df: pd.DataFrame, output_dir: str):
    """Scatter plot: correctness vs CO2/call with Pareto front highlighted."""
    df0 = df[(df["temperature"] == 0.0) & (df["few_shot"] == True)].copy()
    if df0.empty:
        df0 = df[df["temperature"] == 0.0].copy()
    if df0.empty:
        df0 = df.copy()

    # Average across skills per model
    grouped = (
        df0.groupby("display_name")[["avg_correctness", "avg_emissions_per_call_kg_co2"]]
        .mean()
        .reset_index()
    )

    if grouped.empty:
        return

    # Convert CO2 to nanograms for readability
    grouped["co2_ng"] = grouped["avg_emissions_per_call_kg_co2"] * 1e9

    points = list(zip(grouped["avg_correctness"], grouped["co2_ng"]))
    pareto_idx = _pareto_front(points)

    fig, ax = plt.subplots(figsize=(9, 6))

    for i, row in grouped.iterrows():
        color = "red" if i in pareto_idx else PALETTE[i % len(PALETTE)]
        marker = "*" if i in pareto_idx else "o"
        size = 180 if i in pareto_idx else 80
        ax.scatter(row["co2_ng"], row["avg_correctness"],
                   color=color, marker=marker, s=size, zorder=3)
        ax.annotate(row["display_name"],
                    (row["co2_ng"], row["avg_correctness"]),
                    textcoords="offset points", xytext=(6, 4), fontsize=7)

    # Draw Pareto front line
    if len(pareto_idx) > 1:
        pareto_pts = sorted(
            [(grouped.iloc[i]["co2_ng"], grouped.iloc[i]["avg_correctness"])
             for i in pareto_idx]
        )
        px, py = zip(*pareto_pts)
        ax.plot(px, py, "r--", linewidth=1.2, alpha=0.6, label="Pareto front")

    ax.set_xlabel("Avg CO2 per call (ng)")
    ax.set_ylabel("Avg Correctness")
    ax.set_title("Correctness vs CO2/Call — Pareto Analysis (temp=0.0, few-shot)")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f"{y:.0%}"))
    ax.grid(alpha=0.3)

    pareto_patch = mpatches.Patch(color="red", label="Pareto-optimal")
    other_patch = mpatches.Patch(color=PALETTE[2], label="Other models")
    ax.legend(handles=[pareto_patch, other_patch])

    fig.tight_layout()
    out = os.path.join(output_dir, "pareto_correctness_co2.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Chart 5: Correctness heatmap ─────────────────────────────────────────────

def plot_heatmap(df: pd.DataFrame, output_dir: str):
    """Heatmap: skill (rows) × display_name (cols), cell = avg correctness."""
    df0 = df[(df["temperature"] == 0.0) & (df["few_shot"] == True)].copy()
    if df0.empty:
        df0 = df[df["temperature"] == 0.0].copy()
    if df0.empty:
        df0 = df.copy()

    pivot = df0.pivot_table(
        index="skill", columns="display_name", values="avg_correctness", aggfunc="mean"
    )

    if pivot.empty:
        return

    # Rename skill rows for readability
    pivot.index = [SKILL_LABELS.get(s, s).replace("\n", " ") for s in pivot.index]

    fig, ax = plt.subplots(figsize=(max(8, len(pivot.columns) * 1.5 + 2), 4))
    sns.heatmap(
        pivot,
        annot=True,
        fmt=".0%",
        cmap="RdYlGn",
        vmin=0,
        vmax=1,
        linewidths=0.5,
        ax=ax,
        cbar_kws={"format": plt.FuncFormatter(lambda y, _: f"{y:.0%}")},
    )
    ax.set_title("Correctness Heatmap: Skill × Model (temperature=0.0, few-shot)")
    ax.set_xlabel("")
    ax.set_ylabel("")
    plt.xticks(rotation=30, ha="right", fontsize=8)

    fig.tight_layout()
    out = os.path.join(output_dir, "correctness_heatmap.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Chart 6: Few-Shot vs Zero-Shot correctness (grouped bar) ─────────────────

def plot_fewshot_vs_zeroshot_correctness(df: pd.DataFrame, output_dir: str):
    """
    Grouped bar chart: one group per model, two bars (blue=few-shot, orange=zero-shot).
    Shows which models need examples to perform well.
    Requires both few_shot=True and few_shot=False data.
    """
    df0 = df[df["temperature"] == 0.0].copy()
    if df0.empty:
        df0 = df.copy()

    has_fs = (df0["few_shot"] == True).any()
    has_zs = (df0["few_shot"] == False).any()

    if not (has_fs and has_zs):
        print("  Skipping fewshot_vs_zeroshot_correctness.png (need both few-shot and zero-shot data)")
        return

    # Average correctness across skills per model per few_shot setting
    grouped = (
        df0.groupby(["display_name", "few_shot"])["avg_correctness"]
        .mean()
        .reset_index()
    )

    # Pivot: rows=model, cols=[True, False]
    pivot = grouped.pivot(index="display_name", columns="few_shot", values="avg_correctness")
    pivot = pivot.sort_values(True, ascending=False)  # sort by few-shot score

    models = pivot.index.tolist()
    n = len(models)
    x = np.arange(n)
    width = 0.35

    fig, ax = plt.subplots(figsize=(max(8, n * 1.4 + 2), 6))

    fs_vals = pivot[True].fillna(0).tolist() if True in pivot.columns else [0] * n
    zs_vals = pivot[False].fillna(0).tolist() if False in pivot.columns else [0] * n

    bars_fs = ax.bar(x - width / 2, fs_vals, width, label="Few-Shot", color=FS_COLOR, alpha=0.9)
    bars_zs = ax.bar(x + width / 2, zs_vals, width, label="Zero-Shot", color=ZS_COLOR, alpha=0.9)

    for bar, v in zip(bars_fs, fs_vals):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.01,
                    f"{v:.0%}", ha="center", va="bottom", fontsize=7, color=FS_COLOR)
    for bar, v in zip(bars_zs, zs_vals):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.01,
                    f"{v:.0%}", ha="center", va="bottom", fontsize=7, color=ZS_COLOR)

    ax.set_xlabel("Model")
    ax.set_ylabel("Avg Correctness (across all skills)")
    ax.set_title("Few-Shot vs Zero-Shot Correctness (temperature=0.0)")
    ax.set_xticks(x)
    ax.set_xticklabels(models, rotation=25, ha="right", fontsize=8)
    ax.set_ylim(0, 1.18)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f"{y:.0%}"))
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    out = os.path.join(output_dir, "fewshot_vs_zeroshot_correctness.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Chart 7: Few-Shot delta ranking (horizontal bar) ─────────────────────────

def plot_fewshot_delta_ranking(df: pd.DataFrame, output_dir: str):
    """
    Horizontal bar chart ranked by delta = few-shot correctness − zero-shot correctness.
    Positive = benefits from examples, near-zero = self-sufficient, negative = hurt by examples.
    """
    df0 = df[df["temperature"] == 0.0].copy()
    if df0.empty:
        df0 = df.copy()

    has_fs = (df0["few_shot"] == True).any()
    has_zs = (df0["few_shot"] == False).any()

    if not (has_fs and has_zs):
        print("  Skipping fewshot_delta_ranking.png (need both few-shot and zero-shot data)")
        return

    grouped = (
        df0.groupby(["display_name", "few_shot"])["avg_correctness"]
        .mean()
        .reset_index()
    )
    pivot = grouped.pivot(index="display_name", columns="few_shot", values="avg_correctness")

    if True not in pivot.columns or False not in pivot.columns:
        print("  Skipping fewshot_delta_ranking.png (missing FS or ZS data in pivot)")
        return

    pivot["delta"] = pivot[True] - pivot[False]
    pivot = pivot.dropna(subset=["delta"]).sort_values("delta", ascending=True)

    if pivot.empty:
        return

    models = pivot.index.tolist()
    deltas = pivot["delta"].tolist()
    colors = [FS_COLOR if d >= 0 else ZS_COLOR for d in deltas]

    fig, ax = plt.subplots(figsize=(9, max(4, len(models) * 0.55 + 2)))
    y = np.arange(len(models))
    bars = ax.barh(y, deltas, color=colors, alpha=0.85)

    for bar, v in zip(bars, deltas):
        xpos = v + 0.003 if v >= 0 else v - 0.003
        ha = "left" if v >= 0 else "right"
        ax.text(xpos, bar.get_y() + bar.get_height() / 2,
                f"{v:+.1%}", va="center", ha=ha, fontsize=8)

    ax.axvline(x=0, color="black", linewidth=0.8, linestyle="-")
    ax.set_xlabel("Correctness Δ (Few-Shot − Zero-Shot)")
    ax.set_title("Few-Shot Benefit per Model\n(positive = benefits from examples, negative = hurt by examples)")
    ax.set_yticks(y)
    ax.set_yticklabels(models, fontsize=8)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:+.0%}"))
    ax.grid(axis="x", alpha=0.3)

    gain_patch = mpatches.Patch(color=FS_COLOR, alpha=0.85, label="Gains from examples")
    loss_patch = mpatches.Patch(color=ZS_COLOR, alpha=0.85, label="Hurt by examples")
    ax.legend(handles=[gain_patch, loss_patch], fontsize=8)

    fig.tight_layout()
    out = os.path.join(output_dir, "fewshot_delta_ranking.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Chart 8: Reward sensitivity — bump/slope chart across presets ─────────────

def plot_reward_sensitivity_fewshot(df: pd.DataFrame, output_dir: str):
    """
    For each of the 5 reward presets, show how model ranking differs between
    few-shot and zero-shot. Uses a slope/bump chart per preset.
    """
    df0 = df[df["temperature"] == 0.0].copy()
    if df0.empty:
        df0 = df.copy()

    has_fs = (df0["few_shot"] == True).any()
    has_zs = (df0["few_shot"] == False).any()

    if not (has_fs and has_zs):
        print("  Skipping reward_sensitivity_fewshot.png (need both few-shot and zero-shot data)")
        return

    def model_level(df_sub: pd.DataFrame) -> pd.DataFrame:
        return (
            df_sub.groupby("display_name")
            .agg(
                avg_correctness=("avg_correctness", "mean"),
                avg_agent_latency_ms=("avg_agent_latency_ms", "mean"),
                avg_det_latency_ms=("avg_det_latency_ms", "mean"),
                avg_cost_per_call_usd=("avg_cost_per_call_usd", "mean"),
                avg_emissions_per_call_kg_co2=("avg_emissions_per_call_kg_co2", "mean"),
            )
            .reset_index()
        )

    df_fs = model_level(df0[df0["few_shot"] == True])
    df_zs = model_level(df0[df0["few_shot"] == False])

    # All models that appear in both sets
    common_models = set(df_fs["display_name"]) & set(df_zs["display_name"])
    if len(common_models) < 2:
        print("  Skipping reward_sensitivity_fewshot.png (fewer than 2 models in common)")
        return

    preset_names = list(REWARD_PRESETS.keys())
    n_presets = len(preset_names)

    # For each preset, compute FS and ZS rankings
    # ranks_fs[preset][model] = rank (1=best)
    ranks_fs: dict[str, dict[str, int]] = {}
    ranks_zs: dict[str, dict[str, int]] = {}

    for preset, w in REWARD_PRESETS.items():
        fs_scored = _compute_reward(df_fs, w)
        zs_scored = _compute_reward(df_zs, w)
        ranks_fs[preset] = {row["display_name"]: rank + 1
                             for rank, row in fs_scored.reset_index().iterrows()}
        ranks_zs[preset] = {row["display_name"]: rank + 1
                             for rank, row in zs_scored.reset_index().iterrows()}

    # Build subplot: 1 row × n_presets columns, each a slope chart (FS rank vs ZS rank)
    fig, axes = plt.subplots(1, n_presets, figsize=(4 * n_presets, 6), sharey=False)
    if n_presets == 1:
        axes = [axes]

    # Color map for models
    all_models = sorted(common_models)
    model_colors = {m: PALETTE[i % len(PALETTE)] for i, m in enumerate(all_models)}

    max_rank = max(len(df_fs), len(df_zs))

    for ax, preset in zip(axes, preset_names):
        fs_r = ranks_fs[preset]
        zs_r = ranks_zs[preset]

        for model in all_models:
            if model not in fs_r or model not in zs_r:
                continue
            r_fs = fs_r[model]
            r_zs = zs_r[model]
            color = model_colors[model]

            # FS on left (x=0), ZS on right (x=1)
            ax.plot([0, 1], [r_fs, r_zs], color=color, linewidth=1.5, marker="o",
                    markersize=5, alpha=0.85)

            # Label at left (FS) and right (ZS) ends
            ax.text(-0.08, r_fs, f"#{r_fs}", ha="right", va="center",
                    fontsize=6.5, color=color)
            short_name = model.split("/")[-1][:12]
            ax.text(1.08, r_zs, short_name, ha="left", va="center",
                    fontsize=6, color=color)

        ax.set_xlim(-0.5, 1.8)
        ax.set_ylim(max_rank + 0.5, 0.5)  # rank 1 at top
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["Few-Shot", "Zero-Shot"], fontsize=8)
        ax.set_title(preset.capitalize(), fontsize=9, fontweight="bold")
        ax.yaxis.set_visible(False)
        ax.spines["left"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["top"].set_visible(False)

    fig.suptitle("Reward Ranking Shift: Few-Shot vs Zero-Shot (across presets)\n"
                 "Lines slope right → left means rank improved in zero-shot", fontsize=10)
    fig.tight_layout()
    out = os.path.join(output_dir, "reward_sensitivity_fewshot.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Chart 9: Reward Sensitivity Radar (Spider) ───────────────────────────────

def plot_reward_sensitivity_radar(df: pd.DataFrame, output_dir: str):
    """
    Spider / radar chart: composite score per model across 5 reward presets.

    Each spoke = one preset; each polygon = one model.
    """
    df_fs = df[df["few_shot"] == True].copy()
    if df_fs.empty:
        df_fs = df.copy()

    # Aggregate per model across all skills (avg)
    agg = (
        df_fs.groupby("display_name")
        .agg(
            avg_correctness=("avg_correctness", "mean"),
            avg_agent_latency_ms=("avg_agent_latency_ms", "mean"),
            avg_det_latency_ms=("avg_det_latency_ms", "mean"),
            avg_cost_per_call_usd=("avg_cost_per_call_usd", "mean"),
            avg_emissions_per_call_kg_co2=("avg_emissions_per_call_kg_co2", "mean"),
        )
        .reset_index()
    )

    if agg.empty or len(agg) < 2:
        print("  Skipping radar chart: need at least 2 models")
        return

    agg["lat_ratio"] = agg["avg_agent_latency_ms"] / agg["avg_det_latency_ms"].clip(lower=0.001)
    agg["avg_cost_per_call_usd"] = agg["avg_cost_per_call_usd"].fillna(0.0)

    correctness_n = _normalize_series(agg["avg_correctness"])
    lat_ratio_n   = _normalize_series(agg["lat_ratio"])
    cost_n        = _normalize_series(agg["avg_cost_per_call_usd"])
    co2_n         = _normalize_series(agg["avg_emissions_per_call_kg_co2"])

    preset_names = list(REWARD_PRESETS.keys())
    n_presets = len(preset_names)
    angles = np.linspace(0, 2 * np.pi, n_presets, endpoint=False).tolist()
    angles += angles[:1]  # close the polygon

    fig, ax = plt.subplots(figsize=(7, 7), subplot_kw={"polar": True})
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#1e293b")

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(preset_names, fontsize=11, color="#94a3b8")
    ax.set_ylim(0, 1)
    ax.set_yticks([0.25, 0.50, 0.75, 1.0])
    ax.set_yticklabels(["0.25", "0.50", "0.75", "1.0"], fontsize=7, color="#64748b")
    ax.yaxis.set_tick_params(labelcolor="#64748b")
    ax.grid(color="#334155", linewidth=0.8)
    ax.spines["polar"].set_color("#334155")

    colors = PALETTE

    for i, row in agg.iterrows():
        scores = []
        for preset, (alpha, beta, gamma, delta) in REWARD_PRESETS.items():
            raw = (
                alpha * correctness_n.iloc[i]
                - beta  * lat_ratio_n.iloc[i]
                - gamma * cost_n.iloc[i]
                - delta * co2_n.iloc[i]
            )
            scores.append(max(0.0, min(1.0, (raw + 1) / 2)))
        scores += scores[:1]  # close polygon

        color = colors[i % len(colors)]
        ax.plot(angles, scores, color=color, linewidth=2, linestyle="solid")
        ax.fill(angles, scores, color=color, alpha=0.12)
        # Label at peak
        peak_idx = scores.index(max(scores[:-1]))
        ax.annotate(
            row["display_name"].split("/")[-1][:14],
            xy=(angles[peak_idx], scores[peak_idx]),
            fontsize=7, color=color,
            ha="center", va="bottom",
        )

    # Legend
    handles = [
        mpatches.Patch(color=colors[i % len(colors)], label=row["display_name"].split("/")[-1][:18])
        for i, row in agg.iterrows()
    ]
    ax.legend(
        handles=handles, loc="upper right",
        bbox_to_anchor=(1.35, 1.15),
        fontsize=8, framealpha=0.3,
        labelcolor="#cbd5e1",
        facecolor="#1e293b", edgecolor="#334155",
    )

    ax.set_title(
        "Reward Sensitivity — Spider Chart\nComposite score per model across reward presets",
        fontsize=11, color="#e2e8f0", pad=18,
    )

    fig.tight_layout()
    out = os.path.join(output_dir, "reward_sensitivity_radar.png")
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"  Saved: {out}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Generate comparison charts from result JSONs")
    parser.add_argument("--results-dir", default="results",
                        help="Directory containing comparative_study_*.json files")
    parser.add_argument("--output-dir", default="charts",
                        help="Output directory for PNG files")
    parser.add_argument("--vendor", default=None,
                        help="Filter to a specific vendor (e.g. nvidia, claude)")
    parser.add_argument("--radar-only", action="store_true",
                        help="Generate only the reward sensitivity radar (spider) chart")
    args = parser.parse_args()

    results_dir = os.path.join(os.path.dirname(__file__), args.results_dir)
    output_dir = os.path.join(os.path.dirname(__file__), args.output_dir)
    _ensure_dir(output_dir)

    print(f"Loading results from {results_dir} ...")
    df = load_all_results(results_dir, vendor_filter=args.vendor)

    if df.empty:
        print("No data found. Run some experiments first, or check --results-dir.")
        return

    fs_count = (df["few_shot"] == True).sum() if "few_shot" in df.columns else 0
    zs_count = (df["few_shot"] == False).sum() if "few_shot" in df.columns else 0
    print(f"Loaded {len(df)} result rows ({df['display_name'].nunique()} unique models) "
          f"[FS={fs_count}, ZS={zs_count}]\n")
    print("Generating charts:")

    if args.radar_only:
        plot_reward_sensitivity_radar(df, output_dir)
        print(f"\nRadar chart saved to {output_dir}/")
        return

    plot_correctness_bars(df, output_dir)
    plot_latency_comparison(df, output_dir)
    plot_temperature_sweep(df, output_dir)
    plot_pareto(df, output_dir)
    plot_heatmap(df, output_dir)
    plot_fewshot_vs_zeroshot_correctness(df, output_dir)
    plot_fewshot_delta_ranking(df, output_dir)
    plot_reward_sensitivity_fewshot(df, output_dir)
    plot_reward_sensitivity_radar(df, output_dir)

    print(f"\nAll charts saved to {output_dir}/")


if __name__ == "__main__":
    main()

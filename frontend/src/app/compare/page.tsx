"use client";

import useSWR from "swr";
import { fetchResults, fetchResult, ResultFileMeta } from "@/lib/api";
import { useState } from "react";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  ScatterChart, Scatter, CartesianGrid, Legend,
  RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
} from "recharts";

function MetricCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="card text-center">
      <div className="label">{label}</div>
      <div className="text-2xl font-bold text-white mt-1">{value}</div>
      {sub && <div className="text-xs text-slate-500 mt-0.5">{sub}</div>}
    </div>
  );
}

const RADAR_COLORS = ["#3b82f6", "#f59e0b", "#10b981", "#8b5cf6", "#ef4444", "#06b6d4", "#f97316"];

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function fetchRewardSensitivity() {
  const res = await fetch(`${API_BASE}/reward-sensitivity`);
  if (!res.ok) throw new Error("Failed to fetch reward sensitivity");
  return res.json() as Promise<{
    presets: string[];
    models: { model: string; label: string; scores: Record<string, number> }[];
  }>;
}

export default function ComparePage() {
  const { data: resultFiles } = useSWR("results", () => fetchResults());
  const [selectedId, setSelectedId] = useState<string>("");
  const { data: rewardData } = useSWR("reward-sensitivity", fetchRewardSensitivity);
  const { data: detail } = useSWR(selectedId ? `result:${selectedId}` : null, () => fetchResult(selectedId));

  // Build chart data from selected result
  const skills: { skill: string; correctness: number; latency: number; tokens: number; reflect: boolean }[] = [];
  if (detail?.results) {
    for (const r of detail.results) {
      skills.push({
        skill: r.skill.replace(/_/g, " "),
        correctness: Math.round((r.summary?.avg_correctness ?? 0) * 100),
        latency: r.summary?.avg_agent_latency_ms ?? 0,
        tokens: r.summary?.avg_tokens_per_call ?? 0,
        reflect: r.reflect ?? false,
      });
    }
  }

  const meta = detail?.metadata;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-white">Model Comparison</h1>
        <p className="text-slate-400 text-sm mt-1">Select an experiment result to explore per-skill metrics.</p>
      </div>

      {/* Result picker */}
      <div className="card">
        <div className="label">Experiment Result</div>
        <select
          className="select-input"
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
        >
          <option value="">— select a result —</option>
          {(resultFiles ?? []).map((f: ResultFileMeta) => (
            <option key={f.id} value={f.id}>
              {f.timestamp} · {f.vendor} · {f.model ?? "default"} · {f.skills.join(", ")}
              {f.reflect ? " [reflect]" : ""}
            </option>
          ))}
        </select>
      </div>

      {meta && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <MetricCard label="Vendor" value={meta.vendor} />
          <MetricCard label="Model" value={meta.model ?? "default"} />
          <MetricCard label="Few-shot" value={meta.few_shot ? "Yes" : "No"} />
          <MetricCard label="Reflection" value={meta.reflect ? "On" : "Off"} />
        </div>
      )}

      {skills.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Correctness bar chart */}
          <div className="card">
            <div className="label">Correctness % by Skill</div>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={skills} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <XAxis dataKey="skill" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 11 }} unit="%" />
                <Tooltip
                  contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8 }}
                  formatter={(v: number) => [`${v}%`, "Correctness"]}
                />
                <Bar dataKey="correctness" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Latency bar chart */}
          <div className="card">
            <div className="label">Avg Latency (ms) by Skill</div>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={skills} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <XAxis dataKey="skill" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} unit="ms" />
                <Tooltip
                  contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8 }}
                  formatter={(v: number) => [`${v.toFixed(0)} ms`, "Latency"]}
                />
                <Bar dataKey="latency" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Tokens bar chart */}
          <div className="card">
            <div className="label">Avg Tokens/Call by Skill</div>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={skills} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <XAxis dataKey="skill" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8 }}
                  formatter={(v: number) => [`${v.toFixed(0)}`, "Tokens"]}
                />
                <Bar dataKey="tokens" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Scatter: correctness vs latency (Pareto) */}
          <div className="card">
            <div className="label">Pareto: Correctness vs Latency</div>
            <ResponsiveContainer width="100%" height={240}>
              <ScatterChart margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#334155" strokeDasharray="3 3" />
                <XAxis dataKey="latency" name="Latency (ms)" unit="ms" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis dataKey="correctness" name="Correctness" unit="%" domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8 }}
                  formatter={(v: number, name: string) => [name === "Latency (ms)" ? `${v} ms` : `${v}%`, name]}
                />
                <Scatter data={skills} fill="#f59e0b" />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Reward Sensitivity Spider Chart — cross-model, always visible */}
      {rewardData && rewardData.models.length > 0 && (() => {
        const radarData = rewardData.presets.map((preset) => ({
          preset,
          ...Object.fromEntries(rewardData.models.map((m) => [m.label, m.scores[preset]])),
        }));
        return (
          <div className="card">
            <div className="label">Reward Sensitivity — Spider Chart</div>
            <p className="text-xs text-slate-500 mb-3">
              Composite score per model across 5 reward presets (0 = worst, 1 = best).
            </p>
            <ResponsiveContainer width="100%" height={340}>
              <RadarChart data={radarData} outerRadius={120} margin={{ top: 10, right: 30, left: 30, bottom: 10 }}>
                <PolarGrid stroke="#334155" />
                <PolarAngleAxis dataKey="preset" tick={{ fill: "#94a3b8", fontSize: 12 }} />
                <PolarRadiusAxis angle={90} domain={[0, 1]} tick={{ fill: "#64748b", fontSize: 10 }} tickCount={4} />
                {rewardData.models.map((m, i) => (
                  <Radar
                    key={m.model}
                    name={m.label}
                    dataKey={m.label}
                    stroke={RADAR_COLORS[i % RADAR_COLORS.length]}
                    fill={RADAR_COLORS[i % RADAR_COLORS.length]}
                    fillOpacity={0.12}
                    strokeWidth={2}
                  />
                ))}
                <Legend wrapperStyle={{ color: "#94a3b8", fontSize: 12 }} />
                <Tooltip
                  contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8 }}
                  formatter={(v: number, name: string) => [v.toFixed(3), name]}
                />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        );
      })()}

      {!selectedId && (
        <div className="card text-center py-12 text-slate-500">
          Select a result file above to see per-skill charts.
        </div>
      )}
    </div>
  );
}

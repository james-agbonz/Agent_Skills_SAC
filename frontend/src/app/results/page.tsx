"use client";

import useSWR from "swr";
import { useState } from "react";
import { fetchResults, fetchResult, ResultFileMeta } from "@/lib/api";

function downloadCsv(data: unknown[], filename: string) {
  if (!data.length) return;
  const keys = Object.keys(data[0] as object);
  const rows = [keys.join(","), ...data.map((row) =>
    keys.map((k) => JSON.stringify((row as Record<string, unknown>)[k] ?? "")).join(",")
  )];
  const blob = new Blob([rows.join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
}

export default function ResultsPage() {
  const { data: files, isLoading } = useSWR("results-list", () => fetchResults());
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const { data: detail } = useSWR(selectedId ? `result:${selectedId}` : null, () => fetchResult(selectedId!));

  // Build flat case table from detail
  const caseRows: unknown[] = [];
  if (detail?.results) {
    for (const r of detail.results) {
      for (const c of r.cases ?? []) {
        caseRows.push({
          skill: r.skill,
          vendor: r.vendor,
          model: r.model ?? "default",
          temperature: r.temperature,
          few_shot: r.few_shot,
          reflect: r.reflect,
          case_id: c.case_id,
          case_name: c.case_name,
          avg_correctness: c.avg_correctness,
          decision_match_rate: c.decision_match_rate,
          json_parse_rate: c.json_parse_rate,
          consistency: c.consistency,
          avg_latency_ms: c.agent_avg_latency_ms,
          avg_tokens: c.agent_avg_tokens,
          avg_cost_usd: c.avg_cost_per_call_usd,
        });
      }
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-white">Results Explorer</h1>
        <p className="text-slate-400 text-sm mt-1">Browse all past experiment runs. Click a row to drill into per-case detail.</p>
      </div>

      {/* File list */}
      <div className="card overflow-auto">
        {isLoading && <div className="text-slate-400 text-sm">Loading...</div>}
        {!isLoading && !files?.length && (
          <div className="text-slate-500 text-sm py-4 text-center">
            No results yet. Run an experiment from the <a href="/experiments" className="text-blue-400 underline">Experiments</a> page.
          </div>
        )}
        {files?.length ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-slate-400 border-b border-slate-700">
                <th className="pb-2 pr-4">Timestamp</th>
                <th className="pb-2 pr-4">Vendor</th>
                <th className="pb-2 pr-4">Model</th>
                <th className="pb-2 pr-4">Skills</th>
                <th className="pb-2 pr-4">Few-shot</th>
                <th className="pb-2 pr-4">Reflect</th>
                <th className="pb-2 pr-4">Size</th>
              </tr>
            </thead>
            <tbody>
              {(files as ResultFileMeta[]).map((f) => (
                <tr
                  key={f.id}
                  onClick={() => setSelectedId(selectedId === f.id ? null : f.id)}
                  className={`cursor-pointer border-b border-slate-800 hover:bg-slate-700/50 transition-colors ${
                    selectedId === f.id ? "bg-slate-700" : ""
                  }`}
                >
                  <td className="py-2 pr-4 text-slate-300">{f.timestamp}</td>
                  <td className="py-2 pr-4 text-white">{f.vendor}</td>
                  <td className="py-2 pr-4 text-slate-300 truncate max-w-48">{f.model ?? "default"}</td>
                  <td className="py-2 pr-4 text-slate-400">{f.skills.join(", ")}</td>
                  <td className="py-2 pr-4">{f.few_shot ? <span className="badge-green">yes</span> : <span className="badge-yellow">no</span>}</td>
                  <td className="py-2 pr-4">{f.reflect ? <span className="badge-blue">on</span> : <span className="text-slate-600">off</span>}</td>
                  <td className="py-2 text-slate-500">{f.size_kb} KB</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </div>

      {/* Per-case detail */}
      {selectedId && detail && (
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <div className="label">Case-level breakdown</div>
            <button
              onClick={() => downloadCsv(caseRows, `cases_${selectedId}.csv`)}
              className="btn-secondary text-xs py-1.5 px-3"
            >
              Export CSV
            </button>
          </div>
          <div className="overflow-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 border-b border-slate-700">
                  <th className="pb-2 pr-3">Skill</th>
                  <th className="pb-2 pr-3">Case</th>
                  <th className="pb-2 pr-3">Correctness</th>
                  <th className="pb-2 pr-3">Decision Match</th>
                  <th className="pb-2 pr-3">Consistency</th>
                  <th className="pb-2 pr-3">Latency (ms)</th>
                  <th className="pb-2 pr-3">Tokens</th>
                  <th className="pb-2">Cost</th>
                </tr>
              </thead>
              <tbody>
                {caseRows.map((row, i) => {
                  const r = row as Record<string, unknown>;
                  return (
                    <tr key={i} className="border-b border-slate-800 hover:bg-slate-700/30">
                      <td className="py-1.5 pr-3 text-slate-400">{String(r.skill).replace(/_/g, " ")}</td>
                      <td className="py-1.5 pr-3 text-slate-300 max-w-48 truncate" title={String(r.case_name)}>{String(r.case_name)}</td>
                      <td className="py-1.5 pr-3">
                        <span className={(r.avg_correctness as number) >= 0.8 ? "text-emerald-400" : (r.avg_correctness as number) >= 0.5 ? "text-yellow-400" : "text-red-400"}>
                          {((r.avg_correctness as number) * 100).toFixed(0)}%
                        </span>
                      </td>
                      <td className="py-1.5 pr-3">
                        {(r.decision_match_rate as number) >= 1.0
                          ? <span className="text-emerald-400">100%</span>
                          : <span className="text-yellow-400">{((r.decision_match_rate as number) * 100).toFixed(0)}%</span>}
                      </td>
                      <td className="py-1.5 pr-3 text-slate-300">{typeof r.consistency === "number" ? r.consistency.toFixed(2) : "–"}</td>
                      <td className="py-1.5 pr-3 text-slate-300">{typeof r.avg_latency_ms === "number" ? r.avg_latency_ms.toFixed(0) : "–"}</td>
                      <td className="py-1.5 pr-3 text-slate-300">{typeof r.avg_tokens === "number" ? Math.round(r.avg_tokens) : "–"}</td>
                      <td className="py-1.5 text-slate-400">
                        {r.avg_cost_usd != null ? `$${(r.avg_cost_usd as number).toFixed(5)}` : "N/A"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

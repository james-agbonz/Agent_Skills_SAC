"use client";

import { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import {
  fetchSkills,
  fetchModels,
  fetchFixtures,
  openRunStream,
  FixtureCase,
  ModelInfo,
  RunResult,
  SkillInfo,
} from "@/lib/api";

const fetcher = (fn: () => Promise<unknown>) => fn();

function Badge({ ok, label }: { ok: boolean | null; label: string }) {
  if (ok === null || ok === undefined)
    return <span className="badge-yellow">&mdash; {label}</span>;
  return ok ? (
    <span className="badge-green">✓ {label}</span>
  ) : (
    <span className="badge-red">✗ {label}</span>
  );
}

export default function LiveRunPage() {
  const { data: skills } = useSWR("skills", () => fetchSkills());
  const { data: models } = useSWR("models", () => fetchModels());

  const [skill, setSkill] = useState("rollback_decision");
  const [caseId, setCaseId] = useState<string>("");
  const [cases, setCases] = useState<FixtureCase[]>([]);
  const [vendor, setVendor] = useState("ollama");
  const [modelId, setModelId] = useState<string>("");
  const [temperature, setTemperature] = useState(0.0);
  const [fewShot, setFewShot] = useState(true);
  const [reflect, setReflect] = useState(false);

  const [streaming, setStreaming] = useState(false);
  const [tokens, setTokens] = useState("");
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const streamBoxRef = useRef<HTMLDivElement>(null);

  // Load cases when skill changes
  useEffect(() => {
    fetchFixtures(skill).then((c) => {
      setCases(c);
      if (c.length > 0) setCaseId(c[0].id);
    });
  }, [skill]);

  // Auto-scroll stream box
  useEffect(() => {
    if (streamBoxRef.current) {
      streamBoxRef.current.scrollTop = streamBoxRef.current.scrollHeight;
    }
  }, [tokens]);

  const vendorModels: ModelInfo[] = (models ?? []).filter((m) => m.vendor === vendor);

  function handleRun() {
    if (!caseId) return;
    if (wsRef.current) wsRef.current.close();

    setStreaming(true);
    setTokens("");
    setResult(null);
    setError(null);

    const req = {
      skill,
      case_id: caseId,
      vendor,
      model: modelId || null,
      temperature,
      few_shot: fewShot,
      reflect,
    };

    const ws = openRunStream(
      req,
      (text) => setTokens((prev) => prev + text),
      (r) => {
        setResult(r);
        setStreaming(false);
      },
      (msg) => {
        setError(msg);
        setStreaming(false);
      },
    );
    wsRef.current = ws;
  }

  const selectedCase = cases.find((c) => c.id === caseId);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-white">Live Decision Viewer</h1>
        <p className="text-slate-400 text-sm mt-1">
          Pick a skill, test case, and model — watch the agent decide in real time.
        </p>
      </div>

      {/* Controls row */}
      <div className="card grid grid-cols-2 md:grid-cols-4 gap-4">
        {/* Skill */}
        <div>
          <div className="label">Skill</div>
          <select className="select-input" value={skill} onChange={(e) => setSkill(e.target.value)}>
            {(skills ?? []).map((s: SkillInfo) => (
              <option key={s.name} value={s.name}>
                {s.name.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </div>

        {/* Case */}
        <div>
          <div className="label">Test Case</div>
          <select className="select-input" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
            {cases.map((c) => (
              <option key={c.id} value={c.id}>
                {c.id}: {c.name}
              </option>
            ))}
          </select>
        </div>

        {/* Vendor */}
        <div>
          <div className="label">Vendor</div>
          <select className="select-input" value={vendor} onChange={(e) => { setVendor(e.target.value); setModelId(""); }}>
            {["ollama", "claude", "nvidia", "gemini", "zen"].map((v) => (
              <option key={v} value={v}>{v}</option>
            ))}
          </select>
        </div>

        {/* Model */}
        <div>
          <div className="label">Model</div>
          <select className="select-input" value={modelId} onChange={(e) => setModelId(e.target.value)}>
            <option value="">vendor default</option>
            {vendorModels.filter((m) => m.model_id).map((m) => (
              <option key={m.model_id!} value={m.model_id!}>{m.label}</option>
            ))}
          </select>
        </div>

        {/* Temperature */}
        <div>
          <div className="label">Temperature: {temperature.toFixed(1)}</div>
          <input
            type="range" min={0} max={1} step={0.1}
            value={temperature}
            onChange={(e) => setTemperature(parseFloat(e.target.value))}
            className="w-full accent-blue-500"
          />
        </div>

        {/* Toggles */}
        <div className="flex flex-col gap-2 justify-end">
          <label className="flex items-center gap-2 cursor-pointer text-sm text-slate-300">
            <input type="checkbox" checked={fewShot} onChange={(e) => setFewShot(e.target.checked)} className="accent-blue-500" />
            Few-shot examples
          </label>
          <label className="flex items-center gap-2 cursor-pointer text-sm text-slate-300">
            <input type="checkbox" checked={reflect} onChange={(e) => setReflect(e.target.checked)} className="accent-purple-500" />
            <span className="text-purple-400">Reflection mode</span>
          </label>
        </div>

        {/* Run button */}
        <div className="md:col-span-2 flex items-end">
          <button
            onClick={handleRun}
            disabled={streaming || !caseId}
            className="btn-primary w-full text-base py-3"
          >
            {streaming ? "⏳ Running..." : "▶ Run Agent"}
          </button>
        </div>
      </div>

      {/* Three-column layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">

        {/* Input Context */}
        <div className="card">
          <div className="label">Input Context</div>
          {selectedCase ? (
            <pre className="text-xs text-slate-300 whitespace-pre-wrap overflow-auto max-h-80">
              {JSON.stringify(selectedCase.input, null, 2)}
            </pre>
          ) : (
            <p className="text-slate-500 text-sm">Select a case above.</p>
          )}
        </div>

        {/* Agent Stream */}
        <div className="card flex flex-col">
          <div className="label">Agent Thinking...</div>
          <div
            ref={streamBoxRef}
            className="flex-1 overflow-auto text-xs text-emerald-300 font-mono bg-slate-900 rounded-lg p-3 min-h-48 max-h-80 whitespace-pre-wrap"
          >
            {tokens || (streaming ? "Waiting for agent..." : <span className="text-slate-600">Output will appear here.</span>)}
          </div>
          {error && (
            <div className="mt-2 text-red-400 text-xs">Error: {error}</div>
          )}
        </div>

        {/* Decision Result */}
        <div className="card">
          <div className="label">Decision Result</div>
          {result ? (
            <div className="space-y-3">
              {/* Primary decision */}
              {result.parsed && (
                <div className="bg-slate-900 rounded-lg p-3">
                  <pre className="text-xs text-blue-300 whitespace-pre-wrap overflow-auto max-h-48">
                    {JSON.stringify(result.parsed, null, 2)}
                  </pre>
                </div>
              )}

              {/* Validation badges */}
              <div className="flex flex-col gap-1.5">
                <Badge ok={result.correctness?.decision_match ?? null} label="Baseline match" />
                {result.prometheus_validation && (
                  <Badge
                    ok={result.prometheus_validation.agreement ?? null}
                    label={`Prometheus: ${result.prometheus_validation.prometheus_decision ?? result.prometheus_validation.prometheus_category ?? "–"}`}
                  />
                )}
                {result.reflection_used && (
                  <Badge ok={result.reflection_changed} label={result.reflection_changed ? "Reflection improved it" : "Reflection confirmed"} />
                )}
              </div>

              {/* Metrics */}
              <div className="grid grid-cols-2 gap-2 text-xs text-slate-400">
                <div>
                  <span className="text-slate-500">Latency</span>
                  <div className="text-white font-medium">{(result.latency_s * 1000).toFixed(0)} ms</div>
                </div>
                <div>
                  <span className="text-slate-500">Tokens</span>
                  <div className="text-white font-medium">{result.total_tokens}</div>
                </div>
                <div>
                  <span className="text-slate-500">Cost</span>
                  <div className="text-white font-medium">
                    {result.cost_usd !== null ? `$${result.cost_usd.toFixed(6)}` : "N/A"}
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Correctness</span>
                  <div className="text-white font-medium">
                    {result.correctness ? `${(result.correctness.overall * 100).toFixed(0)}%` : "–"}
                  </div>
                </div>
              </div>

              {/* Prometheus rules */}
              {result.prometheus_validation?.triggered_rules?.length ? (
                <div>
                  <div className="label">Prometheus Rules Fired</div>
                  <div className="flex flex-wrap gap-1">
                    {result.prometheus_validation.triggered_rules.map((r) => (
                      <span key={r} className="badge-yellow">{r}</span>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          ) : (
            <p className="text-slate-500 text-sm">Run the agent to see its decision here.</p>
          )}
        </div>
      </div>
    </div>
  );
}

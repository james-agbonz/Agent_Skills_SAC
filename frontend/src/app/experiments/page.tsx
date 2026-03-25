"use client";

import { useState, useEffect, useRef } from "react";
import useSWR from "swr";
import { fetchSkills, fetchModels, startExperiment, fetchJobStatus, JobStatus, SkillInfo, ModelInfo } from "@/lib/api";

export default function ExperimentsPage() {
  const { data: skills } = useSWR("skills", () => fetchSkills());
  const { data: models } = useSWR("models", () => fetchModels());

  const [vendor, setVendor] = useState("ollama");
  const [modelId, setModelId] = useState("");
  const [selectedSkills, setSelectedSkills] = useState<string[]>(["rollback_decision", "failure_analysis", "deployment_planning"]);
  const [nRuns, setNRuns] = useState(3);
  const [temperature, setTemperature] = useState(0.0);
  const [fewShot, setFewShot] = useState(true);
  const [reflect, setReflect] = useState(false);

  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const vendorModels: ModelInfo[] = (models ?? []).filter((m: ModelInfo) => m.vendor === vendor);

  // Poll job status
  useEffect(() => {
    if (!jobId) return;
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      const status = await fetchJobStatus(jobId);
      setJob(status);
      if (status.status === "done" || status.status === "error") {
        clearInterval(pollRef.current!);
      }
    }, 1500);
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [jobId]);

  function toggleSkill(s: string) {
    setSelectedSkills((prev) =>
      prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]
    );
  }

  async function handleLaunch() {
    if (selectedSkills.length === 0) return;
    setLaunching(true);
    setError(null);
    setJob(null);
    try {
      const { job_id } = await startExperiment({
        vendor,
        model: modelId || null,
        skills: selectedSkills,
        n_runs: nRuns,
        temperature,
        few_shot: fewShot,
        reflect,
      });
      setJobId(job_id);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLaunching(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-white">Experiment Runner</h1>
        <p className="text-slate-400 text-sm mt-1">
          Configure and launch a full experiment. Results are saved to the <code>results/</code> folder.
        </p>
      </div>

      <div className="card grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Left: config */}
        <div className="space-y-4">
          <div>
            <div className="label">Vendor</div>
            <select className="select-input" value={vendor} onChange={(e) => { setVendor(e.target.value); setModelId(""); }}>
              {["ollama", "claude", "nvidia", "gemini", "zen"].map((v) => (
                <option key={v} value={v}>{v}</option>
              ))}
            </select>
          </div>

          <div>
            <div className="label">Model</div>
            <select className="select-input" value={modelId} onChange={(e) => setModelId(e.target.value)}>
              <option value="">vendor default</option>
              {vendorModels.filter((m) => m.model_id).map((m) => (
                <option key={m.model_id!} value={m.model_id!}>{m.label}</option>
              ))}
            </select>
          </div>

          <div>
            <div className="label">Runs per case: {nRuns}</div>
            <input
              type="range" min={1} max={20} step={1}
              value={nRuns}
              onChange={(e) => setNRuns(parseInt(e.target.value))}
              className="w-full accent-blue-500"
            />
          </div>

          <div>
            <div className="label">Temperature: {temperature.toFixed(1)}</div>
            <input
              type="range" min={0} max={1} step={0.1}
              value={temperature}
              onChange={(e) => setTemperature(parseFloat(e.target.value))}
              className="w-full accent-blue-500"
            />
          </div>

          <div className="flex flex-col gap-2">
            <label className="flex items-center gap-2 cursor-pointer text-sm text-slate-300">
              <input type="checkbox" checked={fewShot} onChange={(e) => setFewShot(e.target.checked)} className="accent-blue-500" />
              Few-shot examples
            </label>
            <label className="flex items-center gap-2 cursor-pointer text-sm text-slate-300">
              <input type="checkbox" checked={reflect} onChange={(e) => setReflect(e.target.checked)} className="accent-purple-500" />
              <span className="text-purple-400">Reflection mode (2× LLM calls per case)</span>
            </label>
          </div>
        </div>

        {/* Right: skills + launch */}
        <div className="space-y-4">
          <div>
            <div className="label">Skills to run</div>
            <div className="space-y-2 mt-1">
              {(skills ?? []).map((s: SkillInfo) => (
                <label key={s.name} className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedSkills.includes(s.name)}
                    onChange={() => toggleSkill(s.name)}
                    className="accent-blue-500"
                  />
                  <span className="text-sm text-slate-200">{s.name.replace(/_/g, " ")}</span>
                  <span className="text-xs text-slate-500">({s.case_count} cases)</span>
                </label>
              ))}
            </div>
          </div>

          <div className="bg-slate-900 rounded-lg p-3 text-xs text-slate-400">
            <div className="font-semibold text-slate-300 mb-1">Estimated calls</div>
            <div>{selectedSkills.reduce((acc, s) => {
              const skill = (skills ?? []).find((sk: SkillInfo) => sk.name === s);
              return acc + (skill?.case_count ?? 0);
            }, 0) * nRuns * (reflect ? 2 : 1)} LLM calls
            {reflect && <span className="text-purple-400 ml-1">(2× for reflection)</span>}
            </div>
          </div>

          <button
            onClick={handleLaunch}
            disabled={launching || selectedSkills.length === 0 || job?.status === "running"}
            className="btn-primary w-full py-3 text-base"
          >
            {launching ? "Launching..." : "▶ Launch Experiment"}
          </button>

          {error && <div className="text-red-400 text-sm">{error}</div>}
        </div>
      </div>

      {/* Job status */}
      {job && (
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <div className="label">Job Status</div>
            <span className={
              job.status === "done" ? "badge-green" :
              job.status === "error" ? "badge-red" :
              "badge-yellow"
            }>
              {job.status}
            </span>
          </div>

          <div className="w-full bg-slate-700 rounded-full h-2">
            <div
              className={`h-2 rounded-full transition-all duration-500 ${
                job.status === "error" ? "bg-red-500" :
                job.status === "done" ? "bg-emerald-500" : "bg-blue-500"
              }`}
              style={{ width: `${job.progress}%` }}
            />
          </div>

          <div className="text-sm text-slate-300">{job.message}</div>
          {job.status === "done" && (
            <div className="text-emerald-400 text-sm">
              Done! Head to the <a href="/results" className="underline">Results page</a> to explore output.
            </div>
          )}
          {job.error && (
            <pre className="text-red-400 text-xs bg-slate-900 p-3 rounded-lg overflow-auto">
              {job.error}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}

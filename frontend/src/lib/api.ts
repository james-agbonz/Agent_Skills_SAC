const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const WS = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000";

export const API_URL = API;
export const WS_URL = WS;

// ── Types ────────────────────────────────────────────────────────────────────

export interface SkillInfo {
  name: string;
  case_count: number;
  key_fields: string[];
  decision_field: string;
}

export interface ModelInfo {
  vendor: string;
  model_id: string | null;
  label: string;
}

export interface FixtureCase {
  id: string;
  name: string;
  input: Record<string, unknown>;
  expected?: Record<string, unknown>;
}

export interface RunResult {
  skill: string;
  vendor: string;
  model: string | null;
  temperature: number;
  few_shot: boolean;
  reflect: boolean;
  case_id: string | null;
  case_name: string | null;
  parsed: Record<string, unknown> | null;
  raw_response: string;
  json_parse_ok: boolean;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  latency_s: number;
  cost_usd: number | null;
  emissions_kg_co2: number | null;
  correctness: {
    overall: number;
    field_scores: Record<string, number>;
    decision_match: boolean;
  } | null;
  prometheus_validation: {
    available: boolean;
    prometheus_decision?: string;
    triggered_rules?: string[];
    agreement?: boolean | null;
    prometheus_category?: string;
  } | null;
  reflection_used: boolean;
  reflection_changed: boolean;
}

export interface ResultFileMeta {
  id: string;
  filename: string;
  size_kb: number;
  vendor: string | null;
  model: string | null;
  timestamp: string | null;
  skills: string[];
  few_shot: boolean;
  reflect: boolean;
}

export interface JobStatus {
  job_id: string;
  status: "pending" | "running" | "done" | "error";
  progress: number;
  message: string;
  result_file: string | null;
  error: string | null;
}

// ── Fetch helpers ─────────────────────────────────────────────────────────────

export async function fetchSkills(): Promise<SkillInfo[]> {
  const r = await fetch(`${API}/skills`);
  return r.json();
}

export async function fetchModels(): Promise<ModelInfo[]> {
  const r = await fetch(`${API}/models`);
  return r.json();
}

export async function fetchFixtures(skill: string): Promise<FixtureCase[]> {
  const r = await fetch(`${API}/fixtures/${skill}`);
  return r.json();
}

export async function fetchResults(): Promise<ResultFileMeta[]> {
  const r = await fetch(`${API}/results`);
  return r.json();
}

export async function fetchResult(id: string) {
  const r = await fetch(`${API}/results/${id}`);
  return r.json();
}

export async function runCase(body: {
  skill: string;
  case_id?: string;
  custom_input?: Record<string, unknown>;
  vendor: string;
  model?: string | null;
  temperature?: number;
  few_shot?: boolean;
  reflect?: boolean;
}): Promise<RunResult> {
  const r = await fetch(`${API}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function startExperiment(body: {
  vendor: string;
  model?: string | null;
  skills?: string[];
  n_runs?: number;
  temperature?: number;
  few_shot?: boolean;
  reflect?: boolean;
}): Promise<{ job_id: string }> {
  const r = await fetch(`${API}/experiment`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function fetchJobStatus(jobId: string): Promise<JobStatus> {
  const r = await fetch(`${API}/experiment/${jobId}`);
  return r.json();
}

// ── WebSocket streaming ───────────────────────────────────────────────────────

export interface WsMessage {
  type: "token" | "result" | "error";
  text?: string;
  data?: RunResult;
  message?: string;
}

export function openRunStream(
  request: Parameters<typeof runCase>[0],
  onToken: (text: string) => void,
  onResult: (result: RunResult) => void,
  onError: (msg: string) => void,
): WebSocket {
  const ws = new WebSocket(`${WS}/ws/run`);
  ws.onopen = () => ws.send(JSON.stringify(request));
  ws.onmessage = (ev) => {
    const msg: WsMessage = JSON.parse(ev.data);
    if (msg.type === "token") onToken(msg.text ?? "");
    else if (msg.type === "result") onResult(msg.data!);
    else if (msg.type === "error") onError(msg.message ?? "Unknown error");
  };
  ws.onerror = () => onError("WebSocket connection error");
  return ws;
}

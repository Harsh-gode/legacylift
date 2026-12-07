export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8100";

export interface RunSummary {
  id: number;
  program: string;
  status: "queued" | "running" | "passed" | "failed" | "error";
  mode: string | null;
  attempts: number | null;
  pass_rate: number | null;
  branch_coverage: number | null;
  cases: number | null;
  readiness: number | null;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  findings: number;
}

export interface ProgramRow {
  name: string;
  loc: number;
  complexity: number;
  risk: "low" | "medium" | "high";
  features: string[];
  latest_run: RunSummary | null;
}

export interface Portfolio {
  programs: number;
  loc: number;
  migrated: number;
  avg_readiness: number | null;
  findings: number;
  runs: number;
  programs_list: ProgramRow[];
}

export interface TimelineStep {
  agent: string;
  status: "ok" | "fail" | "fallback" | "error" | "retry";
  detail: string;
  ms: number;
  at: string;
}

export interface Finding {
  kind: "silent_truncation" | "infinite_loop";
  field: string | null;
  pic: string | null;
  line: number;
  detail: string;
  example_inputs: string[];
}

export interface TestRow {
  idx: number;
  inputs: string[];
  expected: string[];
  actual: string[];
  passed: boolean;
  note: string;
  first_diff: string | null;
}

export interface RunDetail extends Omit<RunSummary, "findings"> {
  timeline: TimelineStep[];
  findings: Finding[];
  artifacts: { rules_md?: string; python?: string; report_md?: string };
  tests: TestRow[];
}

export interface Rule {
  kind: string;
  paragraph: string;
  line: number;
  text: string;
}

export interface Analysis {
  program_id: string;
  loc: number;
  statements: number;
  paragraphs: string[];
  call_graph: Record<string, string[]>;
  inputs: { line: number; field: string; meaning: string; type: string; allowed: string[] }[];
  outputs: { line: number; items: string[] }[];
  complexity: number;
  max_nesting: number;
  features: string[];
  rules: Rule[];
  risk: string;
}

export interface ProgramDetail {
  name: string;
  source: string;
  analysis: Analysis;
  runs: RunSummary[];
}

export interface Health {
  status: string;
  llm: { provider: string; model: string; configured: boolean };
  database: string;
  pgvector: boolean;
  gnucobol: boolean;
  rag: { chunks: number; guide_chunks: number; code_chunks: number; embeddings: string; vector_store: string };
  programs: number;
}

export interface Passage {
  id: string;
  source: "code" | "guide";
  title: string;
  section: string;
  text: string;
  score: number;
}

export async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json() as Promise<T>;
}

export async function postJSON<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = await res.text();
    try {
      detail = JSON.parse(detail).detail ?? detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const pct = (v: number | null | undefined) => (v == null ? "-" : `${Math.round(v * 100)}%`);
export const active = (r: { status: string } | null | undefined) =>
  !!r && (r.status === "running" || r.status === "queued");

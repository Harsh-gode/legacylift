import type { TimelineStep } from "@/lib/api";

const AGENTS = ["analyst", "test_designer", "documenter", "migrator", "verifier", "reviewer"];
const ROLE: Record<string, string> = {
  analyst: "parses COBOL, extracts rules, retrieves guidance (RAG)",
  test_designer: "records legacy behaviour as tests, finds defects",
  documenter: "writes the business-rules document",
  migrator: "writes the Python module",
  verifier: "runs legacy vs modern on every test",
  reviewer: "scores readiness, writes the report",
  supervisor: "routes repairs and fallbacks",
};

/** Agent-by-agent progress of a migration run; agents that haven't run yet show as pending. */
export default function Timeline({ steps, running }: { steps: TimelineStep[]; running: boolean }) {
  const done = new Set(steps.map((s) => s.agent));
  const pending = running ? AGENTS.filter((a) => !done.has(a)) : [];
  return (
    <ul className="timeline">
      {steps.map((s, i) => (
        <li key={i}>
          <span className={`dot s-${s.status}`} />
          <span className="agent">{s.agent.replace("_", " ")}</span>
          <span>{s.detail}</span>
          <span className="faint mono">{s.ms} ms</span>
        </li>
      ))}
      {pending.map((a, i) => (
        <li key={a} className="pending">
          {i === 0 ? <span className="spinner" /> : <span className="dot" style={{ color: "#d1d5db" }} />}
          <span className="agent">{a.replace("_", " ")}</span>
          <span>{ROLE[a]}</span>
          <span />
        </li>
      ))}
    </ul>
  );
}

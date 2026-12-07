"use client";

import { useState } from "react";
import Markdown from "react-markdown";
import { Badge } from "@/components/ui";
import { Passage, postJSON } from "@/lib/api";

const EXAMPLES = [
  "Where is the overdraft fee calculated and what is the formula?",
  "How does the savings program decide the interest rate for senior citizens?",
  "How is the EMI computed?",
  "How should COBOL ROUNDED be translated to Python?",
];

export default function AskPage() {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<{ answer: string; mode: string; sources: Passage[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const ask = async (question: string) => {
    if (question.trim().length < 3) return;
    setQ(question);
    setBusy(true);
    setErr(null);
    try {
      setRes(await postJSON("/ask", { question }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="head">
        <div>
          <h1>Ask the codebase</h1>
          <p className="sub">RAG over every COBOL paragraph and the migration guides. Answers cite the code they come from.</p>
        </div>
      </div>
      <section className="panel" style={{ marginBottom: 14 }}>
        <form onSubmit={(e) => { e.preventDefault(); ask(q); }} style={{ display: "flex", gap: 10 }}>
          <input className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about the legacy programs…"
            style={{ flex: 1, border: "1px solid var(--border)", borderRadius: 8, padding: "9px 12px" }} />
          <button className="btn btn-primary" disabled={busy}>{busy ? "Searching…" : "Ask"}</button>
        </form>
        <div className="chips" style={{ marginTop: 10 }}>
          {EXAMPLES.map((e) => <button key={e} className="chip" style={{ cursor: "pointer" }} onClick={() => ask(e)}>{e}</button>)}
        </div>
      </section>
      {err && <div className="notice">{err}</div>}
      {res && (
        <div className="grid two">
          <section className="panel">
            <h2 className="panel-title">Answer <Badge kind={res.mode === "llm" ? "passed" : "none"}>{res.mode}</Badge></h2>
            <div className="markdown"><Markdown>{res.answer}</Markdown></div>
          </section>
          <section className="panel">
            <h2 className="panel-title">Retrieved passages</h2>
            {res.sources.map((s) => (
              <div key={s.id} className="passage">
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <strong className="mono">{s.id}</strong>
                  <span className="faint">{s.source} · similarity {s.score.toFixed(2)}</span>
                </div>
                <div className="muted">{s.title} - {s.section}</div>
                <pre>{s.text}</pre>
              </div>
            ))}
          </section>
        </div>
      )}
    </>
  );
}

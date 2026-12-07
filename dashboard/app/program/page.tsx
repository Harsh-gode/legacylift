"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Fragment, Suspense, useState } from "react";
import Markdown from "react-markdown";
import CallGraph from "@/components/CallGraph";
import CodeView from "@/components/CodeView";
import Timeline from "@/components/Timeline";
import { Badge, Kpi, Readiness } from "@/components/ui";
import { active, pct, postJSON, ProgramDetail, ProgramRow, RunDetail } from "@/lib/api";
import { usePoll } from "@/lib/usePoll";

type Tab = "overview" | "rules" | "code" | "tests" | "defects" | "try" | "report";

function Workbench() {
  const params = useSearchParams();
  const router = useRouter();
  const { data: list } = usePoll<ProgramRow[]>("/programs", 10000);
  const name = params.get("name") ?? list?.[0]?.name ?? null;
  const [running, setRunning] = useState(false);
  const { data: prog, refresh } = usePoll<ProgramDetail>(name ? `/programs/${name}` : null, running ? 1500 : 8000);
  const latest = prog && prog.name === name ? prog.runs[0] : undefined;
  const isActive = active(latest) || running;
  const { data: run } = usePoll<RunDetail>(latest ? `/runs/${latest.id}` : null, isActive ? 800 : null);
  const [tab, setTab] = useState<Tab>("overview");
  const [hl, setHl] = useState<number | null>(null);
  const [useLlm, setUseLlm] = useState(true);
  if (running && latest && !active(latest) && run && run.id === latest.id && !active(run)) setTimeout(() => setRunning(false), 0);

  const migrate = async () => {
    if (!name) return;
    setRunning(true);
    await postJSON(`/programs/${name}/migrate?use_llm=${useLlm}`);
    refresh();
    setTab("overview");
  };

  if (!name) return <div className="empty">Loading programs…</div>;
  const a = prog?.analysis;
  const r = run && latest && run.id === latest.id ? run : null;

  return (
    <>
      <div className="head">
        <div>
          <h1 style={{ fontFamily: "var(--mono)" }}>{name}</h1>
          <p className="sub">
            {a ? `${a.loc} lines · ${a.paragraphs.length} paragraphs · ${a.rules.length} business rules · complexity ${a.complexity}` : "…"}
          </p>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <select className="btn" value={name} onChange={(e) => router.push(`/program?name=${e.target.value}`)}>
            {list?.map((p) => <option key={p.name}>{p.name}</option>)}
          </select>
          <label className="muted" style={{ fontSize: 13 }}>
            <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} /> use LLM
          </label>
          <button className="btn btn-accent" onClick={migrate} disabled={isActive}>
            {isActive ? "Agents working…" : r ? "Re-run migration" : "Run migration"}
          </button>
        </div>
      </div>

      <div className="tabs">
        {([["overview", "Overview"], ["rules", "Business rules"], ["code", "Legacy vs modern"],
          ["tests", "Equivalence tests", r?.tests.length], ["defects", "Legacy defects", r?.findings.length],
          ["try", "Try it"], ["report", "Report"]] as [Tab, string, number?][]).map(([k, label, n]) => (
          <button key={k} className={`tab ${tab === k ? "on" : ""}`} onClick={() => setTab(k)}>
            {label}{n != null && <span className="count">{n}</span>}
          </button>
        ))}
      </div>

      {tab === "overview" && a && (
        <div className="grid two">
          <div className="grid" style={{ alignContent: "start" }}>
            <div className="grid" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
              <Kpi label="Equivalence" value={r?.cases ? pct(r.pass_rate) : "-"} note={r?.cases ? `${r.cases} tests` : "not run"} />
              <Kpi label="Branch coverage" value={pct(r?.branch_coverage)} note="of legacy branches" />
              <Kpi label="Readiness" value={r?.readiness ?? "-"} note={r?.mode ?? ""} />
              <Kpi label="Risk" value={<Badge kind={a.risk} />} note={`max nesting ${a.max_nesting}`} />
            </div>
            <section className="panel">
              <h2 className="panel-title">Paragraph call graph</h2>
              <CallGraph paragraphs={a.paragraphs} edges={a.call_graph} />
            </section>
            <section className="panel">
              <h2 className="panel-title">Inputs (ACCEPT order)</h2>
              <table>
                <thead><tr><th>#</th><th>Meaning</th><th>Type</th><th>Allowed</th><th className="num">Line</th></tr></thead>
                <tbody>
                  {a.inputs.map((i, k) => (
                    <tr key={k}><td>{k + 1}</td><td className="mono">{i.meaning}</td><td className="muted">{i.type}</td>
                      <td className="mono">{i.allowed.join(", ") || "-"}</td><td className="num mono">{i.line}</td></tr>
                  ))}
                </tbody>
              </table>
              <div className="chips" style={{ marginTop: 12 }}>{a.features.map((f) => <span key={f} className="chip">{f}</span>)}</div>
            </section>
          </div>
          <section className="panel" style={{ alignSelf: "start" }}>
            <h2 className="panel-title">
              Agent timeline {latest && <Badge kind={latest.status} />}
            </h2>
            {r || isActive ? <Timeline steps={r?.timeline ?? []} running={isActive} /> :
              <div className="empty">No migration yet. Press <strong>Run migration</strong> to start the agents.</div>}
            {r && !isActive && r.status === "passed" && (
              <p className="muted" style={{ marginTop: 12 }}>
                Verified: the modern code produced byte-identical output on all {r.cases} tests.
              </p>
            )}
            {r && <div style={{ marginTop: 10 }}><Readiness value={r.readiness} /></div>}
          </section>
        </div>
      )}

      {tab === "rules" && (
        <section className="panel markdown">
          {r?.artifacts.rules_md ? <Markdown>{r.artifacts.rules_md}</Markdown> : <div className="empty">Run a migration to generate the business-rules document.</div>}
        </section>
      )}

      {tab === "code" && prog && <CodeTab source={prog.source} python={r?.artifacts.python} highlight={hl} />}

      {tab === "tests" && (
        <section className="panel">
          {r?.tests.length ? <TestsTable run={r} /> : <div className="empty">No tests yet.</div>}
        </section>
      )}

      {tab === "defects" && (
        <section className="panel">
          <h2 className="panel-title">Latent defects observed in the legacy program</h2>
          <p className="muted" style={{ marginTop: 0 }}>The migration reproduces these exactly (equivalence first); each needs a business decision before it is fixed.</p>
          {r?.findings.length ? r.findings.map((f, i) => (
            <div key={i} className="passage">
              <div style={{ display: "flex", justifyContent: "space-between", gap: 10 }}>
                <strong>{f.kind === "infinite_loop" ? "Infinite loop" : `Silent truncation of ${f.field}`}</strong>
                <button className="btn btn-sm" onClick={() => { setHl(f.line); setTab("code"); }}>Show line {f.line}</button>
              </div>
              <div className="muted">{f.detail}</div>
              <div className="mono faint" style={{ marginTop: 4 }}>example inputs: {JSON.stringify(f.example_inputs)}</div>
            </div>
          )) : <div className="empty">{r ? "None observed." : "Run a migration first."}</div>}
        </section>
      )}

      {tab === "try" && prog && <TryIt name={name} first={r?.tests[0]?.inputs ?? []} />}

      {tab === "report" && (
        <section className="panel markdown">
          {r?.artifacts.report_md ? <Markdown>{r.artifacts.report_md}</Markdown> : <div className="empty">No report yet.</div>}
        </section>
      )}
    </>
  );
}

function CodeTab({ source, python, highlight }: { source: string; python?: string; highlight: number | null }) {
  const [helpers, setHelpers] = useState(false);
  let code = python ?? "";
  let start = 1;
  if (python && !helpers) {
    const lines = python.split("\n");
    const i = lines.findIndex((l) => l.startsWith("# ---- WORKING-STORAGE") || l.startsWith("# ---- migrated business logic"));
    if (i > 0) {
      code = lines.slice(i).join("\n");
      start = i + 1;
    }
  }
  return (
    <div className="grid split">
      <section className="panel">
        <h2 className="panel-title">Legacy COBOL</h2>
        <CodeView code={source} lang="cobol" highlight={highlight} />
      </section>
      <section className="panel">
        <h2 className="panel-title">
          Modern Python
          {python && <label style={{ textTransform: "none", letterSpacing: 0, fontWeight: 500 }}>
            <input type="checkbox" checked={helpers} onChange={(e) => setHelpers(e.target.checked)} /> show COBOL runtime helpers
          </label>}
        </h2>
        {python ? <CodeView code={code} lang="python" startLine={start} /> : <div className="empty">Not migrated yet.</div>}
      </section>
    </div>
  );
}

function TestsTable({ run }: { run: RunDetail }) {
  const [open, setOpen] = useState<number | null>(null);
  const passed = run.tests.filter((t) => t.passed).length;
  return (
    <>
      <h2 className="panel-title">{passed}/{run.tests.length} passed · branch coverage {pct(run.branch_coverage)}</h2>
      <table>
        <thead><tr><th>#</th><th>Why this test</th><th>Inputs</th><th>Legacy output (first line)</th><th>Result</th></tr></thead>
        <tbody>
          {run.tests.map((t) => (
            <Fragment key={t.idx}>
              <tr className="link" onClick={() => setOpen(open === t.idx ? null : t.idx)}>
                <td>{t.idx + 1}</td>
                <td className="muted" style={{ maxWidth: 260 }}>{t.note}</td>
                <td className="mono">{t.inputs.join(" | ")}</td>
                <td className="mono">{t.expected[0] ?? ""}</td>
                <td><Badge kind={t.passed ? "passed" : "failed"}>{t.passed ? "match" : "differs"}</Badge></td>
              </tr>
              {open === t.idx && (
                <tr>
                  <td colSpan={5}>
                    <div className="grid split">
                      <div><div className="faint">COBOL</div><div className="out">{t.expected.join("\n")}</div></div>
                      <div><div className="faint">Python</div><div className="out">{t.actual.join("\n")}</div></div>
                    </div>
                    {t.first_diff && <p className="diff-bad mono">{t.first_diff}</p>}
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </>
  );
}

function TryIt({ name, first }: { name: string; first: string[] }) {
  const [text, setText] = useState<string | null>(null);
  const value = text ?? first.join("\n");
  const [res, setRes] = useState<{ legacy: string[]; modern: string[] | null; match: boolean | null; message?: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const go = async () => {
    setErr(null);
    try {
      setRes(await postJSON(`/programs/${name}/compare`, { inputs: value.split("\n") }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <div className="grid two">
      <section className="panel">
        <h2 className="panel-title">Input lines (one per ACCEPT)</h2>
        <textarea rows={10} value={value} onChange={(e) => setText(e.target.value)} />
        <button className="btn btn-primary" style={{ marginTop: 10 }} onClick={go}>Run legacy and modern</button>
        {err && <p className="diff-bad">{err}</p>}
      </section>
      <section className="panel">
        <h2 className="panel-title">Side by side</h2>
        {res ? (
          <>
            {res.match != null && <div className={`match ${res.match ? "yes" : "no"}`}>{res.match ? "Identical output" : "Outputs differ"}</div>}
            {res.message && <div className="notice">{res.message}</div>}
            <div className="grid split" style={{ marginTop: 10 }}>
              <div><div className="faint">COBOL (reference interpreter)</div><div className="out">{res.legacy.join("\n")}</div></div>
              <div><div className="faint">Migrated Python (sandboxed)</div><div className="out">{res.modern?.join("\n") ?? "-"}</div></div>
            </div>
          </>
        ) : <div className="empty">Edit the inputs and run both versions.</div>}
      </section>
    </div>
  );
}

export default function ProgramPage() {
  return (
    <Suspense fallback={<div className="empty">Loading…</div>}>
      <Workbench />
    </Suspense>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge, Kpi, Readiness } from "@/components/ui";
import { active, pct, Portfolio, postJSON } from "@/lib/api";
import { usePoll } from "@/lib/usePoll";

export default function PortfolioPage() {
  const router = useRouter();
  const [fast, setFast] = useState(false);
  const { data, error, refresh } = usePoll<Portfolio>("/portfolio", fast ? 1500 : 6000);
  const [busy, setBusy] = useState(false);
  const anyActive = data?.programs_list.some((p) => active(p.latest_run)) ?? false;
  if (anyActive !== fast) setTimeout(() => setFast(anyActive), 0);

  const migrateAll = async () => {
    setBusy(true);
    try {
      await postJSON("/migrate-all");
      setFast(true);
      refresh();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="head">
        <div>
          <h1>Modernization portfolio</h1>
          <p className="sub">Legacy COBOL banking programs, their migration status and readiness to go live in Python</p>
        </div>
        <button className="btn btn-primary" onClick={migrateAll} disabled={busy || anyActive || !data}>
          {anyActive ? "Agents working…" : "Migrate all programs"}
        </button>
      </div>

      {error && <div className="notice">Cannot reach the LegacyLift API. Start it with <span className="mono">make serve</span>.</div>}

      {data && (
        <>
          <div className="grid kpis">
            <Kpi label="COBOL programs" value={data.programs} note={`${data.loc} lines of legacy code`} />
            <Kpi label="Migrated & verified" value={`${data.migrated} / ${data.programs}`} note="100% equivalence required" />
            <Kpi label="Average readiness" value={data.avg_readiness ?? "-"} note="out of 100" />
            <Kpi label="Legacy defects found" value={data.findings} note="silent truncation, infinite loops" />
            <Kpi label="Migration runs" value={data.runs} note="each with a full agent timeline" />
          </div>

          <section className="panel">
            <h2 className="panel-title">Programs <span className="faint" style={{ textTransform: "none", letterSpacing: 0 }}>click a row to open the workbench</span></h2>
            <table>
              <thead>
                <tr>
                  <th>Program</th><th className="num">Lines</th><th className="num">Complexity</th><th>Risk</th>
                  <th>Status</th><th>Mode</th><th className="num">Equivalence</th><th className="num">Coverage</th>
                  <th className="num">Defects</th><th style={{ width: 180 }}>Readiness</th>
                </tr>
              </thead>
              <tbody>
                {data.programs_list.map((p) => {
                  const r = p.latest_run;
                  return (
                    <tr key={p.name} className="link" onClick={() => router.push(`/program?name=${p.name}`)}>
                      <td className="mono" style={{ fontWeight: 700 }}>{p.name}</td>
                      <td className="num">{p.loc}</td>
                      <td className="num">{p.complexity}</td>
                      <td><Badge kind={p.risk} /></td>
                      <td>{r ? <Badge kind={r.status} /> : <Badge kind="none">not migrated</Badge>}</td>
                      <td className="muted">{r?.mode ?? "-"}</td>
                      <td className="num">{r?.cases ? `${pct(r.pass_rate)} of ${r.cases}` : "-"}</td>
                      <td className="num">{pct(r?.branch_coverage)}</td>
                      <td className="num">{r && r.status !== "running" && r.status !== "queued" ? r.findings : "-"}</td>
                      <td><Readiness value={r?.readiness} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
        </>
      )}
    </>
  );
}

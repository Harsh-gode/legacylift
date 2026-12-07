import type { ReactNode } from "react";

export function Badge({ kind, children }: { kind: string; children?: ReactNode }) {
  return <span className={`badge b-${kind}`}>{children ?? kind}</span>;
}

export function Kpi({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <div className="panel">
      <div className="kpi-l">{label}</div>
      <div className="kpi-v">{value}</div>
      {note && <div className="kpi-n">{note}</div>}
    </div>
  );
}

export function Readiness({ value }: { value: number | null | undefined }) {
  if (value == null) return <span className="faint">-</span>;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <div className="bar" style={{ flex: 1 }}><span style={{ width: `${value}%` }} /></div>
      <span className="mono" style={{ fontWeight: 700 }}>{value}</span>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";
import { postJSON } from "@/lib/api";

const TEMPLATE = `       IDENTIFICATION DIVISION.
       PROGRAM-ID. GSTCALC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-IN-TEXT              PIC X(20).
       01  WS-AMOUNT               PIC 9(9)V99   VALUE ZERO.
       01  WS-GST                  PIC 9(7)V99   VALUE ZERO.
       01  WS-OUT-AMT              PIC ZZZ,ZZZ,ZZ9.99.
       PROCEDURE DIVISION.
       0000-MAIN.
           ACCEPT WS-IN-TEXT
           COMPUTE WS-AMOUNT = FUNCTION NUMVAL(WS-IN-TEXT)
           IF WS-AMOUNT > 100000
               COMPUTE WS-GST ROUNDED = WS-AMOUNT * 0.18
           ELSE
               COMPUTE WS-GST ROUNDED = WS-AMOUNT * 0.12
           END-IF
           MOVE WS-GST TO WS-OUT-AMT
           DISPLAY "GST: " WS-OUT-AMT
           STOP RUN.
`;

export default function UploadPage() {
  const [src, setSrc] = useState(TEMPLATE);
  const [res, setRes] = useState<{ name: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const submit = async () => {
    setErr(null);
    setRes(null);
    try {
      setRes(await postJSON("/programs", { source: src }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <>
      <div className="head">
        <div>
          <h1>Add a COBOL program</h1>
          <p className="sub">Paste fixed-format COBOL (code from column 8). It is parsed, analysed and added to the portfolio and the RAG index.</p>
        </div>
      </div>
      <section className="panel">
        <textarea rows={24} value={src} onChange={(e) => setSrc(e.target.value)} spellCheck={false} />
        <div style={{ display: "flex", gap: 12, alignItems: "center", marginTop: 10 }}>
          <button className="btn btn-primary" onClick={submit}>Analyse and add</button>
          {res && <span>Added <Link className="mono" style={{ color: "var(--accent)", fontWeight: 700 }} href={`/program?name=${res.name}`}>{res.name}</Link>, open it and run the migration.</span>}
          {err && <span className="diff-bad" style={{ color: "var(--bad)" }}>{err}</span>}
        </div>
        <p className="faint" style={{ fontSize: 12.5 }}>
          Supported: MOVE, COMPUTE, ADD/SUBTRACT/MULTIPLY/DIVIDE, IF, EVALUATE, PERFORM (incl. VARYING/UNTIL/TIMES), ACCEPT,
          DISPLAY, 88-levels, numeric/text/edited PICs. Not yet: GO TO, files, COPY, OCCURS, REDEFINES, COMP-3.
        </p>
      </section>
    </>
  );
}

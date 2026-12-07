"use client";

import { useEffect, useRef } from "react";

const COBOL_KW = new Set(("IDENTIFICATION DIVISION PROGRAM-ID DATA WORKING-STORAGE SECTION PROCEDURE PIC VALUE " +
  "MOVE TO COMPUTE ROUNDED ADD SUBTRACT FROM MULTIPLY BY DIVIDE INTO GIVING IF ELSE END-IF EVALUATE WHEN OTHER " +
  "END-EVALUATE PERFORM VARYING UNTIL TIMES END-PERFORM DISPLAY ACCEPT STOP RUN GOBACK CONTINUE AND OR NOT TRUE " +
  "THRU FUNCTION NUMVAL ZERO ZEROS SPACES SPACE").split(" "));
const PY_KW = new Set(("def class return if elif else for while not and or in is import from try except raise " +
  "pass None True False self lambda with as").split(" "));

type Tok = { t: string; c?: string };

function tokenize(line: string, lang: "cobol" | "python"): Tok[] {
  if (lang === "cobol" && line.length > 6 && (line[6] === "*" || line[6] === "/")) return [{ t: line, c: "cm" }];
  const out: Tok[] = [];
  const re = lang === "python"
    ? /(#.*$)|("[^"]*"|'[^']*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|(\s+|.)/g
    : /(\*>.*$)|("[^"]*"|'[^']*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z0-9][A-Za-z0-9-]*)|(\s+|.)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(line))) {
    if (m[1]) out.push({ t: m[1], c: "cm" });
    else if (m[2]) out.push({ t: m[2], c: "str" });
    else if (m[3]) out.push({ t: m[3], c: "nm" });
    else if (m[4]) out.push({ t: m[4], c: (lang === "python" ? PY_KW : COBOL_KW).has(lang === "python" ? m[4] : m[4].toUpperCase()) ? "kw" : undefined });
    else out.push({ t: m[0] });
  }
  return out;
}

/** Read-only code view with line numbers, light syntax colouring and an optional highlighted line. */
export default function CodeView({ code, lang, highlight, startLine = 1 }: {
  code: string; lang: "cobol" | "python"; highlight?: number | null; startLine?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (highlight && ref.current) {
      const row = ref.current.querySelector(`[data-line="${highlight}"]`);
      row?.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }, [highlight]);
  const lines = code.replace(/\n$/, "").split("\n");
  return (
    <div className="code" ref={ref}>
      <table>
        <tbody>
          {lines.map((ln, i) => {
            const no = i + startLine;
            return (
              <tr key={i} data-line={no} className={no === highlight ? "hl" : ""}>
                <td className="ln">{no}</td>
                <td>{tokenize(ln, lang).map((tk, j) => tk.c ? <span key={j} className={tk.c}>{tk.t}</span> : tk.t)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

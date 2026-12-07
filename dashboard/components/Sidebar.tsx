"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { Health } from "@/lib/api";
import { usePoll } from "@/lib/usePoll";

const LINKS = [
  { href: "/", label: "Portfolio" },
  { href: "/program", label: "Program workbench" },
  { href: "/ask", label: "Ask the codebase" },
  { href: "/upload", label: "Add a program" },
];

export default function Sidebar() {
  const path = usePathname();
  const { data: h, error } = usePoll<Health>("/health", 15000);
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">LL</div>
        <div>
          <div className="brand-name">LegacyLift</div>
          <div className="brand-sub">COBOL → Python, verified</div>
        </div>
      </div>
      <nav className="nav">
        {LINKS.map((l) => (
          <Link key={l.href} href={l.href} className={(l.href === "/" ? path === "/" : path.startsWith(l.href)) ? "active" : ""}>
            {l.label}
          </Link>
        ))}
      </nav>
      <div className="side-status">
        {error ? (
          <span><i className="led off" /> API offline (make serve)</span>
        ) : h ? (
          <>
            <span><i className={`led ${h.llm.configured ? "on" : ""}`} /> LLM: {h.llm.configured ? h.llm.model : "off (deterministic)"}</span>
            <span><i className="led on" /> DB: {h.database}{h.pgvector ? " + pgvector" : ""}</span>
            <span><i className="led on" /> RAG: {h.rag.chunks} chunks ({h.rag.vector_store})</span>
            <span><i className={`led ${h.gnucobol ? "on" : ""}`} /> GnuCOBOL: {h.gnucobol ? "installed" : "interpreter"}</span>
          </>
        ) : null}
      </div>
    </aside>
  );
}

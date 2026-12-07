"""Multi-agent modernization workflow (LangGraph).

    analyst -> test_designer -> documenter -> migrator -> verifier --(all pass)--> reviewer
                                                 ^             |
                                                 +--(repair)---+  failing diffs go back to the migrator
                                                               +--(fallback)--> deterministic migrator

* analyst        parses the COBOL, extracts structure, data flow and business rules, retrieves
                 migration guidance for the language features it finds (RAG)
* test_designer  records the legacy behaviour as characterization tests (coverage-guided) and
                 reports latent defects it observes (silent truncation, infinite loops)
* documenter     writes the business-rules document (LLM, grounded and citation-checked; template without LLM)
* migrator       writes the Python module (LLM, or the deterministic translator)
* verifier       runs old vs new on every test in a sandbox
* reviewer       scores migration readiness and writes the report

The equivalence tests are the gate: LLM-written code is only accepted if it is byte-identical
to the legacy program on every case. Otherwise the agents repair it, and finally fall back to the
deterministic translation, so a run never ships unverified code.
"""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from typing import TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from ..analysis import analyze
from ..cobol.parser import CobolSyntaxError, parse
from ..equivalence import compare
from ..testgen import generate
from ..translate import prelude, translate
from .llm import content, extract_code
from .prompts import DOCUMENTER_SYSTEM, DOCUMENTER_USER, MIGRATOR_SYSTEM, MIGRATOR_USER, REPAIR_USER

FEATURE_QUERIES = {
    "ROUNDED arithmetic": "ROUNDED half away from zero truncation default",
    "loops (PERFORM VARYING/UNTIL/TIMES)": "PERFORM VARYING UNTIL TIMES loop counter wraps",
    "88-level condition names": "88-level condition names translate to boolean",
    "edited print formats": "edited picture Z floating minus comma print format",
    "signed decimals": "unsigned fields lose the sign signed PIC",
    "EVALUATE": "EVALUATE TRUE WHEN THRU if elif",
    "FUNCTION NUMVAL": "NUMVAL converts text to number",
}


class MigrationState(TypedDict, total=False):
    name: str
    source: str
    program: object
    analysis: dict
    guidance: list
    suite: object
    rules_md: str
    python: str
    mode: str
    attempts: int
    max_attempts: int
    report: dict
    feedback: list
    feedback_info: dict
    python_llm_body: str
    readiness: int
    report_md: str
    timeline: list
    error: str


def _log(state, agent, status, detail, t0):
    entry = {"agent": agent, "status": status, "detail": detail, "ms": int((time.perf_counter() - t0) * 1000),
             "at": datetime.now(UTC).isoformat(timespec="seconds")}
    return (state.get("timeline") or []) + [entry]


def build_workflow(kb, llm=None, max_attempts: int = 3, on_step=None):
    """kb: rag.KnowledgeBase; llm: LangChain chat model or None (deterministic mode)."""

    def notify(state_update):
        if on_step and state_update.get("timeline"):
            on_step(state_update["timeline"][-1])
        return state_update

    # ---------------------------------------------------------------- analyst
    def analyst(state: MigrationState):
        t0 = time.perf_counter()
        try:
            program = parse(state["source"])
        except CobolSyntaxError as exc:
            return notify({"error": f"parse error: {exc}", "timeline": _log(state, "analyst", "error", str(exc), t0)})
        a = analyze(program).to_dict()
        queries = [FEATURE_QUERIES[f] for f in a["features"] if f in FEATURE_QUERIES]
        guidance, seen = [], set()
        for q in queries + ["characterization tests equivalence legacy defects report"]:
            for hit in kb.search(q, 1, source="guide"):
                if hit["id"] not in seen:
                    seen.add(hit["id"])
                    guidance.append(hit)
        detail = (f"{a['loc']} lines, {len(a['paragraphs'])} paragraphs, {len(a['rules'])} rules, "
                  f"complexity {a['complexity']} ({a['risk']} risk); retrieved {len(guidance)} guidance passages")
        return notify({"program": program, "analysis": a, "guidance": guidance, "attempts": 0,
                       "max_attempts": state.get("max_attempts") or max_attempts,
                       "timeline": _log(state, "analyst", "ok", detail, t0)})

    # ---------------------------------------------------------------- test designer
    def test_designer(state: MigrationState):
        t0 = time.perf_counter()
        suite = generate(state["program"])
        detail = (f"{len(suite.cases)} characterization tests, branch coverage {suite.branch_coverage:.0%} "
                  f"({suite.branches_hit}/{suite.branches_total}), {len(suite.findings)} legacy findings")
        return notify({"suite": suite, "timeline": _log(state, "test_designer", "ok", detail, t0)})

    # ---------------------------------------------------------------- documenter
    def documenter(state: MigrationState):
        t0 = time.perf_counter()
        facts = doc_facts(state)
        if llm is None:
            return notify({"rules_md": template_rules_doc(state),
                           "timeline": _log(state, "documenter", "ok", "template documentation (no LLM)", t0)})
        guidance = "\n\n".join(f"[{g['id']}] {g['text']}" for g in state["guidance"][:4])
        messages = [SystemMessage(DOCUMENTER_SYSTEM),
                    HumanMessage(DOCUMENTER_USER.format(program=state["name"], facts=json.dumps(facts, indent=1),
                                                        guidance=guidance))]
        issues = []
        for attempt in (1, 2):
            reply = content(llm.invoke(messages))
            issues = check_doc(reply, state)
            if not issues:
                return notify({"rules_md": reply, "timeline": _log(
                    state, "documenter", "ok", f"LLM documentation verified (attempt {attempt})", t0)})
            messages += [AIMessage(reply), HumanMessage("Problems: " + "; ".join(issues[:8]) +
                                                        ". Rewrite the whole document fixing them.")]
        return notify({"rules_md": template_rules_doc(state), "timeline": _log(
            state, "documenter", "fallback", "LLM doc failed grounding checks (" + "; ".join(issues[:3]) +
            ") - template used", t0)})

    # ---------------------------------------------------------------- migrator
    def migrator(state: MigrationState):
        t0 = time.perf_counter()
        attempts = state.get("attempts", 0) + 1
        mode = state.get("mode")
        if llm is None or mode == "hybrid":
            code = translate(state["program"])
            label = "deterministic" if llm is None else "hybrid"
            return notify({"python": code, "mode": label, "attempts": attempts, "timeline": _log(
                state, "migrator", "ok", f"deterministic translation ({len(code.splitlines())} lines)", t0)})
        a = state["analysis"]
        facts = {k: a[k] for k in ("paragraphs", "call_graph", "inputs", "features", "rules")}
        guidance = "\n\n".join(f"[{g['id']}] {g['text']}" for g in state["guidance"][:5])
        messages = [SystemMessage(MIGRATOR_SYSTEM),
                    HumanMessage(MIGRATOR_USER.format(program=state["name"], source=state["source"],
                                                      facts=json.dumps(facts, indent=1), guidance=guidance))]
        if state.get("feedback"):
            messages += [AIMessage(f"```python\n{state['python_llm_body']}\n```"),
                         HumanMessage(REPAIR_USER.format(**state["feedback_info"]))]
        body = extract_code(content(llm.invoke(messages)))
        code = prelude() + "\n\n# ---- migrated business logic (LLM-written, verified by equivalence tests)\n" + body
        return notify({"python": code, "python_llm_body": body, "mode": "llm", "attempts": attempts,
                       "timeline": _log(state, "migrator", "ok", f"LLM translation attempt {attempts} "
                                                                  f"({len(body.splitlines())} lines)", t0)})

    # ---------------------------------------------------------------- verifier
    def verifier(state: MigrationState):
        t0 = time.perf_counter()
        report = compare(state["python"], state["suite"])
        if report.error:
            detail, status = f"code rejected: {report.error[:200]}", "fail"
        else:
            detail = f"{report.passed}/{report.total} equivalence tests passed"
            status = "ok" if report.passed == report.total else "fail"
        fails = report.failures(3)
        info = {"failed": report.total - report.passed, "total": report.total,
                "failures": report.error or "\n".join(f"- inputs {f.inputs}: {f.first_diff}" for f in fails)}
        return notify({"report": report, "feedback": [f.first_diff for f in fails], "feedback_info": info,
                       "timeline": _log(state, "verifier", status, detail, t0)})

    def route(state: MigrationState) -> str:
        r = state["report"]
        if not r.error and r.passed == r.total:
            return "reviewer"
        if state["mode"] == "llm":
            return "repair" if state["attempts"] < state["max_attempts"] else "fallback"
        return "reviewer"

    def fallback(state: MigrationState):
        t0 = time.perf_counter()
        return notify({"mode": "hybrid", "timeline": _log(
            state, "supervisor", "fallback", f"LLM code failed verification after {state['attempts']} attempts - "
                                             "switching to the deterministic translator", t0)})

    # ---------------------------------------------------------------- reviewer
    def reviewer(state: MigrationState):
        t0 = time.perf_counter()
        readiness, md = review(state)
        return notify({"readiness": readiness, "report_md": md,
                       "timeline": _log(state, "reviewer", "ok", f"migration readiness {readiness}/100", t0)})

    g = StateGraph(MigrationState)
    for name, fn in [("analyst", analyst), ("test_designer", test_designer), ("documenter", documenter),
                     ("migrator", migrator), ("verifier", verifier), ("fallback", fallback), ("reviewer", reviewer)]:
        g.add_node(name, fn)
    g.add_edge(START, "analyst")
    g.add_conditional_edges("analyst", lambda s: END if s.get("error") else "test_designer")
    g.add_edge("test_designer", "documenter")
    g.add_edge("documenter", "migrator")
    g.add_edge("migrator", "verifier")
    g.add_conditional_edges("verifier", route, {"reviewer": "reviewer", "repair": "migrator", "fallback": "fallback"})
    g.add_edge("fallback", "migrator")
    g.add_edge("reviewer", END)
    return g.compile()


# ------------------------------------------------------------------ helpers
def doc_facts(state) -> dict:
    a = state["analysis"]
    header = [ln[7:72].strip(" *") for ln in state["program"].lines[:12] if len(ln) > 7 and ln[6] == "*"]
    return {"program": state["name"], "header_comments": [h for h in header if h],
            "inputs": a["inputs"], "outputs": a["outputs"], "rules": a["rules"],
            "fields": [{k: f[k] for k in ("name", "pic", "type", "initial", "conditions")} for f in a["fields"]],
            "findings": [{k: f[k] for k in ("kind", "field", "line", "detail", "example_inputs")}
                         for f in state["suite"].findings]}


def check_doc(md: str, state) -> list[str]:
    """Grounding guardrail for the LLM documentation."""
    p, a = state["program"], state["analysis"]
    issues = [f"missing section {s}" for s in ("## Purpose", "## Inputs", "## Business rules", "## Outputs",
                                                "## Known defects") if s not in md]
    valid_lines = {r["line"] for r in a["rules"]} | {i["line"] for i in a["inputs"]} | \
        {o["line"] for o in a["outputs"]} | {f["line"] for f in state["suite"].findings} | \
        {f["line"] for f in a["fields"]}
    for ln in set(int(x) for x in re.findall(r"\blines? (\d+)", md)):
        if ln not in valid_lines:
            issues.append(f"line {ln} is not a rule/input/output line")
    known = set(p.items) | set(p.conditions) | {x.name for x in p.paragraphs}
    for name in set(re.findall(r"\b(?:WS|[0-9]{4})-[A-Z0-9-]+\b", md)):
        if name.rstrip("-") not in known:
            issues.append(f"unknown name {name}")
    return issues


def template_rules_doc(state) -> str:
    a, suite = state["analysis"], state["suite"]
    header = [ln[7:72].strip(" *") for ln in state["program"].lines[:12] if len(ln) > 7 and ln[6] == "*"]
    out = [f"# {state['name']} - business rules", "", "## Purpose", " ".join(h for h in header if h) or "-", "",
           "## Inputs"]
    for i, inp in enumerate(a["inputs"], 1):
        allowed = f" Allowed values: {', '.join(inp['allowed'])}." if inp["allowed"] else ""
        out.append(f"{i}. {inp['meaning']} - {inp['type']} (line {inp['line']}).{allowed}")
    out += ["", "## Business rules"]
    for i, r in enumerate(a["rules"], 1):
        out.append(f"{i}. **{r['kind'].title()}** in {r['paragraph']}: `{r['text']}` (line {r['line']})")
    out += ["", "## Outputs"]
    for o in a["outputs"]:
        out.append(f"- `{' '.join(o['items'])}` (line {o['line']})")
    out += ["", "## Known defects in the legacy program"]
    if suite.findings:
        for f in suite.findings:
            out.append(f"- {f['detail']} Example inputs: `{f['example_inputs']}`.")
    else:
        out.append("- None observed in the characterization tests.")
    out += ["", "## Notes for the migration"]
    out += [f"- {g['title']} - {g['section']} [{g['id']}]" for g in state["guidance"][:5]]
    return "\n".join(out) + "\n"


def review(state) -> tuple[int, str]:
    a, suite, r = state["analysis"], state["suite"], state["report"]
    pass_rate = 0.0 if r.error else r.pass_rate
    complexity_pts = 15 if a["complexity"] <= 8 else 10 if a["complexity"] <= 15 else 5
    defect_pts = max(0, 15 - 5 * len({(f["kind"], f["field"]) for f in suite.findings}))
    readiness = round(50 * pass_rate + 20 * suite.branch_coverage + complexity_pts + defect_pts)
    verdict = "ready to deploy behind a feature flag" if pass_rate == 1 else "NOT ready - equivalence failures"
    md = [f"# Migration report: {state['name']}", "",
          "| Metric | Value |", "|---|---|",
          f"| Equivalence tests passed | {r.passed}/{r.total} |",
          f"| Branch coverage of tests | {suite.branch_coverage:.0%} ({suite.branches_hit}/{suite.branches_total}) |",
          f"| Translation mode | {state['mode']} (attempts: {state['attempts']}) |",
          f"| Complexity | {a['complexity']} ({a['risk']} risk) |",
          f"| Legacy defects found | {len(suite.findings)} |",
          f"| **Readiness** | **{readiness}/100** - {verdict} |", "",
          "Readiness = 50 x equivalence pass rate + 20 x branch coverage + up to 15 for low complexity "
          "+ up to 15 for few legacy defects.", "", "## Agent timeline"]
    md += [f"- **{t['agent']}** ({t['status']}, {t['ms']} ms): {t['detail']}" for t in state["timeline"]]
    if suite.findings:
        md += ["", "## Legacy defects to raise with the business owner"]
        md += [f"- line {f['line']}: {f['detail']}" for f in suite.findings]
    return readiness, "\n".join(md) + "\n"


def run_migration(name: str, source: str, kb, llm=None, max_attempts: int = 3, on_step=None) -> dict:
    graph = build_workflow(kb, llm, max_attempts, on_step)
    s = graph.invoke({"name": name, "source": source, "timeline": []}, {"recursion_limit": 40})
    if s.get("error"):
        return {"status": "error", "mode": None, "attempts": 0, "pass_rate": 0.0, "branch_coverage": 0.0,
                "cases": 0, "readiness": 0, "timeline": s["timeline"], "findings": [], "error": s["error"]}
    r, suite = s["report"], s["suite"]
    tests = [{"idx": res.index, "inputs": res.inputs, "expected": res.expected, "actual": res.actual,
              "passed": res.passed, "note": suite.cases[res.index].note, "first_diff": res.first_diff}
             for res in r.results]
    return {"status": "passed" if (not r.error and r.passed == r.total) else "failed", "mode": s["mode"],
            "attempts": s["attempts"], "pass_rate": 0.0 if r.error else r.pass_rate,
            "branch_coverage": suite.branch_coverage, "cases": len(suite.cases), "readiness": s["readiness"],
            "timeline": s["timeline"], "findings": suite.findings, "error": r.error, "rules_md": s["rules_md"],
            "python": s["python"], "report_md": s["report_md"], "test_results": tests,
            "analysis": s["analysis"]}

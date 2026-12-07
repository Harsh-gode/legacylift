"""Multi-agent workflow tests. A scripted LLM replaces Groq so every path is deterministic."""

from legacylift.agents.workflow import run_migration

from .conftest import FIXTURES, SAMPLES, ScriptedLLM

GOOD_CODE = "```python\n" + (FIXTURES / "odfee_idiomatic.py").read_text() + "```"
BUGGY_CODE = GOOD_CODE.replace('fee_t.fit(500 + excess * D("0.02"), rounded=True)',
                              'fee_t.fit(500 + excess * D("0.02"))')
GOOD_DOC = """## Purpose
Calculates overdraft charges.
## Inputs
WS-TIER, WS-BALANCE (line 24), WS-OD-LIMIT.
## Business rules
1. Over the limit the fee is 500 plus 2% of the excess, rounded (line 48).
2. Platinum customers pay no fee (line 57).
## Outputs
Balance, fee and status.
## Known defects in the legacy program
WS-FEE can overflow (line 48).
## Notes for the migration
Keep ROUNDED semantics."""


def test_deterministic_mode(kb):
    r = run_migration("SAVINT", SAMPLES["SAVINT"], kb, llm=None)
    assert r["status"] == "passed" and r["mode"] == "deterministic"
    assert [t["agent"] for t in r["timeline"]] == ["analyst", "test_designer", "documenter", "migrator", "verifier",
                                                   "reviewer"]
    assert "## Business rules" in r["rules_md"] and "(line " in r["rules_md"]
    assert r["readiness"] >= 80


def test_llm_migration_accepted_when_equivalent(kb):
    llm = ScriptedLLM(responses=[GOOD_DOC, GOOD_CODE])
    r = run_migration("ODFEE", SAMPLES["ODFEE"], kb, llm=llm)
    assert r["status"] == "passed" and r["mode"] == "llm" and r["attempts"] == 1
    assert "overdraft_limit" in r["python"]  # the idiomatic LLM version shipped
    assert r["rules_md"] == GOOD_DOC
    migrator_prompt = "\n".join(m.content for m in llm.seen[1])
    assert "[01_numeric_semantics" in migrator_prompt  # RAG guidance reached the prompt


def test_repair_loop_fixes_failing_code(kb):
    llm = ScriptedLLM(responses=[GOOD_DOC, BUGGY_CODE, GOOD_CODE])
    r = run_migration("ODFEE", SAMPLES["ODFEE"], kb, llm=llm)
    assert r["status"] == "passed" and r["mode"] == "llm" and r["attempts"] == 2
    statuses = [(t["agent"], t["status"]) for t in r["timeline"]]
    assert ("verifier", "fail") in statuses and statuses[-2] == ("verifier", "ok")
    repair_prompt = llm.seen[-1][-1].content
    assert "failed" in repair_prompt and "expected" in repair_prompt  # diffs were fed back


def test_fallback_to_deterministic_after_repeated_failures(kb):
    llm = ScriptedLLM(responses=[GOOD_DOC, BUGGY_CODE, BUGGY_CODE, "```python\nimport os\ndef run(i): return []\n```"])
    r = run_migration("ODFEE", SAMPLES["ODFEE"], kb, llm=llm, max_attempts=3)
    assert r["status"] == "passed" and r["mode"] == "hybrid"
    assert any(t["agent"] == "supervisor" and t["status"] == "fallback" for t in r["timeline"])
    assert "overdraft_limit" not in r["python"]  # deterministic translation shipped instead


def test_hallucinated_documentation_replaced(kb):
    bad_doc = GOOD_DOC.replace("(line 48)", "(line 999)").replace("WS-TIER", "WS-CUSTOMER-SEGMENT")
    llm = ScriptedLLM(responses=[bad_doc, bad_doc, GOOD_CODE])
    r = run_migration("ODFEE", SAMPLES["ODFEE"], kb, llm=llm)
    doc_step = next(t for t in r["timeline"] if t["agent"] == "documenter")
    assert doc_step["status"] == "fallback" and "line 999" in doc_step["detail"]
    assert "WS-CUSTOMER-SEGMENT" not in r["rules_md"]


def test_parse_error_stops_cleanly(kb):
    r = run_migration("BAD", "       PROCEDURE DIVISION.\n       0000-MAIN.\n           GO TO 0000-MAIN.\n", kb)
    assert r["status"] == "error" and "GO" in r["error"]

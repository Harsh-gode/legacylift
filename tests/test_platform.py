"""RAG, storage, API, MCP server and CLI."""

import asyncio
import os

import pytest
from fastapi.testclient import TestClient

from legacylift import db
from legacylift.rag import KnowledgeBase
from legacylift.service import LegacyLift


def test_rag_finds_code_and_guidance(kb):
    assert kb.search("where is the overdraft fee calculated", 1, "code")[0]["id"] == "ODFEE:1000-OVERDRAFT-FEE"
    assert kb.search("how is the EMI computed", 1, "code")[0]["id"] == "LOANEMI:1000-CALC-EMI"
    top_guide = kb.search("how should ROUNDED be translated to python", 1, "guide")[0]["id"]
    assert top_guide.startswith("01_numeric_semantics")


@pytest.fixture
def ll(tmp_path):
    return LegacyLift(engine=db.get_engine(f"sqlite:///{tmp_path / 'test.db'}"), out_dir=tmp_path / "migrated")


def test_service_migrates_and_writes_microservice(ll, tmp_path):
    run_id = ll.migrate("LOANEMI", wait=True, llm=None)
    r = db.get_run(ll.engine, run_id)
    assert r["status"] == "passed" and len(r["tests"]) == r["cases"] and r["artifacts"]["python"]
    assert (tmp_path / "migrated" / "loanemi.py").exists() and (tmp_path / "migrated" / "service.py").exists()
    import importlib.util

    spec = importlib.util.spec_from_file_location("svc", tmp_path / "migrated" / "service.py")
    svc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(svc)
    out = TestClient(svc.app).post("/loanemi", json={"inputs": ["500000", "8.5", "60"]}).json()
    assert out["output"][0] == "MONTHLY EMI   :      10,258.27"
    assert db.portfolio(ll.engine)["migrated"] == 1


def test_api_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api.db'}")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    from legacylift.api import app

    with TestClient(app) as c:
        assert c.get("/health").json()["programs"] == 6
        assert len(c.get("/programs").json()) == 6
        assert c.get("/programs/ODFEE").json()["analysis"]["risk"] == "low"
        assert c.post("/programs/ODFEE/compare", json={"inputs": ["S", "-100", "50"]}).json()["modern"] is None
        state = c.app.state if hasattr(c.app, "state") else None  # noqa: F841
        from legacylift.api import state as api_state

        api_state["app"].migrate("ODFEE", wait=True, llm=None)
        cmp = c.post("/programs/odfee/compare", json={"inputs": ["S", "-120000", "50000"]}).json()
        assert cmp["match"] is True and cmp["legacy"][1] == "FEE    :       1,900.00"
        ask = c.post("/ask", json={"question": "where is the overdraft fee calculated?"}).json()
        assert ask["mode"] == "retrieval-only" and ask["sources"][0]["id"] == "ODFEE:1000-OVERDRAFT-FEE"
        bad = c.post("/programs", json={"source": "       PROCEDURE DIVISION.\n       A.\n           GO TO A.\n"})
        assert bad.status_code == 422
        run_id = c.post("/programs/SAVINT/migrate", params={"use_llm": False}).json()["run_id"]
        for _ in range(100):
            r = c.get(f"/runs/{run_id}").json()
            if r["status"] in ("passed", "failed", "error"):
                break
            import time

            time.sleep(0.1)
        assert r["status"] == "passed" and len(r["timeline"]) == 6


def test_mcp_server_tools(ll):
    from legacylift.mcp_server import build_server

    server = build_server(ll)
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert {"list_programs", "analyze_program", "migrate_program", "migration_result", "compare_outputs",
            "search", "program_source"} <= names
    res = asyncio.run(server.call_tool("migrate_program", {"name": "fdmatur"}))
    assert not res.is_error and '"passed"' in res.content[0].text
    res = asyncio.run(server.call_tool("compare_outputs", {"name": "FDMATUR", "inputs": ["100000", "3", "Y"]}))
    assert '"match": true' in res.content[0].text


def test_cli_summary(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")
    from legacylift.__main__ import main

    summary = tmp_path / "summary.md"
    assert main(["migrate", "BATCHTOT", "--no-llm", "--summary", str(summary)]) == 0
    assert "| BATCHTOT | ✅ passed" in summary.read_text()


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="set TEST_DATABASE_URL for PostgreSQL tests")
def test_postgres_and_pgvector(programs):
    engine = db.get_engine(os.environ["TEST_DATABASE_URL"])
    ll = LegacyLift(engine=engine)
    run_id = ll.migrate("ODFEE", wait=True, llm=None)
    assert db.get_run(engine, run_id)["status"] == "passed"
    if db.enable_pgvector(engine):
        kb = KnowledgeBase(programs, engine, use_pgvector=True)
        assert kb.info["vector_store"] == "pgvector"
        assert kb.search("where is the overdraft fee calculated", 1, "code")[0]["id"] == "ODFEE:1000-OVERDRAFT-FEE"

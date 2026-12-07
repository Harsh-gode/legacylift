"""Storage: PostgreSQL (recommended, with pgvector for RAG) or SQLite (zero setup).

    export DATABASE_URL=postgresql+psycopg://user@localhost:5432/legacylift
    (default: sqlite:///legacylift.db in the project folder)

Tables: programs, runs (one per migration attempt, with the agent timeline),
artifacts (business-rules doc, Python code, report), test_results (one row per case).
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.engine import Engine

from .config import ROOT

metadata = MetaData()

programs = Table(
    "programs", metadata,
    Column("name", String(30), primary_key=True),
    Column("source", Text, nullable=False),
    Column("loc", Integer), Column("complexity", Integer), Column("risk", String(10)),
    Column("features", JSON), Column("analysis", JSON),
    Column("updated_at", DateTime(timezone=True)),
)

runs = Table(
    "runs", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("program", String(30), ForeignKey("programs.name", ondelete="CASCADE"), nullable=False),
    Column("status", String(20), nullable=False),  # queued | running | passed | failed | error
    Column("mode", String(60)),  # llm | deterministic | hybrid (llm failed verification)
    Column("started_at", DateTime(timezone=True)), Column("finished_at", DateTime(timezone=True)),
    Column("attempts", Integer), Column("pass_rate", Float), Column("branch_coverage", Float),
    Column("cases", Integer), Column("readiness", Integer),
    Column("timeline", JSON), Column("findings", JSON), Column("error", Text),
)

artifacts = Table(
    "artifacts", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("run_id", Integer, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
    Column("kind", String(30), nullable=False),  # rules_md | python | report_md
    Column("content", Text, nullable=False),
)

test_results = Table(
    "test_results", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("run_id", Integer, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
    Column("idx", Integer), Column("inputs", JSON), Column("expected", JSON), Column("actual", JSON),
    Column("passed", Boolean), Column("note", Text), Column("first_diff", Text),
)


def database_url() -> str:
    url = os.getenv("DATABASE_URL") or f"sqlite:///{ROOT / 'legacylift.db'}"
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def get_engine(url: str | None = None) -> Engine:
    url = url or database_url()
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    eng = create_engine(url, **kwargs)
    metadata.create_all(eng)
    return eng


def is_postgres(engine: Engine) -> bool:
    return engine.dialect.name == "postgresql"


def enable_pgvector(engine: Engine) -> bool:
    if not is_postgres(engine):
        return False
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
        return True
    except Exception:
        return False


def now():
    return datetime.now(UTC)


# ------------------------------------------------------------------ programs
def upsert_program(engine: Engine, name: str, source: str, analysis: dict):
    row = {"name": name, "source": source, "loc": analysis["loc"], "complexity": analysis["complexity"],
           "risk": analysis["risk"], "features": analysis["features"], "analysis": analysis, "updated_at": now()}
    with engine.begin() as conn:
        exists = conn.execute(select(programs.c.name).where(programs.c.name == name)).first()
        if exists:
            conn.execute(update(programs).where(programs.c.name == name).values(**row))
        else:
            conn.execute(insert(programs).values(**row))


def list_programs(engine: Engine) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(select(programs.c.name, programs.c.loc, programs.c.complexity, programs.c.risk,
                                   programs.c.features).order_by(programs.c.name)).mappings().all()
        out = []
        for r in rows:
            latest = conn.execute(select(runs).where(runs.c.program == r["name"]).order_by(runs.c.id.desc())
                                  .limit(1)).mappings().first()
            out.append({**dict(r), "latest_run": _run_summary(latest) if latest else None})
    return out


def get_program(engine: Engine, name: str) -> dict | None:
    with engine.connect() as conn:
        r = conn.execute(select(programs).where(programs.c.name == name)).mappings().first()
    return dict(r) if r else None


# ------------------------------------------------------------------ runs
def start_run(engine: Engine, program: str, status: str = "running") -> int:
    with engine.begin() as conn:
        res = conn.execute(insert(runs).values(program=program, status=status, started_at=now(), timeline=[]))
        return res.inserted_primary_key[0]


def update_run(engine: Engine, run_id: int, **values):
    with engine.begin() as conn:
        conn.execute(update(runs).where(runs.c.id == run_id).values(**values))


def finish_run(engine: Engine, run_id: int, result: dict):
    with engine.begin() as conn:
        conn.execute(update(runs).where(runs.c.id == run_id).values(
            status=result["status"], mode=result["mode"], finished_at=now(), attempts=result["attempts"],
            pass_rate=result["pass_rate"], branch_coverage=result["branch_coverage"], cases=result["cases"],
            readiness=result["readiness"], timeline=result["timeline"], findings=result["findings"],
            error=result.get("error")))
        for kind in ("rules_md", "python", "report_md"):
            if result.get(kind):
                conn.execute(insert(artifacts).values(run_id=run_id, kind=kind, content=result[kind]))
        if result.get("test_results"):
            conn.execute(insert(test_results), [{**t, "run_id": run_id} for t in result["test_results"]])


def _run_summary(r) -> dict:
    keys = ("id", "program", "status", "mode", "attempts", "pass_rate", "branch_coverage", "cases", "readiness",
            "started_at", "finished_at", "error")
    out = {k: r[k] for k in keys}
    for k in ("started_at", "finished_at"):
        out[k] = out[k].isoformat() if out[k] else None
    out["findings"] = len(r["findings"] or [])
    return out


def get_run(engine: Engine, run_id: int) -> dict | None:
    with engine.connect() as conn:
        r = conn.execute(select(runs).where(runs.c.id == run_id)).mappings().first()
        if not r:
            return None
        arts = conn.execute(select(artifacts.c.kind, artifacts.c.content).where(artifacts.c.run_id == run_id)) \
            .mappings().all()
        tests = conn.execute(select(test_results).where(test_results.c.run_id == run_id)
                             .order_by(test_results.c.idx)).mappings().all()
    out = _run_summary(r)
    out.update(timeline=r["timeline"] or [], findings=r["findings"] or [],
               artifacts={a["kind"]: a["content"] for a in arts},
               tests=[{k: t[k] for k in ("idx", "inputs", "expected", "actual", "passed", "note", "first_diff")}
                      for t in tests])
    return out


def latest_run_id(engine: Engine, program: str, status: str | None = None) -> int | None:
    q = select(runs.c.id).where(runs.c.program == program)
    if status:
        q = q.where(runs.c.status == status)
    with engine.connect() as conn:
        r = conn.execute(q.order_by(runs.c.id.desc()).limit(1)).first()
    return r[0] if r else None


def portfolio(engine: Engine) -> dict:
    progs = list_programs(engine)
    done = [p["latest_run"] for p in progs if p["latest_run"] and p["latest_run"]["status"] in ("passed", "failed")]
    with engine.connect() as conn:
        total_runs = conn.execute(text("SELECT count(*) FROM runs")).scalar()
    return {
        "programs": len(progs),
        "loc": sum(p["loc"] or 0 for p in progs),
        "migrated": sum(1 for r in done if r["status"] == "passed"),
        "avg_readiness": round(sum(r["readiness"] or 0 for r in done) / len(done)) if done else None,
        "findings": sum(r["findings"] for r in done),
        "runs": total_runs,
    }

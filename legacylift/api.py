"""LegacyLift REST API.

    uvicorn legacylift.api:app --port 8100
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import __version__, db
from .agents.llm import content, get_llm
from .cobol.parser import CobolSyntaxError
from .equivalence import UnsafeCode, normalise, run_sandboxed
from .service import LegacyLift
from .testgen import run_legacy

state: dict = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    state["app"] = LegacyLift()
    yield


app = FastAPI(title="LegacyLift", version=__version__, lifespan=lifespan,
              description="Multi-agent COBOL modernization with verified equivalence")
app.add_middleware(CORSMiddleware, allow_methods=["*"], allow_headers=["*"],
                   allow_origins=os.getenv("LEGACYLIFT_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
                   .split(","))


def ll() -> LegacyLift:
    return state["app"]


class UploadRequest(BaseModel):
    source: str = Field(..., description="COBOL source (fixed format)")


class CompareRequest(BaseModel):
    inputs: list[str]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)


@app.get("/health")
def health():
    return {"status": "ok", **ll().status()}


@app.get("/portfolio")
def portfolio():
    return {**db.portfolio(ll().engine), "programs_list": db.list_programs(ll().engine)}


@app.get("/programs")
def programs():
    return db.list_programs(ll().engine)


@app.get("/programs/{name}")
def program(name: str):
    row = db.get_program(ll().engine, name.upper())
    if not row:
        raise HTTPException(404, "unknown program")
    runs_list = _runs(name.upper())
    return {"name": row["name"], "source": row["source"], "analysis": row["analysis"], "runs": runs_list}


def _runs(name: str) -> list:
    from sqlalchemy import select

    with ll().engine.connect() as conn:
        rows = conn.execute(select(db.runs).where(db.runs.c.program == name).order_by(db.runs.c.id.desc())
                            .limit(10)).mappings().all()
    return [db._run_summary(r) for r in rows]


@app.post("/programs")
def upload(req: UploadRequest):
    try:
        analysis = ll().add_program(req.source)
    except CobolSyntaxError as exc:
        raise HTTPException(422, f"COBOL syntax error: {exc}") from None
    return {"name": analysis["program_id"], "analysis": analysis}


@app.post("/programs/{name}/migrate")
def migrate(name: str, use_llm: bool = Query(True, description="use the LLM if GROQ_API_KEY is set")):
    try:
        run_id = ll().migrate(name.upper(), llm="auto" if use_llm else None)
    except KeyError:
        raise HTTPException(404, "unknown program") from None
    return {"run_id": run_id}


@app.post("/migrate-all")
def migrate_all(use_llm: bool = True):
    return {"run_ids": ll().migrate_all(llm="auto" if use_llm else None)}


@app.get("/runs/{run_id}")
def run(run_id: int):
    r = db.get_run(ll().engine, run_id)
    if not r:
        raise HTTPException(404, "unknown run")
    return r


@app.post("/programs/{name}/compare")
def compare_side_by_side(name: str, req: CompareRequest):
    """Run the legacy program and the latest verified migration on the same inputs."""
    name = name.upper()
    prog = ll().programs.get(name)
    if prog is None:
        raise HTTPException(404, "unknown program")
    legacy, branches = run_legacy(prog, list(req.inputs))
    code = ll().migrated_code(name)
    if code is None:
        return {"legacy": legacy, "modern": None, "match": None, "message": "no verified migration yet"}
    try:
        modern = run_sandboxed(code, [list(req.inputs)])[0]
    except (UnsafeCode, RuntimeError) as exc:
        raise HTTPException(500, str(exc)) from None
    return {"legacy": legacy, "modern": modern, "match": normalise(legacy) == normalise(modern),
            "branches": sorted(branches)}


@app.get("/search")
def search(q: str = Query(..., min_length=2), k: int = Query(5, le=20), source: str | None = None):
    return ll().kb.search(q, k, source)


@app.post("/ask")
def ask(req: AskRequest):
    """Ask about the legacy codebase. RAG over the COBOL paragraphs and the migration guides;
    the LLM answers from the retrieved passages only (extractive answer without an LLM)."""
    code = ll().kb.search(req.question, 4, "code")
    guides = ll().kb.search(req.question, 2, "guide")
    passages = code + guides
    llm = get_llm()
    if llm is None:
        top = code[0] if code else None
        answer = (f"Most relevant code: **{top['title']} {top['section']}**. Set GROQ_API_KEY for a written answer."
                  if top else "No matching code found.")
        return {"answer": answer, "mode": "retrieval-only", "sources": passages}
    from langchain_core.messages import HumanMessage, SystemMessage

    context = "\n\n".join(f"[{p['id']}]\n{p['text']}" for p in passages)
    msgs = [SystemMessage("You answer questions about a bank's legacy COBOL codebase. Use ONLY the passages given. "
                          "Cite passage ids like [ODFEE:1000-OVERDRAFT-FEE]. Quote exact field names and "
                          "formulas. If the passages do not answer the question, say so."),
            HumanMessage(f"Question: {req.question}\n\nPassages:\n{context}")]
    try:
        return {"answer": content(llm.invoke(msgs)), "mode": "llm", "sources": passages}
    except Exception as exc:
        return {"answer": f"LLM unavailable ({type(exc).__name__}); see the sources below.",
                "mode": "retrieval-only", "sources": passages}

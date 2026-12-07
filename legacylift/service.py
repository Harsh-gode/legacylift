"""Application service: loads the COBOL portfolio, runs migrations in the background,
persists results and writes the migrated code plus a ready-to-run FastAPI microservice.
"""

from __future__ import annotations

import threading
from pathlib import Path

from . import db
from .agents.llm import get_llm, llm_config
from .agents.workflow import run_migration
from .analysis import analyze
from .cobol import gnucobol
from .cobol.parser import parse
from .config import MIGRATED_DIR, SAMPLES_DIR
from .rag import KnowledgeBase


class LegacyLift:
    def __init__(self, engine=None, samples_dir: Path = SAMPLES_DIR, out_dir: Path = MIGRATED_DIR):
        self.engine = engine or db.get_engine()
        self.out_dir = out_dir
        self.pgvector = db.enable_pgvector(self.engine)
        self.programs = {}
        for path in sorted(samples_dir.glob("*.cbl")):
            self.add_program(path.read_text(), rebuild=False)
        for row in db.list_programs(self.engine):  # programs uploaded earlier
            if row["name"] not in self.programs:
                src = db.get_program(self.engine, row["name"])["source"]
                self.programs[row["name"]] = parse(src)
        self.kb = KnowledgeBase(self.programs, self.engine, use_pgvector=self.pgvector)
        self._threads: dict[int, threading.Thread] = {}

    # ---------------------------------------------------------------- portfolio
    def add_program(self, source: str, rebuild: bool = True) -> dict:
        program = parse(source)  # raises CobolSyntaxError with a line number
        analysis = analyze(program).to_dict()
        db.upsert_program(self.engine, program.program_id, source, analysis)
        self.programs[program.program_id] = program
        if rebuild:
            self.kb.rebuild(self.programs)
        return analysis

    def status(self) -> dict:
        return {"llm": llm_config(), "database": self.engine.dialect.name, "pgvector": self.pgvector,
                "gnucobol": gnucobol.available(), "rag": self.kb.info, "programs": len(self.programs)}

    # ---------------------------------------------------------------- migration
    def migrate(self, name: str, wait: bool = False, llm="auto", run_id: int | None = None) -> int:
        if name not in self.programs:
            raise KeyError(name)
        source = db.get_program(self.engine, name)["source"]
        if run_id is None:
            run_id = db.start_run(self.engine, name)
        else:
            db.update_run(self.engine, run_id, status="running", started_at=db.now())
        model = get_llm() if llm == "auto" else llm
        timeline: list = []

        def on_step(entry):
            timeline.append(entry)
            db.update_run(self.engine, run_id, timeline=list(timeline))

        def work():
            try:
                result = run_migration(name, source, self.kb, model, on_step=on_step)
            except Exception as exc:  # LLM/network failure -> deterministic rerun, never a stuck run
                timeline.append({"agent": "supervisor", "status": "fallback", "ms": 0, "at": "",
                                 "detail": f"{type(exc).__name__}: {str(exc)[:200]} - rerunning without the LLM"})
                result = run_migration(name, source, self.kb, None, on_step=on_step)
                result["timeline"] = timeline + result["timeline"][len(timeline) - 1:]
            db.finish_run(self.engine, run_id, result)
            if result.get("python") and result["status"] == "passed":
                self.write_outputs(name, result)

        if wait:
            work()
        else:
            t = threading.Thread(target=work, daemon=True)
            self._threads[run_id] = t
            t.start()
        return run_id

    def migrate_all(self, wait: bool = False, llm="auto") -> list[int]:
        if wait:
            return [self.migrate(n, wait=True, llm=llm) for n in sorted(self.programs)]

        queued = [(n, db.start_run(self.engine, n, status="queued")) for n in sorted(self.programs)]

        def sequential():
            for n, run_id in queued:
                self.migrate(n, wait=True, llm=llm, run_id=run_id)
        threading.Thread(target=sequential, daemon=True).start()
        return [rid for _, rid in queued]

    def write_outputs(self, name: str, result: dict):
        self.out_dir.mkdir(exist_ok=True)
        (self.out_dir / f"{name.lower()}.py").write_text(result["python"])
        (self.out_dir / f"{name.lower()}_rules.md").write_text(result["rules_md"])
        write_modern_service(self.out_dir, {n: analyze(p).to_dict()["inputs"] for n, p in self.programs.items()
                                            if (self.out_dir / f"{n.lower()}.py").exists()})

    def migrated_code(self, name: str) -> str | None:
        run_id = db.latest_run_id(self.engine, name, status="passed")
        if run_id is None:
            return None
        return db.get_run(self.engine, run_id)["artifacts"].get("python")


SERVICE_TEMPLATE = '''"""Modern banking services generated by LegacyLift.

Each COBOL program is now a REST endpoint backed by the migrated (and equivalence-tested) Python module.

    uvicorn migrated.service:app --port 9000
"""

import importlib.util
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel, Field

HERE = Path(__file__).parent
app = FastAPI(title="Migrated banking services", version="1.0",
              description="Generated by LegacyLift from COBOL. Inputs are the original ACCEPT values in order.")


class RunRequest(BaseModel):
    inputs: list[str] = Field(..., description="input values in the order the original program read them")


class RunResponse(BaseModel):
    program: str
    output: list[str]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{{name.lower()}}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PROGRAMS = {programs}


def _register(name: str, inputs: list[str]):
    module = _load(name)

    def endpoint(req: RunRequest) -> RunResponse:
        return RunResponse(program=name, output=module.run(req.inputs))

    app.post(f"/{{name.lower()}}", response_model=RunResponse, summary=f"Run migrated {{name}}",
             description="Inputs, in order: " + "; ".join(inputs))(endpoint)


for _name, _inputs in PROGRAMS.items():
    _register(_name, _inputs)


@app.get("/health")
def health():
    return {{"status": "ok", "programs": sorted(PROGRAMS)}}
'''


def write_modern_service(out_dir: Path, inputs_by_program: dict):
    programs = {n: [f"{i['meaning']} ({i['type']})" for i in inputs] for n, inputs in sorted(inputs_by_program.items())}
    (out_dir / "__init__.py").write_text("")
    (out_dir / "service.py").write_text(SERVICE_TEMPLATE.format(programs=repr(programs)))

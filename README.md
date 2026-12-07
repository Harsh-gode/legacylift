# LegacyLift: Multi-Agent COBOL Modernization with Verified Equivalence

LegacyLift migrates legacy COBOL banking programs to modern Python using a team of AI agents, and **proves** every migration correct: the old and new code run side by side on automatically generated tests and must produce byte-identical output. It also documents the business rules buried in the code, finds latent defects in the legacy programs, and ships the result as a FastAPI microservice.

![Portfolio](docs/screenshots/portfolio.png)

## Why this problem

Banks still run core calculations (interest, EMIs, fees, credit decisions) on COBOL written decades ago. The people who wrote it have retired, and the business rules exist only in the code. Rewriting by hand is slow and risky: one rounding difference in an interest calculation affects millions of accounts. The hard part of modernization isn't writing new code; it's **proving the new code does exactly what the old code did**.

## What it does

| Agent | Job |
|---|---|
| **Analyst** | Parses the COBOL, builds the call graph and data flow, extracts every business rule with its line number, and retrieves migration guidance for the language features it finds (RAG) |
| **Test designer** | Records the legacy behaviour as characterization tests: boundary values around every threshold, coverage-guided selection, and branch coverage measured. Reports latent defects it observes. |
| **Documenter** | Writes the business-rules document for business owners (LLM, checked against the extracted facts; template without an LLM) |
| **Migrator** | Writes the Python module (LLM, or the deterministic translator) |
| **Verifier** | Runs legacy and modern code on every test in a sandbox and diffs the output |
| **Reviewer** | Scores migration readiness and writes the report |

```mermaid
flowchart LR
    A[Analyst<br/>parse · rules · RAG] --> T[Test designer<br/>characterization tests<br/>+ defect detection]
    T --> D[Documenter<br/>business rules]
    D --> M[Migrator<br/>LLM or deterministic]
    M --> V{Verifier<br/>legacy vs modern<br/>in sandbox}
    V -- all identical --> R[Reviewer<br/>readiness + report]
    V -- differences, attempts left --> M
    V -- still failing --> F[Fallback:<br/>deterministic translator] --> M
```

Tests are captured **before** anything is migrated, which is standard modernization practice. Differences go back to the migrator as concrete diffs ("output line 2: expected `FEE : 1,900.00`, got `1,899.99`"). If the LLM can't get it right in 3 attempts, the supervisor falls back to the deterministic translator, so **unverified code is never shipped**.

## Results on the sample portfolio

Six COBOL banking programs (370 lines): savings interest with TDS, loan EMI, overdraft fees, fixed-deposit maturity, credit scoring, and end-of-day batch totals.

| Program | Equivalence | Branch coverage | Readiness | Legacy defects found |
|---|---|---|---|---|
| BATCHTOT | 40/40 | 100% | 100 | 0 |
| CREDSCOR | 40/40 | 100% | 85 | 2 |
| FDMATUR | 40/40 | 100% | 90 | 3 |
| LOANEMI | 40/40 | 100% | 85 | 3 |
| ODFEE | 40/40 | 100% | 90 | 2 |
| SAVINT | 40/40 | 100% | 95 | 1 |

**Defects found in the "working" legacy code.** The test designer watches every assignment and reports what COBOL silently does wrong:
- **LOANEMI never terminates for a 999-month loan.** The loop counter `WS-I` is `PIC 9(3)`, so it wraps from 999 to 000 and the loop condition is never met.
- **CREDSCOR's FOIR silently overflows** (`PIC 9(3)V99`) when existing EMIs exceed 10× income, producing a wrong credit decision instead of an error.
- **LOANEMI's total-interest field drops the sign** when rounding makes total payments smaller than the principal.

Equivalence-first means these are reproduced exactly and flagged for the business owner, never "fixed" silently during migration.

| Legacy vs modern, side by side | Defects found in the legacy code |
|---|---|
| ![Side by side](docs/screenshots/side-by-side.png) | ![Defects](docs/screenshots/defects.png) |

| Agent timeline | Business rules extracted from COBOL |
|---|---|
| ![Workbench](docs/screenshots/workbench.png) | ![Business rules](docs/screenshots/business-rules.png) |

## How correctness is guaranteed

**1. Exact COBOL arithmetic.** COBOL numbers are fixed-point decimals defined by `PIC` clauses, and the rules matter:
- Results are **truncated** by default.
- `ROUNDED` means half *away from zero*. Python's `round()` uses banker's rounding instead, which gives different results.
- Extra leading digits are silently dropped.
- Unsigned fields lose the sign.
- Printed formats like `---,--9.99` follow their own spacing rules.

`legacylift/runtime.py` implements all of this with `Decimal` (never `float`). The same file is copied into every migrated module, so the Python and the COBOL agree to the paisa.

**2. A reference COBOL interpreter.** The original programs run in LegacyLift's own interpreter (or real **GnuCOBOL** when installed). GitHub Actions installs GnuCOBOL and cross-checks the interpreter against it on every generated test.

**3. Characterization tests.** Inputs come from boundary-value analysis: every literal the program compares against (₹99,999.99 / ₹1,00,000 / ₹1,00,000.01 for an interest slab), PIC limits, negative values and invalid codes, plus random cases. Coverage-guided selection keeps the inputs that reach new branches. Every program reaches **100% branch coverage**.

**4. A sandbox for generated code.** LLM-written code is untrusted:
- It is statically checked first: no imports outside the standard decimal/math libraries, no file or network access, no `eval`.
- It then runs in a separate process with a timeout and memory limits.

**5. Grounded documentation.** Every line number and field name in the LLM's business-rules document must exist in the extracted facts. Hallucinated references trigger a retry, then a fallback to the template.

## Tech and skills

| Skill | Where |
|---|---|
| **Python** | COBOL parser, interpreter, static analysis, translator, test generator (`legacylift/`) |
| **LangGraph, AI agents** | 6-agent workflow with conditional repair loop and fallback (`legacylift/agents/workflow.py`) |
| **LLM APIs, prompt engineering** | Groq via LangChain, grounded prompts, diff-driven repair prompts (`agents/prompts.py`, `agents/llm.py`) |
| **RAG** | Retrieval over migration guides **and** the legacy codebase (every COBOL paragraph), so "where is the overdraft fee calculated?" returns the exact lines (`legacylift/rag.py`) |
| **PostgreSQL, pgvector** | Programs, runs, agent timelines, artifacts, per-test results, and vector search (`legacylift/db.py`); SQLite for zero-setup local use |
| **FastAPI** | REST API with background migrations, side-by-side comparison and codebase Q&A (`legacylift/api.py`), **plus a generated FastAPI microservice** serving every migrated program (`migrated/service.py`) |
| **MCP** | MCP server so Claude Desktop or any MCP client can analyse, migrate and compare programs (`legacylift/mcp_server.py`) |
| **React, Next.js, TypeScript** | Dashboard: portfolio, workbench with live agent timeline, side-by-side code, tests, defects, try-it, ask-the-codebase (`dashboard/`) |
| **Git, GitHub Actions** | CI (lint, 48 tests incl. PostgreSQL + pgvector, Docker builds), a **migration-check** workflow that re-verifies the whole portfolio on every push, and a GnuCOBOL cross-check |
| **Docker** | API and dashboard images; compose with PostgreSQL + pgvector |

## Quick start

Needs Python 3.11+ and Node.js 20+.

```bash
make install                # Python + dashboard packages
make migrate                # run the agents on all 6 programs (no API key needed)
make serve                  # terminal 1: API on http://localhost:8100 (docs at /docs)
make dashboard              # terminal 2: dashboard on http://localhost:3000
```

**LLM agents:** get a free key at console.groq.com and `export GROQ_API_KEY=gsk_...` before `make serve` or `make migrate`. The default model is `openai/gpt-oss-120b` (override with `GROQ_MODEL`). Without a key, every agent runs in deterministic mode.

**PostgreSQL + pgvector:** `export DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/legacylift`. Or run everything with `docker compose up --build`.

**Real COBOL:** install GnuCOBOL (`brew install gnucobol` / `sudo apt-get install gnucobol`) and run `make cross-check`.

**The migrated microservice:**

```bash
uvicorn migrated.service:app --port 9000
curl -X POST localhost:9000/loanemi -H 'content-type: application/json' -d '{"inputs": ["500000", "8.5", "60"]}'
# {"program":"LOANEMI","output":["MONTHLY EMI   :      10,258.27", ...]}
```

**MCP (Claude Desktop)**, in `claude_desktop_config.json`:

```json
{"mcpServers": {"legacylift": {"command": "python", "args": ["-m", "legacylift.mcp_server"],
                               "cwd": "/path/to/legacylift"}}}
```

Tools: `list_programs`, `analyze_program`, `program_source`, `migrate_program`, `migration_result`, `compare_outputs`, `search`.

## API

| Endpoint | Purpose |
|---|---|
| `GET /portfolio` · `GET /programs` | Portfolio KPIs; programs with latest run |
| `GET /programs/{name}` | Source, analysis (rules, call graph, inputs), run history |
| `POST /programs` | Add a COBOL program (parsed and analysed; syntax errors return the line) |
| `POST /programs/{name}/migrate` · `POST /migrate-all` | Start the agents in the background |
| `GET /runs/{id}` | Live agent timeline, business rules, Python, report, every test result |
| `POST /programs/{name}/compare` | Run legacy and migrated code on the same inputs |
| `POST /ask` · `GET /search` | Ask the codebase (RAG; LLM answer when configured) |

## Project structure

```
legacylift/
  runtime.py        COBOL data semantics (copied into every migrated module)
  cobol/            parser, reference interpreter, GnuCOBOL runner
  analysis.py       call graph, data flow, business-rule extraction, complexity
  translate.py      deterministic COBOL -> Python translator
  testgen.py        characterization tests, boundary values, coverage, defect detection
  equivalence.py    static safety check + sandboxed old-vs-new comparison
  rag.py            embeddings + pgvector / in-memory search over guides and code
  agents/           LangGraph workflow, prompts, LLM access
  knowledge/        COBOL-to-Python migration guides (the RAG corpus)
  db.py · service.py · api.py · mcp_server.py · __main__.py (CLI)
samples/            six legacy COBOL banking programs
migrated/           generated Python modules, business-rules docs and FastAPI service
dashboard/          Next.js + TypeScript UI
scripts/            GnuCOBOL cross-check
tests/              48 tests: COBOL semantics, translation, agents (scripted LLM), API, MCP, PostgreSQL
```

## Supported COBOL

MOVE, COMPUTE (with ROUNDED), ADD/SUBTRACT/MULTIPLY/DIVIDE (with GIVING), IF/ELSE, EVALUATE (TRUE, subject, THRU, OTHER), PERFORM (paragraph, TIMES, UNTIL, inline VARYING), ACCEPT, DISPLAY, STOP RUN/GOBACK, 88-level condition names, numeric/alphanumeric/edited PICs, and FUNCTION NUMVAL/MAX/MIN/ABS.

**Not yet supported** (rejected with a clear message and line number): GO TO, file I/O, COPY books, OCCURS (tables), REDEFINES and COMP-3 packed decimals.

## Limitations

- **The samples are written for this project.** They're in a realistic mainframe style, but real portfolios are far larger and use the unsupported features above.
- **The reference interpreter is my own implementation.** CI cross-checks it against GnuCOBOL, and that check is the ground truth.
- **Equivalence is proven on the generated tests, not mathematically for all inputs.** That's why branch coverage is measured and reported.
- **The migration guides in `knowledge/` were written for this project.**

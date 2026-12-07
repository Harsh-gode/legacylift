"""MCP server: lets any MCP client (Claude Desktop, IDE agents, ...) analyse and modernise the COBOL portfolio.

    python -m legacylift.mcp_server        # stdio transport

Claude Desktop (claude_desktop_config.json):

    {"mcpServers": {"legacylift": {"command": "python", "args": ["-m", "legacylift.mcp_server"],
                                   "cwd": "/path/to/legacylift"}}}
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import db
from .equivalence import normalise, run_sandboxed
from .service import LegacyLift
from .testgen import run_legacy


def build_server(ll: LegacyLift) -> MCPServer:
    server = MCPServer(
        name="legacylift",
        instructions="Tools for a bank's legacy COBOL portfolio: list and analyse programs, read extracted business "
                     "rules, run multi-agent migrations to Python verified by equivalence tests, compare legacy vs "
                     "modern output, and search the codebase and migration guides.",
    )

    @server.tool(description="All COBOL programs with size, complexity, risk and latest migration result.")
    def list_programs() -> list[dict]:
        return db.list_programs(ll.engine)

    @server.tool(description="Static analysis of one program: paragraphs, call graph, inputs, outputs, rules.")
    def analyze_program(name: str) -> dict:
        row = db.get_program(ll.engine, name.upper())
        return row["analysis"] if row else {"error": f"unknown program {name}"}

    @server.tool(description="COBOL source of one program.")
    def program_source(name: str) -> str:
        row = db.get_program(ll.engine, name.upper())
        return row["source"] if row else f"unknown program {name}"

    @server.tool(description="Run the multi-agent migration now (analyse, test, document, migrate, verify). "
                             "Returns the run summary.")
    def migrate_program(name: str) -> dict:
        if name.upper() not in ll.programs:
            return {"error": f"unknown program {name}"}
        run_id = ll.migrate(name.upper(), wait=True)
        r = db.get_run(ll.engine, run_id)
        return {k: r[k] for k in ("id", "status", "mode", "pass_rate", "branch_coverage", "readiness", "findings",
                                  "timeline")}

    @server.tool(description="Latest migration report, business-rules document and migrated Python for a program.")
    def migration_result(name: str) -> dict:
        run_id = db.latest_run_id(ll.engine, name.upper())
        if run_id is None:
            return {"error": "not migrated yet - call migrate_program"}
        r = db.get_run(ll.engine, run_id)
        return {"status": r["status"], "readiness": r["readiness"], **r["artifacts"], "findings": r["findings"]}

    @server.tool(description="Run the legacy COBOL and the migrated Python on the same input lines and compare.")
    def compare_outputs(name: str, inputs: list[str]) -> dict:
        prog = ll.programs.get(name.upper())
        if prog is None:
            return {"error": f"unknown program {name}"}
        legacy, _ = run_legacy(prog, list(inputs))
        code = ll.migrated_code(name.upper())
        if code is None:
            return {"legacy": legacy, "modern": None, "note": "no verified migration yet"}
        modern = run_sandboxed(code, [list(inputs)])[0]
        return {"legacy": legacy, "modern": modern, "match": normalise(legacy) == normalise(modern)}

    @server.tool(description="Semantic search over the COBOL paragraphs (source='code') and migration guides "
                             "(source='guide'). Leave source empty to search both.")
    def search(query: str, source: str | None = None, k: int = 5) -> list[dict]:
        return ll.kb.search(query, k, source or None)

    return server


def main():
    build_server(LegacyLift()).run("stdio")


if __name__ == "__main__":
    main()

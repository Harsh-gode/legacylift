"""Equivalence testing: does the modern Python behave exactly like the legacy COBOL?

Generated code (especially LLM-written code) is untrusted, so it is:
1. statically checked - only `decimal`, `math`, `re`, `dataclasses`, `typing` imports; no file,
   process, network, eval/exec or dunder access;
2. executed in a separate Python process with a timeout, memory/CPU limits and an empty environment.

All test cases run in one subprocess call, then outputs are compared line by line
(trailing spaces ignored, as COBOL pads DISPLAY output differently across compilers).
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass

ALLOWED_IMPORTS = {"decimal", "math", "re", "dataclasses", "typing", "__future__", "enum", "functools"}
BANNED_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "input",
                "breakpoint", "getattr", "setattr", "delattr", "memoryview", "help", "exit", "quit"}


class UnsafeCode(Exception):
    pass


def check_safety(code: str) -> None:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise UnsafeCode(f"syntax error: {exc}") from None
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    raise UnsafeCode(f"import of {a.name} is not allowed")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                raise UnsafeCode(f"import from {node.module} is not allowed")
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            raise UnsafeCode(f"use of {node.id} is not allowed")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr not in ("__init__",):
            raise UnsafeCode(f"dunder attribute {node.attr} is not allowed")
    if not any(isinstance(n, ast.FunctionDef) and n.name == "run" for n in tree.body):
        raise UnsafeCode("module must define run(inputs) -> list[str]")


HARNESS = r'''
import json, sys
sys.setrecursionlimit(10000)
cases = json.loads(sys.stdin.read())
ns = {"__name__": "migrated"}
exec(compile(open(sys.argv[1]).read(), "migrated.py", "exec"), ns)
results = []
for inputs in cases:
    try:
        out = ns["run"](list(inputs))
        results.append([str(x) for x in out])
    except Exception as exc:
        results.append(["*** ABEND: " + type(exc).__name__])
print(json.dumps(results))
'''


def _limits():  # pragma: no cover - runs in the child process
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
        resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
    except Exception:
        pass


def run_sandboxed(code: str, cases: list[list[str]], timeout: float = 30.0) -> list[list[str]]:
    check_safety(code)
    with tempfile.TemporaryDirectory() as tmp:
        mod = os.path.join(tmp, "migrated.py")
        harness = os.path.join(tmp, "harness.py")
        with open(mod, "w") as f:
            f.write(code)
        with open(harness, "w") as f:
            f.write(HARNESS)
        proc = subprocess.run([sys.executable, "-I", harness, mod], input=json.dumps(cases), capture_output=True,
                              text=True, timeout=timeout, cwd=tmp, env={"PATH": "/usr/bin:/bin"},
                              preexec_fn=_limits if os.name == "posix" else None)
    if proc.returncode != 0:
        raise RuntimeError(f"migrated code crashed: {proc.stderr.strip()[-500:]}")
    return json.loads(proc.stdout)


@dataclass
class CaseResult:
    index: int
    inputs: list
    expected: list
    actual: list
    passed: bool
    first_diff: str | None


@dataclass
class EquivalenceReport:
    total: int
    passed: int
    pass_rate: float
    results: list
    error: str | None = None

    def failures(self, limit: int = 5) -> list:
        return [r for r in self.results if not r.passed][:limit]

    def to_dict(self) -> dict:
        return {**asdict(self), "results": [asdict(r) for r in self.results]}


def normalise(lines: list[str]) -> list[str]:
    return [str(x).rstrip() for x in lines]


def compare(code: str, suite) -> EquivalenceReport:
    cases = [c.inputs for c in suite.cases]
    try:
        actual = run_sandboxed(code, cases)
    except (UnsafeCode, RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        return EquivalenceReport(len(cases), 0, 0.0, [], error=f"{type(exc).__name__}: {exc}")
    results = []
    for i, (case, got) in enumerate(zip(suite.cases, actual, strict=True)):
        exp, act = normalise(case.expected), normalise(got)
        diff = None
        if exp != act:
            for j in range(max(len(exp), len(act))):
                e = exp[j] if j < len(exp) else "<no line>"
                a = act[j] if j < len(act) else "<no line>"
                if e != a:
                    diff = f"output line {j + 1}: expected {e!r}, got {a!r}"
                    break
        results.append(CaseResult(i, case.inputs, exp, act, exp == act, diff))
    passed = sum(r.passed for r in results)
    return EquivalenceReport(len(results), passed, round(passed / len(results), 4) if results else 0.0, results)

"""Characterization-test generation for legacy programs.

The legacy program *is* the specification, so tests capture what it does today:

1. For every ACCEPT, infer what the input means (a number for WS-BALANCE with
   PIC 9(9)V99, a code that an 88-level says is "P"/"G"/"S", ...).
2. Candidate values come from boundary-value analysis: 0, 1, the PIC maximum,
   negatives for signed fields, and every literal the program compares against
   (c - 0.01, c, c + 0.01), plus random values.
3. The interpreter runs the program and asks for inputs on demand, so loops
   that read a variable number of records always get valid input streams.
4. Coverage-guided selection keeps the runs that reach new branches, then tops up
   with random cases. Branch coverage of the final suite is reported.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from decimal import Decimal

from .analysis import literals_in, names_in, walk
from .cobol import model as m
from .cobol.interpreter import CobolRuntimeError, Interpreter, StepLimit, all_branches
from .runtime import Alnum, Num


@dataclass
class TestCase:
    inputs: list
    expected: list
    branches: list = field(default_factory=list)
    note: str = ""


@dataclass
class TestSuite:
    program_id: str
    cases: list
    branch_coverage: float
    branches_hit: int
    branches_total: int
    paragraphs_hit: list
    findings: list = field(default_factory=list)  # latent legacy defects seen while testing


def _accept_domains(program: m.Program) -> dict[int, tuple]:
    """ACCEPT line -> ("num", Num spec, interesting values) or ("text", size, choices)."""
    # numeric literals compared against each field (directly in conditions)
    compared: dict[str, set] = {}
    text_lits: dict[str, set] = {}

    def note_cond(c):
        if isinstance(c, m.Compare):
            for side, other in ((c.left, c.right), (c.right, c.left)):
                if isinstance(side, m.Var):
                    if isinstance(other, m.Lit) and isinstance(other.value, str):
                        text_lits.setdefault(side.name, set()).add(other.value)
                    for lit in literals_in(other):
                        compared.setdefault(side.name, set()).add(lit)
        for attr in ("left", "right", "operand"):
            if hasattr(c, attr) and not isinstance(c, m.Compare):
                note_cond(getattr(c, attr))

    for para in program.paragraphs:
        for s, _ in walk(para.body):
            if isinstance(s, m.If):
                note_cond(s.cond)
            elif isinstance(s, m.Perform) and s.until is not None:
                note_cond(s.until)
            elif isinstance(s, m.Evaluate):
                for w in s.whens:
                    for c in w.conds:
                        if s.subject is None:
                            note_cond(c)
                        elif isinstance(s.subject, m.Var):
                            vals = c if isinstance(c, tuple) else (c,)
                            for v in vals:
                                for lit in literals_in(v):
                                    compared.setdefault(s.subject.name, set()).add(lit)

    domains = {}
    for para in program.paragraphs:
        flat = list(walk(para.body))
        for i, (s, _) in enumerate(flat):
            if not isinstance(s, m.Accept):
                continue
            target = s.target
            nxt = flat[i + 1][0] if i + 1 < len(flat) else None
            if isinstance(nxt, m.Compute) and isinstance(nxt.expr, m.Func) and nxt.expr.name == "NUMVAL" \
                    and names_in(nxt.expr) == {target}:
                meaning = nxt.targets[0][0]
                spec = program.items[meaning].spec
                if isinstance(spec, Num):
                    domains[s.line] = ("num", spec, sorted(compared.get(meaning, set())))
                    continue
            spec = program.items[target].spec
            if isinstance(spec, Num):
                domains[s.line] = ("num", spec, sorted(compared.get(target, set())))
                continue
            item = program.items[target]
            choices = set(text_lits.get(target, set()))
            for vals in item.conditions.values():
                for v in vals:
                    if isinstance(v, str):
                        choices.add(v)
            domains[s.line] = ("text", spec.size if isinstance(spec, Alnum) else 10, sorted(choices))
    return domains


class InputSampler:
    def __init__(self, program: m.Program, rng: random.Random):
        self.rng = rng
        self.domains = _accept_domains(program)

    def numeric(self, spec: Num, literals: list) -> str:
        ulp = Decimal(1).scaleb(-spec.scale)
        top = Decimal(10) ** spec.int_digits - ulp
        r = self.rng.random()
        if r < 0.35 and literals:  # boundary around a threshold the program checks
            c = self.rng.choice(literals)
            v = self.rng.choice([c - ulp, c, c + ulp, c - 1, c + 1])
        elif r < 0.45:
            v = self.rng.choice([Decimal(0), Decimal(1), top, ulp])
        else:  # log-uniform: small and large magnitudes are both common
            mag = self.rng.uniform(0, min(spec.int_digits, 7))
            v = Decimal(str(round(10 ** mag, spec.scale)))
            # loop counts and tenures stay modest so suites run fast
            if spec.int_digits <= 3 and spec.scale == 0:
                v = Decimal(self.rng.randint(0, min(int(top), 40)))
        if spec.signed and self.rng.random() < 0.35:
            v = -v
        if not spec.signed and v < 0:
            v = -v
        v = max(min(v, top), -top)
        return f"{v.quantize(ulp)}" if spec.scale else f"{int(v)}"

    def text(self, size: int, choices: list) -> str:
        if choices and self.rng.random() < 0.85:
            return self.rng.choice(choices)
        return self.rng.choice(["X", "Z", "?", "N", "1"])[:size]

    def provider(self, interp: Interpreter):
        def provide(name, spec):
            line = interp._current_line
            dom = self.domains.get(line)
            if dom is None:
                return self.numeric(spec, []) if isinstance(spec, Num) else self.text(1, [])
            if dom[0] == "num":
                return self.numeric(dom[1], dom[2])
            return self.text(dom[1], dom[2])
        return provide


class TracingInterpreter(Interpreter):
    """Interpreter that tells the input provider which ACCEPT statement is asking."""

    _current_line = None

    def exec(self, s):
        if isinstance(s, m.Accept):
            self._current_line = s.line
        return super().exec(s)


def run_legacy(program: m.Program, inputs: list[str]) -> tuple[list[str], set]:
    it = TracingInterpreter(program, inputs)
    try:
        out = it.run()
    except CobolRuntimeError as exc:
        out = it.output + [f"*** ABEND: {type(exc).__name__}"]
    return out, it.branches


def generate(program: m.Program, n_cases: int = 40, candidates: int = 400, seed: int = 7) -> TestSuite:
    rng = random.Random(seed)
    sampler = InputSampler(program, rng)
    total = all_branches(program)
    covered: set = set()
    paragraphs: set = set()
    kept: list[TestCase] = []
    pool: list[TestCase] = []
    seen_inputs = set()
    overflow_examples: dict = {}
    loop_examples: list = []
    for _ in range(candidates):
        it = TracingInterpreter(program, provider=None)
        it.provider = sampler.provider(it)
        try:
            out = it.run()
        except StepLimit:
            if len(loop_examples) < 3:
                loop_examples.append((it.line, list(it.consumed)))
            continue  # a hang is a finding, not a usable equivalence test
        except CobolRuntimeError as exc:
            out = it.output + [f"*** ABEND: {type(exc).__name__}"]
        for fld, line in it.overflows:
            overflow_examples.setdefault((fld, line), list(it.consumed))
        key = tuple(it.consumed)
        if key in seen_inputs:
            continue
        seen_inputs.add(key)
        case = TestCase(list(it.consumed), out, sorted(it.branches))
        new = it.branches - covered
        if new:
            case.note = "covers " + ", ".join(sorted(new))
            kept.append(case)
            covered |= it.branches
            paragraphs |= it.paragraphs_run
        else:
            pool.append(case)
    rng.shuffle(pool)
    for case in pool[: max(n_cases - len(kept), 0)]:
        case.note = "random"
        kept.append(case)
    findings = []
    for (fld, line), example in sorted(overflow_examples.items(), key=lambda kv: kv[0][1]):
        item = program.items[fld]
        findings.append({"kind": "silent_truncation", "field": fld, "pic": item.pic, "line": line,
                         "example_inputs": example,
                         "detail": f"{fld} (PIC {item.pic}) silently loses digits or sign at line {line}; "
                                   "COBOL truncates without error unless ON SIZE ERROR is coded."})
    for line, example in loop_examples[:1]:
        findings.append({"kind": "infinite_loop", "field": None, "pic": None, "line": line,
                         "example_inputs": example,
                         "detail": f"The program never terminates for some inputs (loop near line {line}), "
                                   "typically a loop counter whose PIC is too small wraps around to zero."})
    return TestSuite(program.program_id, kept, round(len(covered) / len(total), 4) if total else 1.0,
                     len(covered), len(total), sorted(paragraphs), findings)

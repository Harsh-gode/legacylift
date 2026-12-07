"""Reference interpreter: runs a parsed COBOL program with COBOL decimal semantics.

It is the "legacy system" in the equivalence tests whenever GnuCOBOL is not installed
(CI cross-checks it against GnuCOBOL). It also records which branches each run took,
which gives the test generator a branch-coverage metric.
"""

from __future__ import annotations

from decimal import Decimal, DivisionByZero, InvalidOperation

from ..runtime import Alnum, Num, numval
from ..runtime import StopRun as Stop
from . import model as m


class CobolRuntimeError(Exception):
    pass


class StepLimit(CobolRuntimeError):
    pass


class Interpreter:
    def __init__(self, program: m.Program, inputs=None, provider=None, max_steps: int = 200_000):
        """inputs: list of input lines, or provider(field_name, spec) -> str to generate them on demand."""
        self.p = program
        self.inputs = list(inputs or [])
        self.provider = provider
        self.consumed: list[str] = []
        self.output: list[str] = []
        self.values: dict[str, object] = {}
        self.branches: set[str] = set()
        self.paragraphs_run: set[str] = set()
        self.steps = 0
        self.max_steps = max_steps
        self.line = 0
        self.overflows: set[tuple[str, int]] = set()  # (field, line) where COBOL silently dropped digits
        for name, item in program.fields.items():
            spec = item.spec
            self.values[name] = spec.fit(item.value) if item.value is not None else spec.initial()

    # ---------------------------------------------------------------- run
    def run(self) -> list[str]:
        try:
            for para in self.p.paragraphs:  # fall through paragraphs in order
                self.exec_para(para)
        except Stop:
            pass
        return self.output

    def exec_para(self, para: m.Paragraph):
        self.paragraphs_run.add(para.name)
        self.block(para.body)

    def block(self, stmts):
        for s in stmts:
            self.exec(s)

    def exec(self, s):
        self.steps += 1
        self.line = s.line
        if self.steps > self.max_steps:
            raise StepLimit(f"more than {self.max_steps} steps - possible infinite loop")
        if isinstance(s, m.Move):
            for t in s.targets:
                self.store(t, self.eval(s.source))
        elif isinstance(s, m.Compute):
            value = self.eval(s.expr)
            for name, rounded in s.targets:
                self.store(name, value, rounded)
        elif isinstance(s, m.If):
            taken = self.cond(s.cond)
            self.branches.add(f"{s.line}:{'then' if taken else 'else'}")
            self.block(s.then if taken else s.orelse)
        elif isinstance(s, m.Evaluate):
            self.evaluate(s)
        elif isinstance(s, m.Perform):
            self.perform(s)
        elif isinstance(s, m.Display):
            self.output.append("".join(self.text(i) for i in s.items))
        elif isinstance(s, m.Accept):
            self.store(s.target, self.read(s.target), accept=True)
        elif isinstance(s, m.StopRun):
            raise Stop()
        elif isinstance(s, m.Continue):
            pass
        else:
            raise CobolRuntimeError(f"cannot execute {type(s).__name__}")

    def evaluate(self, s: m.Evaluate):
        subject = None if s.subject is None else self.eval(s.subject)
        for i, w in enumerate(s.whens):
            for c in w.conds:
                if self.when_matches(subject, c):
                    self.branches.add(f"{s.line}:when{i}")
                    self.block(w.body)
                    return
        self.branches.add(f"{s.line}:other")
        if s.other:
            self.block(s.other)

    def when_matches(self, subject, c) -> bool:
        if subject is None:
            return self.cond(c)
        if isinstance(c, tuple):
            return self.compare(">=", subject, self.eval(c[0])) and self.compare("<=", subject, self.eval(c[1]))
        return self.compare("=", subject, self.eval(c))

    def perform(self, s: m.Perform):
        def body():
            if s.para:
                para = self.p.para_map.get(s.para)
                if para is None:
                    raise CobolRuntimeError(f"PERFORM of unknown paragraph {s.para}")
                self.exec_para(para)
            else:
                self.block(s.body)

        if s.varying:
            var, frm, by = s.varying
            self.store(var, self.eval(frm))
            while not self.cond(s.until):
                self.steps += 1
                if self.steps > self.max_steps:
                    raise StepLimit("loop did not terminate")
                body()
                self.store(var, self.values[var] + self.eval(by))
        elif s.times is not None:
            n = int(self.eval(s.times))
            for _ in range(max(n, 0)):
                body()
        elif s.until is not None:
            while not self.cond(s.until):  # COBOL default: test before
                self.steps += 1
                if self.steps > self.max_steps:
                    raise StepLimit("loop did not terminate")
                body()
        else:
            body()

    # ---------------------------------------------------------------- data
    def spec(self, name: str):
        item = self.p.items.get(name)
        if item is None or item.spec is None:
            raise CobolRuntimeError(f"unknown elementary field {name}")
        return item.spec

    def store(self, name: str, value, rounded: bool = False, accept: bool = False):
        spec = self.spec(name)
        if isinstance(spec, (Num,)) and isinstance(value, str):
            value = numval(value)  # ACCEPT into a numeric field
        if not isinstance(spec, Alnum) and isinstance(value, str) and not accept:
            raise CobolRuntimeError(f"cannot move text to numeric field {name}")
        if isinstance(value, Decimal) and not accept and hasattr(spec, "int_digits") and \
                abs(value) >= Decimal(10) ** spec.int_digits:
            self.overflows.add((name, self.line))
        if isinstance(spec, Num) and not spec.signed and isinstance(value, Decimal) and value < 0 and not accept:
            self.overflows.add((name, self.line))  # sign silently dropped
        self.values[name] = spec.fit(value, rounded)

    def read(self, name: str) -> str:
        if self.inputs:
            line = self.inputs.pop(0)
        elif self.provider is not None:
            line = self.provider(name, self.spec(name))
        else:
            line = ""  # end of input: COBOL leaves the field as spaces / zero
        self.consumed.append(line)
        return line

    def text(self, item) -> str:
        if isinstance(item, m.Lit):
            return item.text
        if isinstance(item, m.Var):
            return self.spec(item.name).display(self.values[item.name])
        return str(self.eval(item))

    # ---------------------------------------------------------------- expressions
    def eval(self, e):
        if isinstance(e, m.Lit):
            return e.value
        if isinstance(e, m.Var):
            if e.name in self.p.conditions:
                raise CobolRuntimeError(f"condition name {e.name} used as a value")
            return self.values[e.name]
        if isinstance(e, m.Neg):
            return -self.eval(e.operand)
        if isinstance(e, m.BinOp):
            a, b = self.eval(e.left), self.eval(e.right)
            try:
                if e.op == "+":
                    return a + b
                if e.op == "-":
                    return a - b
                if e.op == "*":
                    return a * b
                if e.op == "/":
                    return a / b
                if e.op == "**":
                    return a ** b
            except (DivisionByZero, InvalidOperation):
                raise CobolRuntimeError("division by zero (SIZE ERROR)") from None
        if isinstance(e, m.Func):
            args = [self.eval(a) for a in e.args]
            if e.name == "NUMVAL":
                return numval(args[0])
            if e.name == "MAX":
                return max(args)
            if e.name == "MIN":
                return min(args)
            if e.name == "ABS":
                return abs(args[0])
            if e.name == "INTEGER":
                return Decimal(int(args[0].to_integral_value(rounding="ROUND_FLOOR")))
            if e.name in ("MOD", "REM"):
                return args[0] % args[1]
        raise CobolRuntimeError(f"cannot evaluate {e!r}")

    def cond(self, c) -> bool:
        if isinstance(c, m.Compare):
            return self.compare(c.op, self.eval(c.left), self.eval(c.right))
        if isinstance(c, m.And):
            return self.cond(c.left) and self.cond(c.right)
        if isinstance(c, m.Or):
            return self.cond(c.left) or self.cond(c.right)
        if isinstance(c, m.Not):
            return not self.cond(c.operand)
        if isinstance(c, m.CondName):
            parent, values = self.p.conditions[c.name]
            v = self.values[parent]
            for val in values:
                if isinstance(val, tuple):
                    if self.compare(">=", v, val[0]) and self.compare("<=", v, val[1]):
                        return True
                elif self.compare("=", v, val):
                    return True
            return False
        raise CobolRuntimeError(f"cannot evaluate condition {c!r}")

    @staticmethod
    def compare(op: str, a, b) -> bool:
        if isinstance(a, str) or isinstance(b, str):  # alphanumeric compare: pad with spaces
            a, b = str(a), str(b)
            width = max(len(a), len(b))
            a, b = a.ljust(width), b.ljust(width)
        return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]


def all_branches(program: m.Program) -> set[str]:
    """Every branch id the interpreter can record (for coverage %)."""
    out: set[str] = set()

    def walk(stmts):
        for s in stmts:
            if isinstance(s, m.If):
                out.update({f"{s.line}:then", f"{s.line}:else"})
                walk(s.then)
                walk(s.orelse)
            elif isinstance(s, m.Evaluate):
                out.update(f"{s.line}:when{i}" for i in range(len(s.whens)))
                out.add(f"{s.line}:other")
                for w in s.whens:
                    walk(w.body)
                walk(s.other or [])
            elif isinstance(s, m.Perform) and s.body:
                walk(s.body)

    for p in program.paragraphs:
        walk(p.body)
    return out


def run_program(program: m.Program, inputs: list[str]) -> list[str]:
    return Interpreter(program, inputs).run()

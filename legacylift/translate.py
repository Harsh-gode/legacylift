"""Deterministic COBOL -> Python translator.

Produces a standalone, readable Python module:
* every WORKING-STORAGE field becomes a typed attribute (Num / Alnum / Edited from the
  inlined runtime, which reproduces COBOL truncation and rounding exactly)
* 88-level condition names become boolean methods
* each paragraph becomes a method; PERFORM becomes a call or a while/for loop
* `run(inputs) -> outputs` mirrors the batch interface (ACCEPT lines in, DISPLAY lines out)

This is the safe baseline. The LLM migrator writes more idiomatic code, but whatever it
writes must pass the same equivalence tests, and this translation is the fallback.
"""

from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from .cobol import model as m
from .runtime import Alnum, Edited, Num

RUNTIME_SOURCE = (Path(__file__).parent / "runtime.py").read_text()


def py_name(name: str) -> str:
    return re.sub(r"\W", "_", name.lower().replace("-", "_"))


def const_name(name: str) -> str:
    return py_name(name).upper()


def runtime_block() -> str:
    """runtime.py without its module docstring, to inline into generated code."""
    src = RUNTIME_SOURCE
    if src.startswith('"""'):
        src = src[src.index('"""', 3) + 3:].lstrip("\n")
    return src


TEXT_CMP = """

def text_cmp(a, op, b):
    a, b = str(a), str(b)
    w = max(len(a), len(b))
    a, b = a.ljust(w), b.ljust(w)
    return {'==': a == b, '!=': a != b, '<': a < b, '>': a > b, '<=': a <= b, '>=': a >= b}[op]
"""


def prelude() -> str:
    """COBOL runtime helpers placed at the top of every migrated module (also prepended to LLM-written code)."""
    return runtime_block().rstrip() + "\n" + TEXT_CMP


class Translator:
    def __init__(self, program: m.Program):
        self.p = program
        self.lines: list[str] = []
        self.ind = 0
        self.tmp = 0

    def emit(self, text: str = ""):
        self.lines.append(("    " * self.ind + text) if text else "")

    # ---------------------------------------------------------------- types
    def spec_of(self, name):
        return self.p.items[name].spec

    def is_text(self, e) -> bool:
        if isinstance(e, m.Lit):
            return isinstance(e.value, str)
        if isinstance(e, m.Var):
            return isinstance(self.spec_of(e.name), (Alnum, Edited))
        return False

    # ---------------------------------------------------------------- expressions
    def expr(self, e) -> str:
        if isinstance(e, m.Lit):
            return repr(e.value) if isinstance(e.value, str) else f'D("{e.value}")'
        if isinstance(e, m.Var):
            return f"self.{py_name(e.name)}"
        if isinstance(e, m.Neg):
            return f"(-{self.expr(e.operand)})"
        if isinstance(e, m.BinOp):
            return f"({self.expr(e.left)} {e.op} {self.expr(e.right)})"
        if isinstance(e, m.Func):
            args = [self.expr(a) for a in e.args]
            if e.name == "NUMVAL":
                return f"numval({args[0]})"
            if e.name in ("MAX", "MIN"):
                return f"{e.name.lower()}({', '.join(args)})"
            if e.name == "ABS":
                return f"abs({args[0]})"
            if e.name == "INTEGER":
                return f"D(int({args[0]}.to_integral_value(rounding='ROUND_FLOOR')))"
            if e.name in ("MOD", "REM"):
                return f"({args[0]} % {args[1]})"
        raise ValueError(f"cannot translate {e!r}")

    def cond(self, c) -> str:
        if isinstance(c, m.Compare):
            pyop = {"=": "==", "<>": "!="}.get(c.op, c.op)
            if self.is_text(c.left) or self.is_text(c.right):
                return f"text_cmp({self.expr(c.left)}, {pyop!r}, {self.expr(c.right)})"
            return f"{self.expr(c.left)} {pyop} {self.expr(c.right)}"
        if isinstance(c, m.And):
            return f"({self.cond(c.left)} and {self.cond(c.right)})"
        if isinstance(c, m.Or):
            return f"({self.cond(c.left)} or {self.cond(c.right)})"
        if isinstance(c, m.Not):
            return f"not ({self.cond(c.operand)})"
        if isinstance(c, m.CondName):
            return f"self.{py_name(c.name)}()"
        raise ValueError(f"cannot translate condition {c!r}")

    # ---------------------------------------------------------------- statements
    def store(self, name: str, value_code: str, rounded: bool = False) -> str:
        r = ", rounded=True" if rounded else ""
        return f"self.{py_name(name)} = {const_name(name)}.fit({value_code}{r})"

    def block(self, stmts):
        if not stmts:
            self.emit("pass")
        for s in stmts:
            self.stmt(s)

    def stmt(self, s):
        self.emit(f"# line {s.line}") if isinstance(s, (m.If, m.Evaluate, m.Perform)) and s.line else None
        if isinstance(s, m.Move):
            for t in s.targets:
                self.emit(self.store(t, self.expr(s.source)))
        elif isinstance(s, m.Compute):
            if len(s.targets) == 1:
                name, rounded = s.targets[0]
                self.emit(self.store(name, self.expr(s.expr), rounded))
            else:
                self.tmp += 1
                tmp = f"_v{self.tmp}"
                self.emit(f"{tmp} = {self.expr(s.expr)}")
                for name, rounded in s.targets:
                    self.emit(self.store(name, tmp, rounded))
        elif isinstance(s, m.If):
            self.emit(f"if {self.cond(s.cond)}:")
            self.ind += 1
            self.block(s.then)
            self.ind -= 1
            if s.orelse:
                self.emit("else:")
                self.ind += 1
                self.block(s.orelse)
                self.ind -= 1
        elif isinstance(s, m.Evaluate):
            self.evaluate(s)
        elif isinstance(s, m.Perform):
            self.perform(s)
        elif isinstance(s, m.Display):
            parts = []
            for it in s.items:
                if isinstance(it, m.Lit):
                    parts.append(repr(it.text))
                elif isinstance(it, m.Var):
                    parts.append(f"{const_name(it.name)}.display(self.{py_name(it.name)})")
                else:
                    parts.append(f"str({self.expr(it)})")
            self.emit(f"self.output.append({' + '.join(parts) or repr('')})")
        elif isinstance(s, m.Accept):
            spec = self.spec_of(s.target)
            value = "numval(self.read())" if isinstance(spec, Num) else "self.read()"
            self.emit(self.store(s.target, value))
        elif isinstance(s, m.StopRun):
            self.emit("raise StopRun()")
        elif isinstance(s, m.Continue):
            self.emit("pass")
        else:
            raise ValueError(f"cannot translate {type(s).__name__}")

    def evaluate(self, s: m.Evaluate):
        subject = None
        if s.subject is not None:
            self.tmp += 1
            subject = f"_subject{self.tmp}"
            self.emit(f"{subject} = {self.expr(s.subject)}")
        first = True
        for w in s.whens:
            tests = []
            for c in w.conds:
                if subject is None:
                    tests.append(self.cond(c))
                elif isinstance(c, tuple):
                    tests.append(f"{self.expr(c[0])} <= {subject} <= {self.expr(c[1])}")
                elif self.is_text(c) or self.is_text(s.subject):
                    tests.append(f"text_cmp({subject}, '==', {self.expr(c)})")
                else:
                    tests.append(f"{subject} == {self.expr(c)}")
            self.emit(f"{'if' if first else 'elif'} {' or '.join(tests)}:")
            first = False
            self.ind += 1
            self.block(w.body)
            self.ind -= 1
        if s.other:
            if first:
                self.block(s.other)
            else:
                self.emit("else:")
                self.ind += 1
                self.block(s.other)
                self.ind -= 1

    def perform(self, s: m.Perform):
        def body():
            if s.para:
                self.emit(f"self.{para_method(s.para)}()")
            else:
                self.block(s.body)

        if s.varying:
            var, frm, by = s.varying
            self.emit(self.store(var, self.expr(frm)))
            self.emit(f"while not ({self.cond(s.until)}):")
            self.ind += 1
            body()
            self.emit(self.store(var, f"self.{py_name(var)} + {self.expr(by)}"))
            self.ind -= 1
        elif s.times is not None:
            self.emit(f"for _ in range(int({self.expr(s.times)})):")
            self.ind += 1
            body()
            self.ind -= 1
        elif s.until is not None:
            self.emit(f"while not ({self.cond(s.until)}):")
            self.ind += 1
            body()
            self.ind -= 1
        else:
            body()

    # ---------------------------------------------------------------- module
    def translate(self) -> str:
        p = self.p
        cls = "".join(w.capitalize() for w in re.split(r"[-_]", p.program_id))
        self.emit(f'"""{p.program_id} - migrated from COBOL by LegacyLift (deterministic translator).')
        self.emit("")
        self.emit("Behaviour is verified by equivalence tests against the original program:")
        self.emit("same input lines (ACCEPT) must give byte-identical output lines (DISPLAY).")
        self.emit('"""')
        self.emit()
        self.lines.extend(prelude().rstrip().splitlines())
        self.emit()
        self.emit()
        self.emit("# ---- WORKING-STORAGE layout (COBOL PICTURE -> exact Python type)")
        for name, item in p.fields.items():
            spec = item.spec
            if isinstance(spec, Num):
                ctor = f"Num({spec.int_digits}, {spec.scale}, {spec.signed})"
            elif isinstance(spec, Alnum):
                ctor = f"Alnum({spec.size})"
            else:
                ctor = f"Edited({spec.pattern!r})"
            self.emit(f"{const_name(name)} = {ctor}  # {name} PIC {item.pic}")
        self.emit()
        self.emit()
        self.emit(f"class {cls}:")
        self.ind = 1
        self.emit(f'"""COBOL program {p.program_id}."""')
        self.emit()
        self.emit("def __init__(self, inputs=()):")
        self.ind = 2
        self.emit("self._inputs = list(inputs)")
        self.emit("self.output = []")
        for name, item in p.fields.items():
            init = "initial()" if item.value is None else f"fit({_lit_code(item.value)})"
            self.emit(f"self.{py_name(name)} = {const_name(name)}.{init}")
        self.ind = 1
        self.emit()
        self.emit("def read(self):")
        self.emit("    return self._inputs.pop(0) if self._inputs else ''")
        for cname, (parent, values) in p.conditions.items():
            self.emit()
            self.emit(f"def {py_name(cname)}(self):")
            self.ind = 2
            v = f"self.{py_name(parent)}"
            tests = []
            for val in values:
                if isinstance(val, tuple):
                    tests.append(f"{_lit_code(val[0])} <= {v} <= {_lit_code(val[1])}")
                elif isinstance(val, str):
                    tests.append(f"text_cmp({v}, '==', {val!r})")
                else:
                    tests.append(f"{v} == {_lit_code(val)}")
            self.emit(f'"""88 {cname}: {parent} in {", ".join(str(x) for x in values)}"""')
            self.emit(f"return {' or '.join(tests) or 'False'}")
            self.ind = 1
        for para in p.paragraphs:
            self.emit()
            self.emit(f"def {para_method(para.name)}(self):")
            self.ind = 2
            self.emit(f'"""Paragraph {para.name} (lines {para.line}-{para.end_line})."""')
            self.block(para.body)
            self.ind = 1
        self.emit()
        self.emit("def run(self):")
        self.ind = 2
        self.emit("try:")
        for para in p.paragraphs:  # COBOL falls through paragraphs in order
            self.emit(f"    self.{para_method(para.name)}()")
        self.emit("except StopRun:")
        self.emit("    pass")
        self.emit("return self.output")
        self.ind = 0
        self.emit()
        self.emit()
        self.emit("def run(inputs: list[str]) -> list[str]:")
        self.emit(f'    """Run {p.program_id}: input lines in (ACCEPT order), output lines out (DISPLAY order)."""')
        self.emit(f"    return {cls}(inputs).run()")
        return "\n".join(self.lines) + "\n"


def para_method(name: str) -> str:
    return "p_" + py_name(name)


def _lit_code(v) -> str:
    if isinstance(v, Decimal):
        return f'D("{v}")'
    return repr(v)


def translate(program: m.Program) -> str:
    return Translator(program).translate()

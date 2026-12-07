"""Static analysis of a COBOL program: structure, data flow, metrics and business rules.

Everything here is deterministic and is the "fact base" the AI agents must stay
grounded in: the documenter may only describe rules that appear here, with their
line numbers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal

from .cobol import model as m
from .runtime import Alnum, Edited, Num


# ------------------------------------------------------------------ rendering
def render(e) -> str:
    """Expression / condition as readable COBOL-style text."""
    if isinstance(e, m.Lit):
        return f'"{e.value}"' if isinstance(e.value, str) else e.text
    if isinstance(e, m.Var):
        return e.name
    if isinstance(e, m.Neg):
        return f"-{render(e.operand)}"
    if isinstance(e, m.BinOp):
        return f"({render(e.left)} {e.op} {render(e.right)})" if e.op in "+-" else \
            f"{render(e.left)} {e.op} {render(e.right)}"
    if isinstance(e, m.Func):
        return f"FUNCTION {e.name}({', '.join(render(a) for a in e.args)})"
    if isinstance(e, m.Compare):
        return f"{render(e.left)} {e.op} {render(e.right)}"
    if isinstance(e, m.CondName):
        return e.name
    if isinstance(e, m.And):
        return f"{render(e.left)} AND {render(e.right)}"
    if isinstance(e, m.Or):
        return f"({render(e.left)} OR {render(e.right)})"
    if isinstance(e, m.Not):
        return f"NOT {render(e.operand)}"
    if isinstance(e, tuple):
        return f"{render(e[0])} THRU {render(e[1])}"
    return str(e)


def describe_pic(spec) -> str:
    if isinstance(spec, Num):
        return f"number, {spec.int_digits} digits" + (f" + {spec.scale} decimals" if spec.scale else "") + \
            (", signed" if spec.signed else "")
    if isinstance(spec, Alnum):
        return f"text, {spec.size} char{'s' if spec.size != 1 else ''}"
    if isinstance(spec, Edited):
        return f"print format {spec.pattern}"
    return "?"


# ------------------------------------------------------------------ walking
def walk(stmts, depth: int = 0):
    """Yield (stmt, depth) for every statement, including nested ones."""
    for s in stmts:
        yield s, depth
        if isinstance(s, m.If):
            yield from walk(s.then, depth + 1)
            yield from walk(s.orelse, depth + 1)
        elif isinstance(s, m.Evaluate):
            for w in s.whens:
                yield from walk(w.body, depth + 1)
            yield from walk(s.other or [], depth + 1)
        elif isinstance(s, m.Perform) and s.body:
            yield from walk(s.body, depth + 1)


def names_in(e) -> set[str]:
    if isinstance(e, m.Var):
        return {e.name}
    if isinstance(e, m.CondName):
        return {e.name}
    if isinstance(e, tuple):
        return set().union(*(names_in(x) for x in e))
    out = set()
    for attr in ("left", "right", "operand"):
        if hasattr(e, attr):
            out |= names_in(getattr(e, attr))
    if isinstance(e, m.Func):
        for a in e.args:
            out |= names_in(a)
    return out


def literals_in(e) -> list[Decimal]:
    if isinstance(e, m.Lit) and isinstance(e.value, Decimal):
        return [e.value]
    out = []
    for attr in ("left", "right", "operand"):
        if hasattr(e, attr):
            out += literals_in(getattr(e, attr))
    if isinstance(e, tuple):
        for x in e:
            out += literals_in(x)
    return out


# ------------------------------------------------------------------ analysis result
@dataclass
class Rule:
    kind: str  # decision | calculation | validation | constant
    paragraph: str
    line: int
    text: str
    fields: list = field(default_factory=list)


@dataclass
class Analysis:
    program_id: str
    loc: int
    statements: int
    paragraphs: list
    call_graph: dict  # paragraph -> [performed paragraphs]
    reads: dict  # paragraph -> fields read
    writes: dict  # paragraph -> fields written
    inputs: list  # [{line, field, meaning}]
    outputs: list  # DISPLAY lines
    fields: list
    condition_names: dict
    complexity: int
    max_nesting: int
    features: list
    rules: list
    risk: str

    def to_dict(self) -> dict:
        d = asdict(self)
        d["rules"] = [asdict(r) if not isinstance(r, dict) else r for r in self.rules]
        return d


def analyze(program: m.Program) -> Analysis:
    loc = sum(1 for ln in program.lines if len(ln) > 6 and ln[6:7] not in ("*", "/") and ln[7:].strip())
    call_graph, reads, writes = {}, {}, {}
    rules: list[Rule] = []
    complexity, max_depth, n_stmts = 1, 0, 0
    features: set[str] = set()
    inputs, outputs = [], []

    for para in program.paragraphs:
        calls, r, w = [], set(), set()
        stmts = list(walk(para.body))
        for i, (s, depth) in enumerate(stmts):
            n_stmts += 1
            max_depth = max(max_depth, depth)
            if isinstance(s, m.Move):
                r |= names_in(s.source)
                w |= set(s.targets)
            elif isinstance(s, m.Compute):
                r |= names_in(s.expr)
                w |= {t for t, _ in s.targets}
                if any(rd for _, rd in s.targets):
                    features.add("ROUNDED arithmetic")
                if not (isinstance(s.expr, m.Func) and s.expr.name == "NUMVAL"):
                    target = ", ".join(t for t, _ in s.targets)
                    rnd = " (rounded half-up)" if any(rd for _, rd in s.targets) else " (truncated)"
                    rules.append(Rule("calculation", para.name, s.line, f"{target} = {render(s.expr)}{rnd}",
                                      sorted(names_in(s.expr) | {t for t, _ in s.targets})))
                else:
                    features.add("FUNCTION NUMVAL")
            elif isinstance(s, m.If):
                complexity += 1 + _bool_ops(s.cond)
                r |= _cond_fields(program, s.cond)
                action = _summ(s.then)
                kind = "validation" if any(isinstance(x, m.StopRun) for x, _ in walk(s.then)) else "decision"
                text = f"IF {render(s.cond)} THEN {action}" + (f" ELSE {_summ(s.orelse)}" if s.orelse else "")
                rules.append(Rule(kind, para.name, s.line, text, sorted(_cond_fields(program, s.cond))))
            elif isinstance(s, m.Evaluate):
                features.add("EVALUATE")
                complexity += len(s.whens)
                subj = "TRUE" if s.subject is None else render(s.subject)
                if s.subject is not None:
                    r |= names_in(s.subject)
                parts = []
                for wh in s.whens:
                    complexity += sum(_bool_ops(c) for c in wh.conds if not isinstance(c, (tuple, m.Lit)))
                    for c in wh.conds:
                        r |= _cond_fields(program, c) if not isinstance(c, tuple) else names_in(c)
                    parts.append(f"WHEN {' / '.join(render(c) for c in wh.conds)} -> {_summ(wh.body)}")
                if s.other is not None:
                    parts.append(f"OTHER -> {_summ(s.other)}")
                rules.append(Rule("decision", para.name, s.line, f"EVALUATE {subj}: " + "; ".join(parts),
                                  sorted(r)))
            elif isinstance(s, m.Perform):
                if s.para:
                    calls.append(s.para)
                if s.varying or s.until is not None or s.times is not None:
                    complexity += 1
                    features.add("loops (PERFORM VARYING/UNTIL/TIMES)")
                    if s.until is not None:
                        r |= _cond_fields(program, s.until)
                    if s.varying:
                        w.add(s.varying[0])
            elif isinstance(s, m.Display):
                r |= set().union(*(names_in(x) for x in s.items)) if s.items else set()
                outputs.append({"line": s.line, "paragraph": para.name,
                                "items": [render(x) for x in s.items]})
            elif isinstance(s, m.Accept):
                w.add(s.target)
                meaning = s.target
                nxt = stmts[i + 1][0] if i + 1 < len(stmts) else None
                if isinstance(nxt, m.Compute) and isinstance(nxt.expr, m.Func) and nxt.expr.name == "NUMVAL" \
                        and names_in(nxt.expr) == {s.target}:
                    meaning = nxt.targets[0][0]
                spec = program.items[meaning].spec
                inputs.append({"line": s.line, "paragraph": para.name, "field": s.target, "meaning": meaning,
                               "type": describe_pic(spec),
                               "allowed": _allowed_values(program, meaning)})
            elif isinstance(s, m.StopRun):
                pass
        call_graph[para.name] = calls
        reads[para.name] = sorted(r)
        writes[para.name] = sorted(w)

    if program.conditions:
        features.add("88-level condition names")
    if any(isinstance(i.spec, Num) and i.spec.signed for i in program.fields.values()):
        features.add("signed decimals")
    if any(isinstance(i.spec, Edited) for i in program.fields.values()):
        features.add("edited print formats")
    fields = [{"name": n, "pic": i.pic, "type": describe_pic(i.spec),
               "initial": None if i.value is None else str(i.value),
               "line": i.line, "conditions": {k: [render(v) if isinstance(v, tuple) else str(v) for v in vals]
                                              for k, vals in i.conditions.items()}}
              for n, i in program.fields.items()]
    risk = "high" if complexity > 15 or max_depth > 3 else "medium" if complexity > 8 else "low"
    return Analysis(program.program_id, loc, n_stmts, [p.name for p in program.paragraphs], call_graph, reads, writes,
                    inputs, outputs, fields, {k: v[0] for k, v in program.conditions.items()}, complexity,
                    max_depth, sorted(features), rules, risk)


def _bool_ops(c) -> int:
    if isinstance(c, (m.And, m.Or)):
        return 1 + _bool_ops(c.left) + _bool_ops(c.right)
    if isinstance(c, m.Not):
        return _bool_ops(c.operand)
    return 0


def _cond_fields(program, c) -> set:
    out = set()
    for n in names_in(c):
        out.add(program.conditions[n][0] if n in program.conditions else n)
    return out


def _allowed_values(program, name) -> list:
    item = program.items.get(name)
    vals = []
    for cond_vals in (item.conditions.values() if item else []):
        for v in cond_vals:
            vals.append(render(v) if isinstance(v, tuple) else str(v))
    return sorted(set(vals))


def _summ(stmts) -> str:
    parts = []
    for s in stmts:
        if isinstance(s, m.Move):
            parts.append(f"MOVE {render(s.source)} TO {', '.join(s.targets)}")
        elif isinstance(s, m.Compute):
            parts.append(f"{s.verb} -> {', '.join(t for t, _ in s.targets)} = {render(s.expr)}")
        elif isinstance(s, m.Display):
            parts.append("DISPLAY " + " ".join(render(x) for x in s.items))
        elif isinstance(s, m.StopRun):
            parts.append("STOP RUN")
        elif isinstance(s, m.Perform):
            parts.append(f"PERFORM {s.para}" if s.para else "PERFORM (inline loop)")
        elif isinstance(s, m.If):
            parts.append(f"IF {render(s.cond)} ...")
        elif isinstance(s, m.Evaluate):
            parts.append("EVALUATE ...")
        elif isinstance(s, m.Continue):
            parts.append("no action")
    return "; ".join(parts) or "no action"

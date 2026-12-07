"""Parser for a practical COBOL subset (fixed format, as written on mainframes).

Supported
  DATA:      01/05/.. levels, PIC 9/S/V/X/edited, VALUE, 88-level condition names (VALUE a b / a THRU b)
  PROCEDURE: MOVE, COMPUTE [ROUNDED], ADD/SUBTRACT/MULTIPLY/DIVIDE [GIVING] [ROUNDED], IF/ELSE/END-IF,
             EVALUATE TRUE / EVALUATE x (WHEN, THRU, OTHER), PERFORM para [n TIMES | UNTIL],
             inline PERFORM [VARYING .. FROM .. BY ..] UNTIL .. END-PERFORM, DISPLAY, ACCEPT,
             STOP RUN / GOBACK, CONTINUE, FUNCTION NUMVAL/MAX/MIN/ABS
  Not supported (reported as an error): GO TO, file I/O, COPY, REDEFINES, OCCURS, PERFORM THRU.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from . import model as m


class CobolSyntaxError(Exception):
    def __init__(self, msg: str, line: int | None = None):
        super().__init__(f"line {line}: {msg}" if line else msg)
        self.line = line


@dataclass
class Tok:
    text: str
    kind: str  # word, num, str, op, dot
    line: int
    col: int

    @property
    def up(self) -> str:
        return self.text.upper()


TOKEN_RE = re.compile(r"""
    (?P<str>"[^"]*"|'[^']*')
  | (?P<word>(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9][A-Za-z0-9-]*[A-Za-z0-9]|[A-Za-z])
  | (?P<num>\d+\.\d+|\d+)
  | (?P<op><=|>=|\*\*|[()+\-*/=<>])
  | (?P<dot>\.(?=\s|$))
  | (?P<sep>,|;)
""", re.X)

UNSUPPORTED = {"GO", "OPEN", "READ", "WRITE", "COPY", "REDEFINES", "OCCURS", "CALL", "STRING", "UNSTRING",
               "INSPECT", "THRU-PERFORM"}
FIGURATIVE = {"ZERO": "0", "ZEROS": "0", "ZEROES": "0", "SPACE": " ", "SPACES": " "}


def source_lines(source: str) -> list[tuple[int, str]]:
    """(line number, columns 8-72) for each non-comment line; column positions are preserved."""
    out = []
    for no, raw in enumerate(source.splitlines(), start=1):
        raw = raw.rstrip("\n")
        if len(raw) < 7:
            continue
        if raw[6] in "*/":
            continue
        out.append((no, " " * 7 + raw[7:72]))
    return out


def tokenize(lines: list[tuple[int, str]]) -> list[Tok]:
    toks = []
    for no, text in lines:
        pos = 0
        while pos < len(text):
            if text[pos].isspace():
                pos += 1
                continue
            mt = TOKEN_RE.match(text, pos)
            if not mt:
                raise CobolSyntaxError(f"unexpected character {text[pos]!r}", no)
            kind = mt.lastgroup
            if kind != "sep":
                val = mt.group()
                toks.append(Tok(val[1:-1] if kind == "str" else val, kind, no, pos + 1))
            pos = mt.end()
    return toks


class Parser:
    def __init__(self, source: str):
        self.source = source
        lines = source_lines(source)
        self.all_lines = source.splitlines()
        upper = [(n, t.upper()) for n, t in lines]
        proc = next((i for i, (_, t) in enumerate(upper) if "PROCEDURE DIVISION" in t), None)
        ws = next((i for i, (_, t) in enumerate(upper) if "WORKING-STORAGE SECTION" in t), None)
        pid = next((t for _, t in upper if "PROGRAM-ID" in t), None)
        if proc is None:
            raise CobolSyntaxError("no PROCEDURE DIVISION")
        self.program_id = re.search(r"PROGRAM-ID\.\s*([A-Z0-9-]+)", pid).group(1) if pid else "UNNAMED"
        self.data_lines = lines[ws + 1:proc] if ws is not None else []
        self.proc_toks = tokenize(lines[proc + 1:])
        self.pos = 0
        self.toks: list[Tok] = []

    # ---------------------------------------------------------------- helpers
    def peek(self, k: int = 0) -> Tok | None:
        i = self.pos + k
        return self.toks[i] if i < len(self.toks) else None

    def at(self, *words: str) -> bool:
        t = self.peek()
        return t is not None and t.kind in ("word", "op", "dot") and t.up in words

    def next(self) -> Tok:
        t = self.peek()
        if t is None:
            raise CobolSyntaxError("unexpected end of program")
        self.pos += 1
        return t

    def expect(self, *words: str) -> Tok:
        t = self.next()
        if t.up not in words:
            raise CobolSyntaxError(f"expected {' or '.join(words)}, found {t.text!r}", t.line)
        return t

    def accept(self, *words: str) -> bool:
        if self.at(*words):
            self.pos += 1
            return True
        return False

    # ---------------------------------------------------------------- data division
    def parse_data(self) -> tuple[dict, dict]:
        """WORKING-STORAGE entries, parsed sentence by sentence (PIC strings like -ZZ,ZZ9.99 contain
        dots and commas, so the data division is not run through the procedure tokenizer)."""
        items: dict[str, m.DataItem] = {}
        conditions: dict[str, tuple] = {}
        stack: list[m.DataItem] = []
        last_elementary: m.DataItem | None = None
        for line, sentence in self.data_sentences():
            mt = re.match(r"\s*(\d+)\s+([A-Za-z0-9-]+)(.*)$", sentence, re.S)
            if not mt:
                raise CobolSyntaxError(f"cannot parse data entry {sentence.strip()!r}", line)
            level, name, rest = int(mt.group(1)), mt.group(2).upper(), mt.group(3)
            for word in ("REDEFINES", "OCCURS", "COMP", "COMP-3", "USAGE"):
                if re.search(rf"\b{word}\b", rest, re.I):
                    raise CobolSyntaxError(f"{word} is not supported by LegacyLift yet", line)
            pic_m = re.search(r"\bPIC(?:TURE)?\s+(?:IS\s+)?(\S+)", rest, re.I)
            val_m = re.search(r"\bVALUES?\s+(?:IS\s+|ARE\s+)?(.*)$", rest, re.I | re.S)
            values = self.value_list(val_m.group(1), line) if val_m else []
            if level == 88:
                if last_elementary is None:
                    raise CobolSyntaxError("88-level without a parent field", line)
                last_elementary.conditions[name] = values
                conditions[name] = (last_elementary.name, values)
                continue
            while stack and stack[-1].level >= level:
                stack.pop()
            pic = pic_m.group(1) if pic_m else None
            item = m.DataItem(level, name, pic, values[0] if values else None, line,
                              parent=stack[-1].name if stack else None)
            if pic:
                try:
                    item.spec = m.parse_pic(pic)
                except ValueError as exc:
                    raise CobolSyntaxError(str(exc), line) from None
                last_elementary = item
            items[name] = item
            stack.append(item)
        return items, conditions

    def data_sentences(self):
        buf, start = "", None
        for no, text in self.data_lines:
            for piece in re.split(r"(\.(?=\s|$))", text):
                if piece == ".":
                    if buf.strip():
                        yield start, buf
                    buf, start = "", None
                else:
                    if piece.strip() and start is None:
                        start = no
                    buf += piece + " "
        if buf.strip():
            raise CobolSyntaxError("data entry not terminated by a period", start)

    @staticmethod
    def value_list(text: str, line: int) -> list:
        out, toks = [], re.findall(r'"[^"]*"|\'[^\']*\'|-?\d+(?:\.\d+)?|[A-Za-z-]+', text)
        i = 0
        def lit(t):
            if t[0] in "\"'":
                return t[1:-1]
            if t.upper() in FIGURATIVE:
                return Decimal(0) if FIGURATIVE[t.upper()] == "0" else " "
            try:
                return Decimal(t)
            except Exception:
                raise CobolSyntaxError(f"bad literal {t!r}", line) from None
        while i < len(toks):
            if toks[i].upper() in ("IS", "ARE"):
                i += 1
                continue
            v = lit(toks[i])
            if i + 2 < len(toks) and toks[i + 1].upper() in ("THRU", "THROUGH"):
                out.append((v, lit(toks[i + 2])))
                i += 3
            else:
                out.append(v)
                i += 1
        return out

    def literal(self):
        t = self.next()
        if t.kind == "str":
            return t.text
        if t.kind == "num":
            return Decimal(t.text)
        if t.kind == "op" and t.text == "-" and self.peek().kind == "num":
            return -Decimal(self.next().text)
        if t.up in FIGURATIVE:
            return Decimal(0) if FIGURATIVE[t.up] == "0" else " "
        raise CobolSyntaxError(f"expected a literal, found {t.text!r}", t.line)

    # ---------------------------------------------------------------- procedure division
    def parse_procedure(self) -> list[m.Paragraph]:
        self.toks, self.pos = self.proc_toks, 0
        paras: list[m.Paragraph] = []
        while self.peek():
            t = self.peek()
            nxt = self.peek(1)
            if t.kind == "word" and t.col <= 11 and nxt is not None and nxt.kind == "dot":
                self.pos += 2
                paras.append(m.Paragraph(t.up, [], t.line))
                continue
            if not paras:
                paras.append(m.Paragraph("MAIN", [], t.line))
            paras[-1].body.extend(self.statements(stop=()))
            self.accept(".")
        for i, p in enumerate(paras):
            p.end_line = (paras[i + 1].line - 1) if i + 1 < len(paras) else len(self.all_lines)
        return paras

    def statements(self, stop: tuple) -> list:
        out = []
        while self.peek() and not self.at(".", *stop):
            t = self.peek()
            if t.kind == "word" and t.col <= 11 and self.peek(1) and self.peek(1).kind == "dot":
                break  # next paragraph
            st = self.statement()
            out.extend(st) if isinstance(st, list) else out.append(st)
        return out

    def statement(self):
        t = self.next()
        verb, line = t.up, t.line
        if verb == "MOVE":
            src = self.operand()
            self.expect("TO")
            return m.Move(line, src, self.names())
        if verb == "COMPUTE":
            targets = self.targets()
            self.expect("=", "EQUAL")
            return m.Compute(line, targets, self.expr())
        if verb == "ADD":
            vals = self.operands_until("TO", "GIVING")
            if self.accept("GIVING"):
                return m.Compute(line, self.targets(), self.sum(vals), "ADD")
            self.expect("TO")
            first = self.operand()
            if self.accept("GIVING"):
                return m.Compute(line, self.targets(), self.sum(vals + [first]), "ADD")
            targets = [(first.name, self.accept("ROUNDED"))] + self.targets(optional=True)
            return self.multi(line, targets, lambda v: self.sum([v] + vals), "ADD")
        if verb == "SUBTRACT":
            vals = self.operands_until("FROM")
            self.expect("FROM")
            first = self.operand()
            if self.accept("GIVING"):
                return m.Compute(line, self.targets(), m.BinOp("-", first, self.sum(vals)), "SUBTRACT")
            targets = [(first.name, self.accept("ROUNDED"))] + self.targets(optional=True)
            return self.multi(line, targets, lambda v: m.BinOp("-", v, self.sum(vals)), "SUBTRACT")
        if verb == "MULTIPLY":
            a = self.operand()
            self.expect("BY")
            b = self.operand()
            if self.accept("GIVING"):
                return m.Compute(line, self.targets(), m.BinOp("*", a, b), "MULTIPLY")
            rounded = self.accept("ROUNDED")
            return m.Compute(line, [(b.name, rounded)], m.BinOp("*", b, a), "MULTIPLY")
        if verb == "DIVIDE":
            a = self.operand()
            if self.accept("INTO"):
                b = self.operand()
                if self.accept("GIVING"):
                    return m.Compute(line, self.targets(), m.BinOp("/", b, a), "DIVIDE")
                rounded = self.accept("ROUNDED")
                return m.Compute(line, [(b.name, rounded)], m.BinOp("/", b, a), "DIVIDE")
            self.expect("BY")
            b = self.operand()
            self.expect("GIVING")
            return m.Compute(line, self.targets(), m.BinOp("/", a, b), "DIVIDE")
        if verb == "IF":
            cond = self.condition()
            self.accept("THEN")
            then = self.statements(stop=("ELSE", "END-IF"))
            orelse = []
            if self.accept("ELSE"):
                orelse = self.statements(stop=("END-IF",))
            self.accept("END-IF")
            return m.If(line, cond, then, orelse)
        if verb == "EVALUATE":
            subject = None if self.accept("TRUE") else self.operand()
            whens, other, pending = [], None, []
            while self.at("WHEN"):
                wline = self.next().line
                if self.accept("OTHER"):
                    other = self.statements(stop=("WHEN", "END-EVALUATE"))
                    continue
                pending.append(self.when_item(subject))
                body = self.statements(stop=("WHEN", "END-EVALUATE"))
                if not body and self.at("WHEN"):
                    continue  # stacked WHENs share the next body
                whens.append(m.When(pending, body, wline))
                pending = []
            self.expect("END-EVALUATE")
            return m.Evaluate(line, subject, whens, other)
        if verb == "PERFORM":
            return self.perform(line)
        if verb == "DISPLAY":
            items = []
            while self.peek() and self.peek().kind in ("str", "num", "word") and not self.is_verb(self.peek()) \
                    and not self.at("END-IF", "ELSE", "WHEN", "END-EVALUATE", "END-PERFORM"):
                items.append(self.operand())
            return m.Display(line, items)
        if verb == "ACCEPT":
            return m.Accept(line, self.next().up)
        if verb == "STOP":
            self.expect("RUN")
            return m.StopRun(line)
        if verb == "GOBACK":
            return m.StopRun(line)
        if verb == "CONTINUE":
            return m.Continue(line)
        if verb in UNSUPPORTED:
            raise CobolSyntaxError(f"{verb} is not supported by LegacyLift yet", line)
        raise CobolSyntaxError(f"unknown statement {t.text!r}", line)

    def when_item(self, subject):
        if subject is None:
            return self.condition()
        lo = self.operand()
        if self.accept("THRU", "THROUGH"):
            return (lo, self.operand())
        return lo

    def perform(self, line):
        if self.peek().kind == "word" and not self.at("UNTIL", "VARYING", "WITH", "TEST") and \
                not self.is_verb(self.peek()):
            para = self.next().up
            if self.at("THRU", "THROUGH"):
                raise CobolSyntaxError("PERFORM THRU is not supported", line)
            if self.peek() and self.peek().kind in ("num", "word") and self.peek(1) and self.peek(1).up == "TIMES":
                times = self.operand()
                self.next()
                return m.Perform(line, para, None, times=times)
            if self.accept("UNTIL"):
                return m.Perform(line, para, None, until=self.condition())
            return m.Perform(line, para, None)
        varying = None
        times = None
        until = None
        if self.accept("VARYING"):
            var = self.next().up
            self.expect("FROM")
            frm = self.operand()
            self.expect("BY")
            by = self.operand()
            varying = (var, frm, by)
        elif self.peek().kind in ("num",) and self.peek(1) and self.peek(1).up == "TIMES":
            times = self.operand()
            self.next()
        if self.accept("UNTIL"):
            until = self.condition()
        body = self.statements(stop=("END-PERFORM",))
        self.expect("END-PERFORM")
        return m.Perform(line, None, body, times=times, until=until, varying=varying)

    VERBS = {"MOVE", "COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "IF", "EVALUATE", "PERFORM", "DISPLAY",
             "ACCEPT", "STOP", "GOBACK", "CONTINUE"} | UNSUPPORTED

    def is_verb(self, t: Tok) -> bool:
        return t.kind == "word" and t.up in self.VERBS

    def names(self) -> list:
        out = [self.next().up]
        while self.peek() and self.peek().kind == "word" and not self.is_verb(self.peek()) and \
                not self.at("END-IF", "ELSE", "WHEN", "END-EVALUATE", "END-PERFORM"):
            out.append(self.next().up)
        return out

    def targets(self, optional: bool = False) -> list:
        out = []
        while self.peek() and self.peek().kind == "word" and not self.is_verb(self.peek()) and \
                not self.at("END-IF", "ELSE", "WHEN", "END-EVALUATE", "END-PERFORM", "ROUNDED", "EQUAL"):
            name = self.next().up
            out.append((name, self.accept("ROUNDED")))
        if not out and not optional:
            raise CobolSyntaxError("expected a target field", self.peek().line if self.peek() else None)
        return out

    def operands_until(self, *words) -> list:
        vals = []
        while not self.at(*words):
            vals.append(self.operand())
        return vals

    @staticmethod
    def sum(vals: list):
        expr = vals[0]
        for v in vals[1:]:
            expr = m.BinOp("+", expr, v)
        return expr

    @staticmethod
    def multi(line, targets, make, verb):
        if len(targets) == 1:
            name, rounded = targets[0]
            return m.Compute(line, [(name, rounded)], make(m.Var(name)), verb)
        # ADD a TO b c -> one compute per target (each target gets its own value)
        return [m.Compute(line, [t], make(m.Var(t[0])), verb) for t in targets]

    # ---------------------------------------------------------------- expressions
    def operand(self):
        t = self.next()
        if t.kind == "str":
            return m.Lit(t.text, t.text)
        if t.kind == "num":
            return m.Lit(Decimal(t.text), t.text)
        if t.kind == "op" and t.text in "+-" and self.peek() and self.peek().kind == "num":
            n = self.next()
            return m.Lit(Decimal(t.text + n.text), t.text + n.text)
        if t.kind == "word":
            if t.up in FIGURATIVE:
                v = FIGURATIVE[t.up]
                return m.Lit(Decimal(0), "0") if v == "0" else m.Lit(" ", " ")
            if t.up == "FUNCTION":
                return self.function()
            return m.Var(t.up)
        raise CobolSyntaxError(f"expected a value, found {t.text!r}", t.line)

    def function(self):
        name = self.next().up
        if name not in ("NUMVAL", "MAX", "MIN", "ABS", "INTEGER", "MOD", "REM"):
            raise CobolSyntaxError(f"FUNCTION {name} is not supported", self.peek().line if self.peek() else None)
        self.expect("(")
        args = [self.expr()]
        while not self.at(")"):
            args.append(self.expr())
        self.expect(")")
        return m.Func(name, args)

    def expr(self):
        left = self.term()
        while self.at("+", "-"):
            op = self.next().text
            left = m.BinOp(op, left, self.term())
        return left

    def term(self):
        left = self.factor()
        while self.at("*", "/"):
            op = self.next().text
            left = m.BinOp(op, left, self.factor())
        return left

    def factor(self):
        base = self.unary()
        if self.at("**"):
            self.next()
            return m.BinOp("**", base, self.factor())
        return base

    def unary(self):
        if self.at("-"):
            self.next()
            return m.Neg(self.unary())
        if self.at("+"):
            self.next()
            return self.unary()
        if self.at("("):
            self.next()
            e = self.expr()
            self.expect(")")
            return e
        return self.operand()

    # ---------------------------------------------------------------- conditions
    def condition(self):
        left = self.cond_and()
        while self.accept("OR"):
            left = m.Or(left, self.cond_and())
        return left

    def cond_and(self):
        left = self.cond_not()
        while self.accept("AND"):
            left = m.And(left, self.cond_not())
        return left

    def cond_not(self):
        if self.accept("NOT"):
            return m.Not(self.cond_not())
        return self.cond_atom()

    def cond_atom(self):
        if self.at("("):
            save = self.pos
            self.next()
            try:
                c = self.condition()
                self.expect(")")
                return c
            except CobolSyntaxError:
                self.pos = save  # it was an arithmetic parenthesis: (A + B) > C
        t = self.peek()
        if t.kind == "word" and self._is_condition_name(t.up) and not self._followed_by_relation():
            self.next()
            return m.CondName(t.up)
        left = self.expr()
        op = self.relation()
        return m.Compare(op, left, self.expr())

    _cond_names: set = set()

    def _is_condition_name(self, name: str) -> bool:
        return name in self._cond_names

    def _followed_by_relation(self) -> bool:
        n = self.peek(1)
        return n is not None and (n.up in ("=", "<", ">", "<=", ">=", "IS", "GREATER", "LESS", "EQUAL", "NOT"))

    def relation(self) -> str:
        self.accept("IS")
        neg = self.accept("NOT")
        t = self.next()
        u = t.up
        if u in ("=", "<", ">", "<=", ">="):
            op = u
        elif u == "EQUAL":
            self.accept("TO")
            op = "="
        elif u in ("GREATER", "LESS"):
            self.accept("THAN")
            op = ">" if u == "GREATER" else "<"
            if self.accept("OR"):
                self.expect("EQUAL")
                self.accept("TO")
                op += "="
        else:
            raise CobolSyntaxError(f"expected a comparison, found {t.text!r}", t.line)
        if neg:
            op = {"=": "<>", "<": ">=", ">": "<=", "<=": ">", ">=": "<"}[op]
        return op


def parse(source: str) -> m.Program:
    p = Parser(source)
    items, conditions = p.parse_data()
    p._cond_names = set(conditions)
    paragraphs = p.parse_procedure()
    if not paragraphs:
        raise CobolSyntaxError("PROCEDURE DIVISION is empty")
    return m.Program(p.program_id, items, conditions, paragraphs, source, source.splitlines())

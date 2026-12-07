"""Abstract syntax tree for the supported COBOL subset."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from ..runtime import Alnum, Edited, Num


# ------------------------------------------------------------------ PICTURE clauses
def expand_pic(pic: str) -> str:
    """9(5)V99 -> 99999V99"""
    return re.sub(r"(.)\((\d+)\)", lambda m: m.group(1) * int(m.group(2)), pic.upper())


def parse_pic(pic: str):
    p = expand_pic(pic)
    if set(p) <= set("X"):
        return Alnum(len(p))
    if set(p) <= set("S9V"):
        signed = p.startswith("S")
        p = p.lstrip("S")
        int_part, _, frac = p.partition("V")
        return Num(len(int_part), len(frac), signed)
    if set(p) <= set("9Z.,-"):
        return Edited(p)
    raise ValueError(f"unsupported PIC {pic}")


# ------------------------------------------------------------------ data division
@dataclass
class DataItem:
    level: int
    name: str
    pic: str | None
    value: object | None
    line: int
    spec: object | None = None
    parent: str | None = None
    conditions: dict = field(default_factory=dict)  # 88-level name -> list of values / (lo, hi)


# ------------------------------------------------------------------ expressions
@dataclass
class Lit:
    value: object  # Decimal or str
    text: str


@dataclass
class Var:
    name: str


@dataclass
class BinOp:
    op: str
    left: object
    right: object


@dataclass
class Neg:
    operand: object


@dataclass
class Func:
    name: str
    args: list


# ------------------------------------------------------------------ conditions
@dataclass
class Compare:
    op: str  # = <> < > <= >=
    left: object
    right: object


@dataclass
class CondName:
    name: str


@dataclass
class And:
    left: object
    right: object


@dataclass
class Or:
    left: object
    right: object


@dataclass
class Not:
    operand: object


# ------------------------------------------------------------------ statements
@dataclass
class Stmt:
    line: int


@dataclass
class Move(Stmt):
    source: object
    targets: list


@dataclass
class Compute(Stmt):
    targets: list  # [(name, rounded)]
    expr: object
    verb: str = "COMPUTE"  # original verb (ADD/SUBTRACT/...), for documentation


@dataclass
class If(Stmt):
    cond: object
    then: list
    orelse: list


@dataclass
class When:
    conds: list  # conditions (EVALUATE TRUE) or values / (lo, hi) ranges (EVALUATE x)
    body: list
    line: int


@dataclass
class Evaluate(Stmt):
    subject: object | None  # None means EVALUATE TRUE
    whens: list
    other: list | None


@dataclass
class Perform(Stmt):
    para: str | None  # out-of-line paragraph
    body: list | None  # inline statements
    times: object | None = None
    until: object | None = None
    varying: tuple | None = None  # (var, from_expr, by_expr)


@dataclass
class Display(Stmt):
    items: list


@dataclass
class Accept(Stmt):
    target: str


@dataclass
class StopRun(Stmt):
    pass


@dataclass
class Continue(Stmt):
    pass


@dataclass
class Paragraph:
    name: str
    body: list
    line: int
    end_line: int = 0


@dataclass
class Program:
    program_id: str
    items: dict  # name -> DataItem (elementary + groups)
    conditions: dict  # 88 name -> (parent name, values)
    paragraphs: list
    source: str
    lines: list

    @property
    def para_map(self) -> dict:
        return {p.name: p for p in self.paragraphs}

    @property
    def fields(self) -> dict:
        return {n: i for n, i in self.items.items() if i.spec is not None}


def lit_number(text: str) -> Lit:
    return Lit(Decimal(text), text)

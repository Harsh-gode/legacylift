"""SAVINT - migrated from COBOL by LegacyLift (deterministic translator).

Behaviour is verified by equivalence tests against the original program:
same input lines (ACCEPT) must give byte-identical output lines (DISPLAY).
"""

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, getcontext

getcontext().prec = 60


def D(x) -> Decimal:
    """Decimal from int/str/Decimal (floats are never used for money)."""
    return x if isinstance(x, Decimal) else Decimal(str(x))


class Num:
    """Numeric DISPLAY field: PIC [S]9(i)[V9(s)]."""

    kind = "num"

    def __init__(self, int_digits: int, scale: int = 0, signed: bool = False):
        self.int_digits, self.scale, self.signed = int_digits, scale, signed

    def fit(self, value, rounded: bool = False) -> Decimal:
        v = D(value)
        q = Decimal(1).scaleb(-self.scale)
        v = v.quantize(q, rounding=ROUND_HALF_UP if rounded else ROUND_DOWN)
        limit = Decimal(10) ** self.int_digits
        sign = -1 if v < 0 else 1
        v = abs(v) % limit  # high-order truncation
        if self.signed and sign < 0:
            v = -v
        return v.quantize(q)

    def initial(self) -> Decimal:
        return self.fit(0)

    def display(self, v: Decimal) -> str:
        """How DISPLAY prints a raw numeric field: digits only, no decimal point;
        signed fields get a leading sign (GnuCOBOL behaviour)."""
        digits = str(int(abs(v).scaleb(self.scale))).zfill(self.int_digits + self.scale)
        if self.signed:
            return ("-" if v < 0 else "+") + digits
        return digits


class Alnum:
    """Alphanumeric field: PIC X(n). Left-justified, space padded, truncated on the right."""

    kind = "alnum"

    def __init__(self, size: int):
        self.size = size

    def fit(self, value, rounded: bool = False) -> str:
        if isinstance(value, Decimal):  # numeric -> alphanumeric moves the digits
            value = str(int(abs(value).scaleb(-value.as_tuple().exponent))) if value else "0"
        return str(value)[: self.size].ljust(self.size)

    def initial(self) -> str:
        return " " * self.size

    def display(self, v: str) -> str:
        return v


class Edited:
    """Numeric-edited field for printing, e.g. ZZ,ZZ9.99  or  -(7)9.99  or  ZZZ9.99-.

    Supports 9 (digit), Z (zero-suppressed digit), floating leading '-', trailing '-',
    '.' (decimal point) and ',' (insertion comma).
    """

    kind = "edited"

    def __init__(self, pattern: str):
        self.pattern = pattern
        body = pattern
        self.trailing_minus = body.endswith("-") and not body.startswith("-")
        if self.trailing_minus:
            body = body[:-1]
        self.body = body
        int_pat, _, frac_pat = body.partition(".")
        self.int_pat, self.frac_pat, self.has_point = int_pat, frac_pat, "." in body
        self.scale = sum(1 for c in frac_pat if c in "9Z")
        # a single leading '-' is a fixed sign position; two or more make a floating minus
        # (a run of '-' at the start of the integer part, commas allowed inside it)
        self.fixed_sign = int_pat.startswith("-") and not int_pat.startswith("--")
        self.float_end = max((i for i, c in enumerate(int_pat) if c == "-"), default=-1) \
            if int_pat.startswith("--") else -1
        self.digit_positions = []
        skipped_sign_slot = False
        for i, c in enumerate(int_pat):
            if c in "9Z":
                self.digit_positions.append(i)
            elif c == "-" and i <= self.float_end:
                if skipped_sign_slot:
                    self.digit_positions.append(i)
                skipped_sign_slot = True  # the first '-' only ever holds the sign
        self.int_digits = len(self.digit_positions)
        self.size = len(pattern)

    def fit(self, value, rounded: bool = False) -> str:
        v = D(value)
        q = Decimal(1).scaleb(-self.scale)
        v = v.quantize(q, rounding=ROUND_HALF_UP if rounded else ROUND_DOWN)
        negative = v < 0
        v = abs(v) % (Decimal(10) ** self.int_digits)
        digits = str(int(v.scaleb(self.scale))).zfill(self.int_digits + self.scale)
        int_digits, frac_digits = digits[: self.int_digits], digits[self.int_digits:]

        digit_at = dict(zip(self.digit_positions, int_digits, strict=True))
        out = [" "] * len(self.int_pat)
        significant, first_sig = False, None
        for i, c in enumerate(self.int_pat):
            if i in digit_at:
                d = digit_at[i]
                if c == "9" or significant or d != "0":
                    if not significant:
                        first_sig = i
                    significant = True
                    out[i] = d
            elif c == ",":
                out[i] = "," if significant else " "
        if self.float_end >= 0:  # sign goes immediately left of the first significant digit
            slot = (first_sig if first_sig is not None else len(out)) - 1
            out[max(slot, 0)] = "-" if negative else " "
        elif self.fixed_sign:
            out[0] = "-" if negative else " "
        text = "".join(out)
        if self.has_point:
            fd = iter(frac_digits)
            text += "." + "".join(next(fd) if c in "9Z" else c for c in self.frac_pat)
        if self.trailing_minus:
            text += "-" if negative else " "
        return text

    def initial(self) -> str:
        return " " * self.size

    def display(self, v: str) -> str:
        return v


def numval(text) -> Decimal:
    """FUNCTION NUMVAL: numeric value of a string like '  -1234.50 '. Invalid -> 0."""
    s = str(text).strip()
    if not s:
        return Decimal(0)
    neg = s.startswith("-") or s.endswith("-")
    s = s.strip("+-").strip()
    try:
        v = Decimal(s)
    except Exception:
        return Decimal(0)
    return -v if neg else v


def to_text(value) -> str:
    """Literal or field value as it appears in DISPLAY output."""
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


class StopRun(Exception):
    """STOP RUN / GOBACK."""


def text_cmp(a, op, b):
    a, b = str(a), str(b)
    w = max(len(a), len(b))
    a, b = a.ljust(w), b.ljust(w)
    return {'==': a == b, '!=': a != b, '<': a < b, '>': a > b, '<=': a <= b, '>=': a >= b}[op]


# ---- WORKING-STORAGE layout (COBOL PICTURE -> exact Python type)
WS_IN_TYPE = Alnum(1)  # WS-IN-TYPE PIC X(1)
WS_IN_TEXT = Alnum(20)  # WS-IN-TEXT PIC X(20)
WS_BALANCE = Num(9, 2, False)  # WS-BALANCE PIC 9(9)V99
WS_DAYS = Num(3, 0, False)  # WS-DAYS PIC 9(3)
WS_RATE = Num(1, 4, False)  # WS-RATE PIC 9V9(4)
WS_INTEREST = Num(7, 2, False)  # WS-INTEREST PIC 9(7)V99
WS_TDS = Num(7, 2, False)  # WS-TDS PIC 9(7)V99
WS_NET = Num(7, 2, False)  # WS-NET PIC 9(7)V99
WS_TDS_LIMIT = Num(5, 0, False)  # WS-TDS-LIMIT PIC 9(5)
WS_OUT_AMT = Edited('ZZ,ZZZ,ZZ9.99')  # WS-OUT-AMT PIC ZZ,ZZZ,ZZ9.99
WS_OUT_RATE = Edited('Z9.9999')  # WS-OUT-RATE PIC Z9.9999


class Savint:
    """COBOL program SAVINT."""

    def __init__(self, inputs=()):
        self._inputs = list(inputs)
        self.output = []
        self.ws_in_type = WS_IN_TYPE.initial()
        self.ws_in_text = WS_IN_TEXT.initial()
        self.ws_balance = WS_BALANCE.fit(D("0"))
        self.ws_days = WS_DAYS.fit(D("0"))
        self.ws_rate = WS_RATE.fit(D("0"))
        self.ws_interest = WS_INTEREST.fit(D("0"))
        self.ws_tds = WS_TDS.fit(D("0"))
        self.ws_net = WS_NET.fit(D("0"))
        self.ws_tds_limit = WS_TDS_LIMIT.fit(D("40000"))
        self.ws_out_amt = WS_OUT_AMT.initial()
        self.ws_out_rate = WS_OUT_RATE.initial()

    def read(self):
        return self._inputs.pop(0) if self._inputs else ''

    def senior_citizen(self):
        """88 SENIOR-CITIZEN: WS-IN-TYPE in R"""
        return text_cmp(self.ws_in_type, '==', 'R')

    def p_0000_main(self):
        """Paragraph 0000-MAIN (lines 25-30)."""
        # line 26
        self.p_1000_read_input()
        # line 27
        self.p_2000_find_rate()
        # line 28
        self.p_3000_calc_interest()
        # line 29
        self.p_4000_print()
        raise StopRun()

    def p_1000_read_input(self):
        """Paragraph 1000-READ-INPUT (lines 31-36)."""
        self.ws_in_type = WS_IN_TYPE.fit(self.read())
        self.ws_in_text = WS_IN_TEXT.fit(self.read())
        self.ws_balance = WS_BALANCE.fit(numval(self.ws_in_text))
        self.ws_in_text = WS_IN_TEXT.fit(self.read())
        self.ws_days = WS_DAYS.fit(numval(self.ws_in_text))

    def p_2000_find_rate(self):
        """Paragraph 2000-FIND-RATE (lines 37-49)."""
        # line 38
        if self.ws_balance <= D("100000"):
            self.ws_rate = WS_RATE.fit(D("0.0270"))
        elif self.ws_balance <= D("1000000"):
            self.ws_rate = WS_RATE.fit(D("0.0300"))
        else:
            self.ws_rate = WS_RATE.fit(D("0.0350"))
        # line 46
        if self.senior_citizen():
            self.ws_rate = WS_RATE.fit((self.ws_rate + D("0.0050")))
            self.ws_tds_limit = WS_TDS_LIMIT.fit(D("50000"))

    def p_3000_calc_interest(self):
        """Paragraph 3000-CALC-INTEREST (lines 50-58)."""
        self.ws_interest = WS_INTEREST.fit((((self.ws_balance * self.ws_rate) * self.ws_days) / D("365")), rounded=True)
        # line 53
        if self.ws_interest > self.ws_tds_limit:
            self.ws_tds = WS_TDS.fit((self.ws_interest * D("0.10")), rounded=True)
        else:
            self.ws_tds = WS_TDS.fit(D("0"))
        self.ws_net = WS_NET.fit((self.ws_interest - self.ws_tds))

    def p_4000_print(self):
        """Paragraph 4000-PRINT (lines 59-67)."""
        self.ws_out_rate = WS_OUT_RATE.fit(self.ws_rate)
        self.output.append('RATE        : ' + WS_OUT_RATE.display(self.ws_out_rate))
        self.ws_out_amt = WS_OUT_AMT.fit(self.ws_interest)
        self.output.append('INTEREST    : ' + WS_OUT_AMT.display(self.ws_out_amt))
        self.ws_out_amt = WS_OUT_AMT.fit(self.ws_tds)
        self.output.append('TDS         : ' + WS_OUT_AMT.display(self.ws_out_amt))
        self.ws_out_amt = WS_OUT_AMT.fit(self.ws_net)
        self.output.append('NET CREDIT  : ' + WS_OUT_AMT.display(self.ws_out_amt))

    def run(self):
        try:
            self.p_0000_main()
            self.p_1000_read_input()
            self.p_2000_find_rate()
            self.p_3000_calc_interest()
            self.p_4000_print()
        except StopRun:
            pass
        return self.output


def run(inputs: list[str]) -> list[str]:
    """Run SAVINT: input lines in (ACCEPT order), output lines out (DISPLAY order)."""
    return Savint(inputs).run()

"""CREDSCOR - migrated from COBOL by LegacyLift (deterministic translator).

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
WS_IN_TEXT = Alnum(20)  # WS-IN-TEXT PIC X(20)
WS_SALARY_ACCT = Alnum(1)  # WS-SALARY-ACCT PIC X(1)
WS_INCOME = Num(7, 2, False)  # WS-INCOME PIC 9(7)V99
WS_EXISTING_EMI = Num(7, 2, False)  # WS-EXISTING-EMI PIC 9(7)V99
WS_YEARS_WITH_BANK = Num(2, 0, False)  # WS-YEARS-WITH-BANK PIC 9(2)
WS_MISSED = Num(2, 0, False)  # WS-MISSED PIC 9(2)
WS_FOIR = Num(3, 2, False)  # WS-FOIR PIC 9(3)V99
WS_SCORE = Num(3, 0, True)  # WS-SCORE PIC S9(3)
WS_MULTIPLIER = Num(2, 0, False)  # WS-MULTIPLIER PIC 9(2)
WS_LIMIT = Num(9, 2, False)  # WS-LIMIT PIC 9(9)V99
WS_TIER = Alnum(1)  # WS-TIER PIC X(1)
WS_OUT_AMT = Edited('ZZZ,ZZZ,ZZ9.99')  # WS-OUT-AMT PIC ZZZ,ZZZ,ZZ9.99
WS_OUT_SCORE = Edited('-ZZ9')  # WS-OUT-SCORE PIC -ZZ9
WS_OUT_FOIR = Edited('ZZ9.99')  # WS-OUT-FOIR PIC ZZ9.99


class Credscor:
    """COBOL program CREDSCOR."""

    def __init__(self, inputs=()):
        self._inputs = list(inputs)
        self.output = []
        self.ws_in_text = WS_IN_TEXT.initial()
        self.ws_salary_acct = WS_SALARY_ACCT.initial()
        self.ws_income = WS_INCOME.fit(D("0"))
        self.ws_existing_emi = WS_EXISTING_EMI.fit(D("0"))
        self.ws_years_with_bank = WS_YEARS_WITH_BANK.fit(D("0"))
        self.ws_missed = WS_MISSED.fit(D("0"))
        self.ws_foir = WS_FOIR.fit(D("0"))
        self.ws_score = WS_SCORE.fit(D("0"))
        self.ws_multiplier = WS_MULTIPLIER.fit(D("0"))
        self.ws_limit = WS_LIMIT.fit(D("0"))
        self.ws_tier = WS_TIER.fit(' ')
        self.ws_out_amt = WS_OUT_AMT.initial()
        self.ws_out_score = WS_OUT_SCORE.initial()
        self.ws_out_foir = WS_OUT_FOIR.initial()

    def read(self):
        return self._inputs.pop(0) if self._inputs else ''

    def has_salary_acct(self):
        """88 HAS-SALARY-ACCT: WS-SALARY-ACCT in Y"""
        return text_cmp(self.ws_salary_acct, '==', 'Y')

    def p_0000_main(self):
        """Paragraph 0000-MAIN (lines 25-33)."""
        # line 26
        self.p_1000_read()
        # line 27
        if self.ws_income == D("0"):
            self.output.append('DECISION: DECLINED - NO INCOME')
            raise StopRun()
        # line 31
        self.p_2000_score()
        # line 32
        self.p_3000_decide()
        raise StopRun()

    def p_1000_read(self):
        """Paragraph 1000-READ (lines 34-43)."""
        self.ws_in_text = WS_IN_TEXT.fit(self.read())
        self.ws_income = WS_INCOME.fit(numval(self.ws_in_text))
        self.ws_in_text = WS_IN_TEXT.fit(self.read())
        self.ws_existing_emi = WS_EXISTING_EMI.fit(numval(self.ws_in_text))
        self.ws_in_text = WS_IN_TEXT.fit(self.read())
        self.ws_years_with_bank = WS_YEARS_WITH_BANK.fit(numval(self.ws_in_text))
        self.ws_in_text = WS_IN_TEXT.fit(self.read())
        self.ws_missed = WS_MISSED.fit(numval(self.ws_in_text))
        self.ws_salary_acct = WS_SALARY_ACCT.fit(self.read())

    def p_2000_score(self):
        """Paragraph 2000-SCORE (lines 44-65)."""
        self.ws_foir = WS_FOIR.fit(((self.ws_existing_emi * D("100")) / self.ws_income), rounded=True)
        self.ws_score = WS_SCORE.fit(D("50"))
        # line 47
        if self.ws_foir < D("30"):
            self.ws_score = WS_SCORE.fit((self.ws_score + D("25")))
        elif self.ws_foir < D("50"):
            self.ws_score = WS_SCORE.fit((self.ws_score + D("10")))
        else:
            self.ws_score = WS_SCORE.fit((self.ws_score - D("20")))
        # line 55
        if self.ws_years_with_bank >= D("5"):
            self.ws_score = WS_SCORE.fit((self.ws_score + D("15")))
        else:
            # line 58
            if self.ws_years_with_bank >= D("2"):
                self.ws_score = WS_SCORE.fit((self.ws_score + D("5")))
        self.ws_score = WS_SCORE.fit((self.ws_score - (self.ws_missed * D("12"))))
        # line 63
        if self.has_salary_acct():
            self.ws_score = WS_SCORE.fit((self.ws_score + D("10")))

    def p_3000_decide(self):
        """Paragraph 3000-DECIDE (lines 66-88)."""
        # line 67
        if self.ws_score >= D("90"):
            self.ws_tier = WS_TIER.fit('A')
            self.ws_multiplier = WS_MULTIPLIER.fit(D("20"))
        elif self.ws_score >= D("70"):
            self.ws_tier = WS_TIER.fit('B')
            self.ws_multiplier = WS_MULTIPLIER.fit(D("12"))
        elif self.ws_score >= D("50"):
            self.ws_tier = WS_TIER.fit('C')
            self.ws_multiplier = WS_MULTIPLIER.fit(D("6"))
        else:
            self.ws_tier = WS_TIER.fit('D')
            self.ws_multiplier = WS_MULTIPLIER.fit(D("0"))
        self.ws_limit = WS_LIMIT.fit((self.ws_income * self.ws_multiplier))
        self.ws_out_score = WS_OUT_SCORE.fit(self.ws_score)
        self.ws_out_foir = WS_OUT_FOIR.fit(self.ws_foir)
        self.output.append('FOIR %  : ' + WS_OUT_FOIR.display(self.ws_out_foir))
        self.output.append('SCORE   : ' + WS_OUT_SCORE.display(self.ws_out_score))
        self.output.append('TIER    : ' + WS_TIER.display(self.ws_tier))
        self.ws_out_amt = WS_OUT_AMT.fit(self.ws_limit)
        self.output.append('LIMIT   : ' + WS_OUT_AMT.display(self.ws_out_amt))

    def run(self):
        try:
            self.p_0000_main()
            self.p_1000_read()
            self.p_2000_score()
            self.p_3000_decide()
        except StopRun:
            pass
        return self.output


def run(inputs: list[str]) -> list[str]:
    """Run CREDSCOR: input lines in (ACCEPT order), output lines out (DISPLAY order)."""
    return Credscor(inputs).run()

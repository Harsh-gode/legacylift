from decimal import Decimal

import pytest

from legacylift.cobol.interpreter import Interpreter, StepLimit, all_branches, run_program
from legacylift.cobol.parser import CobolSyntaxError, parse
from legacylift.runtime import Alnum, Edited, Num, numval

from .conftest import SAMPLES

# Hand-checked results (e.g. EMI for Rs 5,00,000 at 8.5% for 60 months is Rs 10,258.27)
KNOWN = {
    "SAVINT": (["R", "250000", "90"], ["RATE        :  0.0350", "INTEREST    :      2,157.53",
                                       "TDS         :          0.00", "NET CREDIT  :      2,157.53"]),
    "LOANEMI": (["500000", "8.5", "60"], ["MONTHLY EMI   :      10,258.27", "TOTAL PAYABLE :     615,496.20",
                                          "TOTAL INTEREST:     115,496.20"]),
    "ODFEE": (["G", "-75000", "50000"], ["BALANCE:     -75,000.00", "FEE    :         500.00",
                                         "STATUS : OVER LIMIT          "]),
    "CREDSCOR": (["85000", "20000", "6", "1", "Y"], ["FOIR %  :  23.53", "SCORE   :   88", "TIER    : B",
                                                    "LIMIT   :   1,020,000.00"]),
}


@pytest.mark.parametrize("name", sorted(KNOWN))
def test_interpreter_known_results(name):
    inputs, expected = KNOWN[name]
    assert run_program(parse(SAMPLES[name]), inputs) == expected


def test_num_truncation_rounding_and_sign():
    assert Num(5, 2).fit(Decimal("10.239")) == Decimal("10.23")  # truncate by default
    assert Num(5, 2).fit(Decimal("10.235"), rounded=True) == Decimal("10.24")  # half away from zero
    assert Num(5, 2, True).fit(Decimal("-10.235"), rounded=True) == Decimal("-10.24")
    assert Num(3).fit(1234) == 234  # high-order truncation
    assert Num(3).fit(-5) == 5  # unsigned drops the sign
    assert Num(5, 2, True).display(Decimal("-12.30")) == "-0001230"


@pytest.mark.parametrize("pattern,value,expected", [
    ("ZZ,ZZ9.99", 1234.5, " 1,234.50"), ("ZZ,ZZ9.99", 5, "     5.00"), ("---,--9.99", -1234.5, " -1,234.50"),
    ("---,--9.99", -5, "     -5.00"), ("---,--9.99", 5, "      5.00"), ("ZZZ9.99-", -12.5, "  12.50-"),
    ("-ZZ9", -88, "- 88"), ("ZZ9", 7, "  7"),
])
def test_edited_pictures(pattern, value, expected):
    assert Edited(pattern).fit(value) == expected


def test_alnum_and_numval():
    assert Alnum(3).fit("ABCDE") == "ABC" and Alnum(3).fit("A") == "A  "
    assert numval(" -1,234.50 ".replace(",", "")) == Decimal("-1234.50") and numval("abc") == 0


def test_parser_structure():
    p = parse(SAMPLES["ODFEE"])
    assert p.program_id == "ODFEE"
    assert [x.name for x in p.paragraphs] == ["0000-MAIN", "1000-OVERDRAFT-FEE"]
    assert p.conditions["TIER-KNOWN"][1] == ["P", "G", "S"]
    assert isinstance(p.items["WS-OUT-AMT"].spec, Edited)


def test_unsupported_feature_reports_line():
    src = "\n".join(["       IDENTIFICATION DIVISION.", "       PROGRAM-ID. X.", "       PROCEDURE DIVISION.",
                     "       0000-MAIN.", "           GO TO 0000-MAIN."])
    with pytest.raises(CobolSyntaxError) as exc:
        parse(src)
    assert exc.value.line == 5 and "GO" in str(exc.value)


def test_branch_tracking_and_overflow_detection():
    p = parse(SAMPLES["CREDSCOR"])
    it = Interpreter(p, ["1.00", "9999.00", "0", "0", "N"])
    it.run()
    assert "45" not in it.branches and any(f == "WS-FOIR" for f, _ in it.overflows)
    assert it.branches <= all_branches(p)


def test_infinite_loop_is_caught():
    with pytest.raises(StepLimit):
        Interpreter(parse(SAMPLES["LOANEMI"]), ["1000", "5", "999"], max_steps=20_000).run()

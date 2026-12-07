import subprocess

import pytest

from legacylift.analysis import analyze
from legacylift.equivalence import UnsafeCode, check_safety, compare, run_sandboxed
from legacylift.testgen import generate
from legacylift.translate import prelude, translate

from .conftest import FIXTURES, SAMPLES


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_deterministic_translation_is_equivalent(programs, name):
    suite = generate(programs[name])
    assert suite.branch_coverage == 1.0 and len(suite.cases) >= 20
    report = compare(translate(programs[name]), suite)
    assert report.error is None and report.passed == report.total


def test_test_generation_is_reproducible(programs):
    a, b = generate(programs["SAVINT"]), generate(programs["SAVINT"])
    assert [c.inputs for c in a.cases] == [c.inputs for c in b.cases]


def test_boundary_values_hit_thresholds(programs):
    inputs = {c.inputs[1] for c in generate(programs["SAVINT"]).cases}
    assert {"100000.00", "100000.01"} & inputs  # the 1 lakh rate slab boundary is tested


def test_legacy_defects_found(programs):
    findings = generate(programs["LOANEMI"]).findings
    assert any(f["kind"] == "infinite_loop" for f in findings)
    assert any(f["field"] == "WS-FOIR" for f in generate(programs["CREDSCOR"]).findings)


def test_analysis_extracts_rules(programs):
    a = analyze(programs["ODFEE"])
    assert a.call_graph["0000-MAIN"] == ["1000-OVERDRAFT-FEE"]
    texts = " ".join(r.text for r in a.rules)
    assert "500 + WS-EXCESS * 0.02" in texts and "TIER-PLATINUM" in texts
    assert {i["meaning"] for i in a.inputs} == {"WS-TIER", "WS-BALANCE", "WS-OD-LIMIT"}


def test_idiomatic_rewrite_verified(programs):
    code = prelude() + (FIXTURES / "odfee_idiomatic.py").read_text()
    assert compare(code, generate(programs["ODFEE"])).pass_rate == 1.0


def test_subtle_bug_is_caught(programs):
    code = prelude() + (FIXTURES / "odfee_idiomatic.py").read_text().replace(
        'fee_t.fit(500 + excess * D("0.02"), rounded=True)', 'fee_t.fit(500 + excess * D("0.02"))')
    report = compare(code, generate(programs["ODFEE"]))
    assert report.passed < report.total  # truncating instead of ROUNDED is detected
    assert "expected" in report.failures(1)[0].first_diff


@pytest.mark.parametrize("bad", ["import os\ndef run(i): return []", "def run(i): return open('/etc/passwd')",
                                 "def run(i): return eval('1')", "def run(i): return ().__class__",
                                 "def notrun(i): return []"])
def test_unsafe_code_rejected(bad):
    with pytest.raises(UnsafeCode):
        check_safety(bad)


def test_sandbox_timeout():
    with pytest.raises(subprocess.TimeoutExpired):
        run_sandboxed("def run(i):\n    while True:\n        pass\n", [[]], timeout=2)

"""Cross-check LegacyLift's reference COBOL interpreter against real GnuCOBOL.

For every sample program, compile it with cobc, run every generated test case through both,
and report any difference. Used by CI (GnuCOBOL is installed there with apt).

    python scripts/cross_check_gnucobol.py [--summary path]
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from legacylift.cobol import gnucobol  # noqa: E402
from legacylift.cobol.parser import parse  # noqa: E402
from legacylift.equivalence import normalise  # noqa: E402
from legacylift.testgen import generate  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", help="append a markdown summary to this file (e.g. $GITHUB_STEP_SUMMARY)")
    args = ap.parse_args()
    if not gnucobol.available():
        print("GnuCOBOL (cobc) not installed - nothing to cross-check")
        return 0
    rows, failures = [], 0
    for path in sorted((ROOT / "samples").glob("*.cbl")):
        source = path.read_text()
        program = parse(source)
        suite = generate(program)
        exe = gnucobol.CompiledProgram(source, program.program_id)
        mismatches = []
        for i, case in enumerate(suite.cases):
            if case.expected and case.expected[-1].startswith("*** ABEND"):
                continue
            real = normalise(exe.run(case.inputs))
            if real != normalise(case.expected):
                mismatches.append((i, case.inputs, case.expected, real))
        exe.close()
        failures += len(mismatches)
        rows.append((program.program_id, len(suite.cases), len(mismatches)))
        for i, inputs, exp, real in mismatches[:3]:
            print(f"MISMATCH {program.program_id} case {i} inputs={inputs}\n  interpreter={exp}\n  gnucobol   ={real}")
    table = "| Program | Cases | Mismatches |\n|---|---|---|\n" + \
        "\n".join(f"| {p} | {n} | {mm} |" for p, n, mm in rows)
    print(table)
    if args.summary:
        with open(args.summary, "a") as f:
            f.write("## Reference interpreter vs GnuCOBOL\n\n" + table + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

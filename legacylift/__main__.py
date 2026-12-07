"""Command line.

    python -m legacylift migrate --all [--no-llm] [--summary FILE]   migrate the portfolio
    python -m legacylift migrate SAVINT                                one program
    python -m legacylift analyze SAVINT                                print the analysis
    python -m legacylift status
"""

import argparse
import json
import sys

from . import db
from .service import LegacyLift


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="legacylift")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("migrate")
    m.add_argument("name", nargs="?")
    m.add_argument("--all", action="store_true")
    m.add_argument("--no-llm", action="store_true")
    m.add_argument("--summary", help="append a markdown summary (e.g. $GITHUB_STEP_SUMMARY)")
    a = sub.add_parser("analyze")
    a.add_argument("name")
    sub.add_parser("status")
    args = ap.parse_args(argv)

    ll = LegacyLift()
    if args.cmd == "status":
        print(json.dumps(ll.status(), indent=2))
        return 0
    if args.cmd == "analyze":
        row = db.get_program(ll.engine, args.name.upper())
        print(json.dumps(row["analysis"] if row else {"error": "unknown program"}, indent=2, default=str))
        return 0 if row else 1

    names = sorted(ll.programs) if args.all else [args.name.upper()]
    rows, ok = [], True
    for name in names:
        run_id = ll.migrate(name, wait=True, llm=None if args.no_llm else "auto")
        r = db.get_run(ll.engine, run_id)
        ok &= r["status"] == "passed"
        rows.append(r)
        print(f"{name:10} {r['status']:7} mode={r['mode']:<13} tests={r['pass_rate']:.0%} of {r['cases']} "
              f"coverage={r['branch_coverage']:.0%} readiness={r['readiness']} legacy_defects={len(r['findings'])}")
    if args.summary:
        lines = ["## LegacyLift migration check", "",
                 "| Program | Status | Mode | Equivalence | Branch coverage | Readiness | Legacy defects |",
                 "|---|---|---|---|---|---|---|"]
        lines += [f"| {r['program']} | {'✅' if r['status'] == 'passed' else '❌'} {r['status']} | {r['mode']} | "
                  f"{r['pass_rate']:.0%} of {r['cases']} | {r['branch_coverage']:.0%} | {r['readiness']}/100 | "
                  f"{len(r['findings'])} |" for r in rows]
        with open(args.summary, "a") as f:
            f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

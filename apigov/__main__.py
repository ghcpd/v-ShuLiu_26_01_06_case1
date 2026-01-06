import argparse
from pathlib import Path
import sys
from .core import run_classification, write_report


def main(argv=None):
    p = argparse.ArgumentParser(prog="apigov", description="Classify API changes and enforce governance rules")
    p.add_argument("--input", "-i", default="api_changes.json", help="path to api_changes.json")
    p.add_argument("--output", "-o", default="classification_report.json", help="output report path")
    args, _ = p.parse_known_args(argv)
    inp = Path(args.input)
    if not inp.exists():
        print(f"input file not found: {inp}", file=sys.stderr)
        raise SystemExit(2)
    report = run_classification(inp)
    outp = Path(args.output)
    write_report(report, outp)
    # concise human-readable summary
    total = report["summary"]["total"]
    by_cat = report["summary"]["by_category"]
    mis = report["summary"]["misclassifications"]
    viol = report["summary"]["policy_violations"]
    print("API change classification complete — summary:\n")
    for cat, n in by_cat.items():
        print(f"  {cat}: {n}")
    print(f"\nTotal changes: {total}")
    if mis:
        print(f"\n⚠️  Misclassified changes: {len(mis)} — ids: {', '.join(mis)}")
    if viol:
        print(f"\n🚨  Policy violations: {len(viol)} (see {outp})")
    print(f"\nWritten machine report to: {outp}")
    return 0


if __name__ == "__main__":
    # return exit code when invoked as a script; avoid raising in-library
    # so test harnesses can import/run the module without catching SystemExit.
    main()

import json
import sys
from pathlib import Path

from api_classifier.classifier import classify_all


def main(argv=None):
    root = Path(__file__).parent
    infile = root / "api_changes.json"
    if not infile.exists():
        print("api_changes.json not found in project root. Create sample file or pass one.")
        sys.exit(1)

    with infile.open() as f:
        changes = json.load(f)

    report = classify_all(changes)

    out_file = root / "classification_report.json"
    with out_file.open("w") as f:
        json.dump(report, f, indent=2)

    # concise human summary
    counts = {}
    mis = 0
    violations = 0
    for r in report:
        counts[r["canonical_category"]] = counts.get(r["canonical_category"], 0) + 1
        if r.get("misclassified"):
            mis += 1
        if r.get("policy_violations"):
            violations += len(r.get("policy_violations"))

    print("Classification complete")
    print("Summary:")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    print(f"Misclassified items: {mis}")
    print(f"Policy violations found: {violations}")


if __name__ == "__main__":
    main()

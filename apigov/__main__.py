import json
import sys
from pathlib import Path

from .classify import run_classification


def main(argv=None):
    argv = argv or sys.argv[1:]
    root = Path.cwd()
    input_file = root / "api_changes.json"
    if not input_file.exists():
        print("error: api_changes.json not found in current directory", file=sys.stderr)
        sys.exit(2)

    changes = json.loads(input_file.read_text(encoding="utf8"))
    report = run_classification(changes)

    out = root / "classification_report.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf8")

    # concise human summary
    counts = {}
    violations = []
    misclassified = []
    for item in report:
        cat = item.get("category")
        counts[cat] = counts.get(cat, 0) + 1
        if item.get("policy_violations"):
            violations.append(item)
        # simple misclassification heuristic
        if item.get("team_label") and item.get("team_label").lower() != item.get("category").lower():
            misclassified.append(item)

    print("API change classification complete. Report written to classification_report.json")
    print("")
    print("Summary:")
    for k, v in counts.items():
        print(f"  - {k}: {v}")
    print("")
    if violations:
        print("Policy violations detected (showing id and rules):")
        for v in violations:
            rules = [p.get("rule") for p in v.get("policy_violations", [])]
            print(f"  - {v.get('id')}: {rules}")
    else:
        print("No policy violations detected ✅")

    if misclassified:
        print("")
        print("Potential team misclassifications:")
        for m in misclassified:
            print(f"  - {m.get('id')}: team_label='{m.get('team_label')}', inferred='{m.get('category')}'")


if __name__ == "__main__":
    main()

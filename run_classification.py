"""Simple CLI to run the API change classification."""
import json
import sys
from apigov.classifier import classify_change


def main():
    try:
        with open("api_changes.json", "r", encoding="utf-8") as f:
            changes = json.load(f)
    except Exception as e:
        print(f"Failed to load api_changes.json: {e}")
        sys.exit(2)

    report = []
    for c in changes:
        report.append(classify_change(c))

    with open("classification_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # Print concise human summary
    counts = {}
    mis = 0
    violations = 0
    for r in report:
        counts[r["category"]] = counts.get(r["category"], 0) + 1
        if r.get("misclassified"):
            mis += 1
        if r.get("policy_violations"):
            if len(r.get("policy_violations")):
                violations += 1

    print("Classification complete. Summary:")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    print(f"  misclassified: {mis}")
    print(f"  policy_violations: {violations}")


if __name__ == "__main__":
    main()

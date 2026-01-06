API Change Classification Toolkit

This small toolkit reads `api_changes.json`, classifies each change according to centralized rules, and emits `classification_report.json` plus a concise summary.

Run locally:

- Run the classifier: python -m apigov
- Run tests: pytest -q

Report format (per change):
- `id`, `summary`, `team_label`, `team_risk`
- `category` — canonical category (BREAKING, FEATURE, ...)
- `normalized_risk` — LOW/MEDIUM/HIGH or UNKNOWN
- `rules_triggered` — internal rule identifiers explaining the classification
- `policy_violations` — any governance violations that need review

Design notes:
- Rules are conservative and machine-readable; they intentionally surface possible risks and mislabels rather than silently accepting them.
- The code is straightforward to extend with new rule identifiers and unit tests.

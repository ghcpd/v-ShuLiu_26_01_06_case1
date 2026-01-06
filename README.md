# API Change Classification Toolkit 🔧

Small toolkit to classify and validate API changes described in `api_changes.json`.

Quickstart

- Run classification:

```bash
python run_classification.py
```

- This writes `classification_report.json` and prints a short summary.

Testing

- Run tests with pytest:

```bash
pytest -q
```

Output format

Each item in `classification_report.json` contains:
- `id`, `summary`
- `category`: canonical category (BREAKING, FEATURE, ...)
- `normalized_risk`: normalized risk (`low`, `medium`, `high`, `unknown`)
- `rule_ids`: triggered rule identifiers
- `policy_violations`: policy violations detected
- `misclassified`: true if `team_label` disagrees with inferred category

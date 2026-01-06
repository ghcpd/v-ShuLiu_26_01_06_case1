# API Change Classification Toolkit

This small toolkit analyzes structured API change descriptions in `api_changes.json`, infers canonical categories (BREAKING, FEATURE, IMPROVEMENT, DEPRECATION, INTERNAL), enforces governance rules, and writes a machine-readable `classification_report.json`.

Quick start

- Run classification:

  python run_classification.py

- Run tests:

  pytest -q

Report format

Each item in `classification_report.json` includes:
- `id`, `summary`
- `canonical_category` (one of BREAKING/FEATURE/IMPROVEMENT/DEPRECATION/INTERNAL)
- `normalized_risk` (low/medium/high)
- `rule_ids` (list of triggered rule identifiers)
- `policy_violations` (list of policy violation identifiers)
- `reasons` (brief human explanations)

Design notes

- Rules are deterministic and only operate on the structured `before`/`after` hints. They do not use language models or external services.
- The classifier flags misclassifications and risk/category inconsistencies for reviewer attention.

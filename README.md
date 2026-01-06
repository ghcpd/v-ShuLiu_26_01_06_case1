# API Change Classification Toolkit

This toolkit analyzes API changes described in `api_changes.json` and classifies them into standardized categories, validates governance rules, and produces a machine-readable report.

## Installation

1. Ensure Python 3.8+ is installed.
2. Install dependencies: `pip install -r requirements.txt`

## Usage

Run the classification on `api_changes.json`:

```bash
python run_classification.py api_changes.json
```

This will:
- Read `api_changes.json`
- Classify each change
- Write `classification_report.json` with the results
- Print a summary to stdout

## Classification Categories

- **BREAKING**: Changes that break existing clients (e.g., removed fields, tightened auth)
- **FEATURE**: Additive changes introducing new capabilities
- **IMPROVEMENT**: Non-breaking enhancements (e.g., better errors)
- **DEPRECATION**: Marking endpoints as deprecated
- **INTERNAL**: Non-user-visible changes

## Governance Rules

The toolkit enforces rules such as:
- Breaking changes need deprecation periods
- Removals cannot be classified as improvements
- Auth and error-schema changes are high-risk
- Inconsistencies between team labels and classifications are flagged

## Report Format

`classification_report.json` contains an array of entries, each with:
- `id`: Change ID
- `canonical_category`: Classified category
- `normalized_risk`: Normalized risk level (low/medium/high)
- `triggered_rules`: List of governance rules triggered
- `reason`: Brief explanation
- `summary`: Original change summary

## Testing

Run tests with:

```bash
pytest test_api_classifier.py
```

Tests cover classification logic, governance checks, and edge cases.
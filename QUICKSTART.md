# Quick Start Guide

## What Is This?

This is an **API Change Classification Toolkit** that automatically analyzes and validates API changes for multi-team backend platforms. It:

1. **Classifies** changes into 5 categories: BREAKING, FEATURE, IMPROVEMENT, DEPRECATION, INTERNAL
2. **Validates** governance rules (e.g., breaking changes must have migration markers)
3. **Detects** misclassifications and policy violations
4. **Generates** machine-readable reports for CI/CD pipelines

## Files in This Project

| File | Purpose |
|------|---------|
| `api_changes.json` | Input: API change descriptions from teams |
| `api_classifier.py` | Core module: Classification logic & governance rules |
| `classify_changes.py` | CLI tool: Run the classifier |
| `test_api_classifier.py` | Test suite: 24 tests covering all scenarios |
| `README.md` | Full documentation |
| `classification_report.json` | Output: Machine-readable results |

## 60-Second Start

```bash
# 1. Run the classifier
python classify_changes.py api_changes.json

# 2. Review the report
cat classification_report.json

# 3. Run tests to verify
python -m pytest test_api_classifier.py -v
```

## What It Does

### Input: `api_changes.json`
```json
[
  {
    "id": "CHG-001",
    "summary": "Remove deprecated field from user response",
    "before": { /* old schema */ },
    "after": { /* new schema */ },
    "team_label": "improvement",      // What the team thinks
    "risk_level": "low",               // What the team reported
    "tags": ["user", "response-schema"]
  }
]
```

### Output: `classification_report.json`
```json
{
  "summary": {
    "total_changes": 10,
    "by_category": { "BREAKING": 4, "FEATURE": 2, ... },
    "governance_issues": [
      {
        "change_id": "CHG-001",
        "rule_code": "REMOVAL_MISCLASSIFIED",
        "severity": "error",
        "message": "Team labeled removal as 'improvement' but removals must be BREAKING"
      }
    ]
  },
  "changes": [ /* detailed results for each change */ ]
}
```

### Stdout Output
```
================================================================================
API CHANGE CLASSIFICATION REPORT
================================================================================

Total Changes: 10

By Category:
  BREAKING: 4
  FEATURE: 2
  IMPROVEMENT: 2
  DEPRECATION: 1
  INTERNAL: 1

⚠️  GOVERNANCE VIOLATIONS (12):
  [BREAKING_WITHOUT_MIGRATION] CHG-001: BREAKING change lacks deprecation marker
  [REMOVAL_MISCLASSIFIED] CHG-001: Team labeled removal as 'improvement'...
  ...
```

## Key Classification Rules

| Change Type | Example | Category |
|-------------|---------|----------|
| **Removal** | Delete endpoint or field | `BREAKING` |
| **New optional field** | Add `description` field to response | `FEATURE` |
| **New required field** | Add required `amount` to request | `BREAKING` |
| **Type change** | Change `total` from integer to string | `BREAKING` |
| **Auth tightening** | Require OAuth when optional before | `BREAKING` |
| **Enum restriction** | Limit status to `[a,b]` from `[a,b,c]` | `BREAKING` |
| **Error improvement** | Add `request_id` to error response | `IMPROVEMENT` |
| **New status code** | Add 202 for async (additive) | `IMPROVEMENT` |
| **Deprecation flag** | Mark endpoint as deprecated | `DEPRECATION` |
| **Internal logging** | Server-side logging only | `INTERNAL` |

## Governance Rules Enforced

✓ **Removal Detection** - Removed endpoints/fields → must be `BREAKING`
✓ **Breaking Without Migration** - `BREAKING` changes must include deprecation markers
✓ **Misclassification Detection** - Flags when team label contradicts analysis
✓ **Risk Coherence** - High-risk changes can't be marked low-risk
✓ **Schema Analysis** - Distinguishes additive vs. breaking changes
✓ **Auth Safety** - Auth changes are always high-risk

## Running Tests

```bash
# Run all 24 tests
python -m pytest test_api_classifier.py -v

# Run specific test class
python -m pytest test_api_classifier.py::TestAPIChangeClassifier -v

# Run real-world scenario tests
python -m pytest test_api_classifier.py::TestRealWorldScenarios -v
```

**Expected Output:** ✓ All 24 tests pass

## Integration Example (GitHub Actions)

```yaml
- name: Validate API Changes
  run: |
    python -m pip install pytest
    python classify_changes.py api_changes.json classification_report.json
    
    # Fail CI if governance violations found
    python -c "
    import json
    with open('classification_report.json') as f:
      report = json.load(f)
    errors = [i for i in report['summary']['governance_issues'] if i['severity'] == 'error']
    if errors:
      print(f'❌ {len(errors)} governance violations found')
      exit(1)
    "
```

## Common Scenarios

### Scenario 1: Field Removal
```json
{
  "id": "CHG-001",
  "summary": "Remove deprecated phone_number field",
  "before": {"response_schema": {"properties": {"phone_number": {...}}}},
  "after": {"response_schema": {"properties": {}}},
  "team_label": "improvement"
}
```
**Result:** ❌ **BREAKING** (not IMPROVEMENT)
- Governance violations:
  - `REMOVAL_MISCLASSIFIED` (team labeled as improvement)
  - `MISCLASSIFIED_IMPROVEMENT_BREAKING`

### Scenario 2: Add Optional Filter
```json
{
  "id": "CHG-002",
  "summary": "Add status filter to orders endpoint",
  "before": {"request_schema": {"properties": {"page": {...}}}},
  "after": {"request_schema": {"properties": {"page": {...}, "status": {...}}}},
  "team_label": "feature"
}
```
**Result:** ✓ **FEATURE** (correct) - No governance violations

### Scenario 3: Tighten Auth
```json
{
  "id": "CHG-003",
  "summary": "Require OAuth on payments endpoint",
  "before": {"auth": {"required": false}},
  "after": {"auth": {"required": true}},
  "team_label": "feature",
  "risk_level": "medium"
}
```
**Result:** ❌ **BREAKING** (not feature)
- Governance violations:
  - `MISCLASSIFIED_FEATURE_BREAKING`

## Troubleshooting

**Q: Why is my FEATURE change classified as BREAKING?**
- Check if you removed fields, narrowed types, or tightened auth
- See the `reasoning` field in the report for details

**Q: How do I add deprecation markers?**
- Set `"deprecated": true` in the `after` schema
- For gradual deprecation, use multiple changes with status codes

**Q: Can I customize the rules?**
- Yes! Edit `api_classifier.py`:
  - Add methods to `APIChangeClassifier`
  - Update `_infer_category()` to call them
  - Add governance checks to `_check_governance_rules()`
  - Add tests in `test_api_classifier.py`

## For More Details

See [README.md](README.md) for:
- Complete classification logic explanation
- Full governance rule documentation
- Schema analysis details
- Extensibility guide

## Support

Run the test suite to understand expected behavior:
```bash
pytest test_api_classifier.py -v
```

Check the `reasoning` field in reports for classification explanations.

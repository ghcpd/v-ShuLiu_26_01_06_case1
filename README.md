# API Change Classification Toolkit

## Overview

This toolkit provides automated classification and governance validation for API changes across multi-team backend platforms. It analyzes structured change descriptions to:

- **Categorize** changes into standardized types: `BREAKING`, `FEATURE`, `IMPROVEMENT`, `DEPRECATION`, `INTERNAL`
- **Assess** risk levels based on change semantics and governance rules
- **Flag** misclassifications and policy violations for review
- **Generate** machine-readable reports suitable for CI/CD pipelines

## Key Features

### Intelligent Classification

The toolkit analyzes changes by examining `before` and `after` API contract schemas:

- **Endpoint/Field Removal** → `BREAKING`
- **New Endpoints/Optional Fields** → `FEATURE`
- **Schema Widening** (new optional fields, new status codes) → `FEATURE` or `IMPROVEMENT`
- **Schema Narrowing** (removed fields, type changes, enum restrictions) → `BREAKING`
- **Authentication Tightening** → `BREAKING`
- **Deprecation Markers** → `DEPRECATION`
- **Error Message Improvements** → `IMPROVEMENT`
- **Internal/Logging-Only Changes** → `INTERNAL`

### Governance Rules

The toolkit enforces these core governance rules:

| Rule | Enforcement |
|------|------------|
| **Removal Detection** | Removed endpoints/fields cannot be `IMPROVEMENT` or `INTERNAL` |
| **Breaking Without Migration** | `BREAKING` changes must include deprecation markers |
| **Misclassification Detection** | Flags when `team_label` contradicts inferred category |
| **Risk Coherence** | High-risk changes (auth, security) must not be marked low-risk |
| **Schema Changes** | Distinguishes between additive and breaking schema changes |
| **Pagination Impact** | Treats pagination parameter changes as high-risk |
| **Error Schema Safety** | Monitors error response structure changes |

## Usage

### Command-Line Interface

```bash
# Basic usage
python classify_changes.py api_changes.json classification_report.json

# With defaults (output to classification_report.json)
python classify_changes.py api_changes.json
```

**Output:**
- Machine-readable JSON report: `classification_report.json`
- Human-readable summary to stdout with warnings/errors

### Input Format

The `api_changes.json` file contains an array of change objects:

```json
[
  {
    "id": "CHG-001",
    "summary": "Brief description of change",
    "before": {
      "method": "GET",
      "path": "/v1/endpoint",
      "response_schema": {...},
      "request_schema": {...},
      "auth": {...},
      "status_codes": ["200", "404"],
      "deprecated": false
    },
    "after": {
      "method": "GET",
      "path": "/v1/endpoint",
      "response_schema": {...},
      "request_schema": {...},
      "auth": {...},
      "status_codes": ["200", "404"],
      "deprecated": false
    },
    "team_label": "feature",
    "risk_level": "low",
    "tags": ["auth", "pagination", "error-schema", "observability"]
  }
]
```

**Field Descriptions:**

- `id` (string): Unique identifier for tracking
- `summary` (string): Human-readable change description
- `before` (object | null): Previous API contract (null for new endpoints)
- `after` (object | null): New API contract (null for removed endpoints)
- `team_label` (string): Team's classification ("feature", "improvement", "breaking", "deprecation", "internal")
- `risk_level` (string): Team's risk assessment ("low", "medium", "high")
- `tags` (array): Metadata keywords for additional context

### Output Format

The generated `classification_report.json` contains:

```json
{
  "summary": {
    "total_changes": 10,
    "by_category": {
      "BREAKING": 2,
      "FEATURE": 3,
      "IMPROVEMENT": 4,
      "DEPRECATION": 1,
      "INTERNAL": 0
    },
    "by_risk_level": {
      "high": 2,
      "medium": 5,
      "low": 3
    },
    "governance_issues": [
      {
        "change_id": "CHG-001",
        "rule_code": "REMOVAL_MISCLASSIFIED",
        "severity": "error",
        "message": "Endpoint/field removal cannot be IMPROVEMENT; must be BREAKING"
      }
    ]
  },
  "changes": [
    {
      "id": "CHG-001",
      "summary": "Remove deprecated field `phone_number`",
      "canonical_category": "BREAKING",
      "canonical_risk_level": "high",
      "team_label": "improvement",
      "team_risk_level": "low",
      "governance_issues": [
        {
          "rule_code": "REMOVAL_MISCLASSIFIED",
          "severity": "error",
          "message": "Endpoint/field removal cannot be IMPROVEMENT; must be BREAKING"
        },
        {
          "rule_code": "MISCLASSIFIED_IMPROVEMENT_BREAKING",
          "severity": "error",
          "message": "Team classified as 'improvement' but inferred as BREAKING change"
        }
      ],
      "reasoning": {
        "analysis": [
          "Fields removed from response (breaking)"
        ],
        "tags": ["user", "response-schema"]
      }
    }
  ]
}
```

**Governance Issue Codes:**

| Code | Severity | Meaning |
|------|----------|---------|
| `REMOVAL_MISCLASSIFIED` | error | Removal classified as IMPROVEMENT/INTERNAL |
| `BREAKING_WITHOUT_MIGRATION` | error | BREAKING change lacks deprecation marker |
| `BREAKING_LOW_RISK` | error | BREAKING change marked as low-risk |
| `MISCLASSIFIED_FEATURE_BREAKING` | error | Labeled "feature" but is BREAKING |
| `MISCLASSIFIED_IMPROVEMENT_BREAKING` | error | Labeled "improvement" but is BREAKING |
| `RISK_LEVEL_MISMATCH_HIGH` | warning | High-risk change marked low-risk |
| `WIDENING_NOT_BREAKING` | warning | Backward-compatible widening marked BREAKING |

## Testing

The toolkit includes comprehensive automated tests covering:

- ✓ All five classification categories
- ✓ Schema analysis (field removal, type changes, enum restrictions)
- ✓ Authentication changes
- ✓ Status code transitions
- ✓ Governance rule enforcement
- ✓ Misclassification detection
- ✓ Robustness with incomplete data

### Running Tests

```bash
# Install pytest (if not already installed)
pip install pytest

# Run all tests
pytest test_api_classifier.py -v

# Run specific test class
pytest test_api_classifier.py::TestAPIChangeClassifier -v

# Run with coverage
pytest test_api_classifier.py --cov=api_classifier
```

### Test Coverage

The test suite includes:

1. **Core Classification Tests** (13 tests)
   - New endpoints, removed endpoints, removed fields
   - New optional vs. required fields
   - Auth tightening
   - Deprecation markers
   - Error schema improvements
   - Query parameters
   - Type changes and enum narrowing

2. **Governance Rule Tests** (5 tests)
   - BREAKING without migration markers
   - Misclassified removals
   - Feature labeled as breaking
   - Risk level coherence violations

3. **Real-World Scenarios** (5 tests)
   - CHG-001: Remove deprecated phone field
   - CHG-002: Add optional filter parameter
   - CHG-003: Tighten authentication
   - CHG-007: Change field type
   - Integration with multiple governance rules

4. **Utility Tests** (2 tests)
   - JSON loading and report generation

## Classification Rules by Example

### BREAKING Changes

```json
// Field removal
{
  "before": {"response_schema": {"properties": {"deprecated_field": {...}}}},
  "after": {"response_schema": {"properties": {}}},
  // → BREAKING
}

// Type narrowing
{
  "before": {"response_schema": {"properties": {"status": {"enum": ["a", "b", "c"]}}}},
  "after": {"response_schema": {"properties": {"status": {"enum": ["a", "b"]}}}},
  // → BREAKING
}

// Authentication tightening
{
  "before": {"auth": {"required": false}},
  "after": {"auth": {"required": true}},
  // → BREAKING
}

// New required fields
{
  "before": {"request_schema": {"required": ["id"]}},
  "after": {"request_schema": {"required": ["id", "amount"]}},
  // → BREAKING
}

// Endpoint removal
{
  "before": {...},
  "after": null,
  // → BREAKING
}
```

### FEATURE Changes

```json
// New optional field
{
  "before": {"response_schema": {"properties": {"id": {...}}}},
  "after": {"response_schema": {"properties": {"id": {...}, "new_field": {...}}}},
  // → FEATURE
}

// New optional query parameter
{
  "before": {"request_schema": {"properties": {"page": {...}}}},
  "after": {"request_schema": {"properties": {"page": {...}, "status": {...}}}},
  // → FEATURE
}

// New endpoint
{
  "before": null,
  "after": {"method": "GET", "path": "/v1/new"},
  // → FEATURE
}
```

### IMPROVEMENT Changes

```json
// Additive error schema
{
  "before": {"error_response_schema": {"properties": {"error": {...}}}},
  "after": {"error_response_schema": {"properties": {"error": {...}, "request_id": {...}}}},
  "tags": ["error-schema"],
  // → IMPROVEMENT (high risk due to error-schema tag)
}

// New success status code
{
  "before": {"status_codes": ["201", "400"]},
  "after": {"status_codes": ["201", "202", "400"]},
  // → IMPROVEMENT
}
```

### DEPRECATION Changes

```json
{
  "before": {"deprecated": false},
  "after": {"deprecated": true},
  // → DEPRECATION
}
```

### INTERNAL Changes

```json
// No visible changes (e.g., logging enrichment)
{
  "before": {"method": "POST", "path": "/v1/users/{id}", "status_codes": ["200"]},
  "after": {"method": "POST", "path": "/v1/users/{id}", "status_codes": ["200"]},
  "team_label": "internal",
  // → INTERNAL (if no schema changes detected)
}
```

## Architecture

### Components

**`api_classifier.py`** - Core classification engine
- `APIChangeClassifier`: Main classification class
- `ChangeCategory`: Enum of valid categories
- `RiskLevel`: Enum of risk levels
- Helper functions for schema analysis

**`classify_changes.py`** - CLI entrypoint
- Parses command-line arguments
- Orchestrates classification workflow
- Handles file I/O and error reporting

**`test_api_classifier.py`** - Test suite
- 25+ test cases covering all scenarios
- Pytest-based automation
- Real-world example scenarios

### Key Design Patterns

1. **Schema-Driven Analysis**: Changes are evaluated purely on structured `before`/`after` diffs, not natural language descriptions

2. **Rule-Based Governance**: Each governance rule is encoded as a distinct check method, making them easy to audit and extend

3. **Separation of Concerns**: Classification logic, governance checks, and reporting are independent, allowing incremental enhancement

4. **Machine-Readable Output**: Reports include rule codes, severity levels, and structured reasoning for downstream automation

## Integration with CI/CD

The toolkit can be integrated into CI/CD pipelines:

```yaml
# Example GitHub Actions
- name: Validate API Changes
  run: |
    pip install pytest
    python classify_changes.py api_changes.json classification_report.json
    
    # Fail if governance violations found
    python -c "
    import json
    with open('classification_report.json') as f:
      report = json.load(f)
    errors = [i for i in report['summary']['governance_issues'] if i['severity'] == 'error']
    if errors:
      print(f'❌ {len(errors)} governance violations found')
      exit(1)
    print(f'✓ No governance violations')
    "
```

## Extensibility

To add new classification rules:

1. **Add rule method** to `APIChangeClassifier`:
   ```python
   def _has_my_breaking_pattern(self, before, after) -> bool:
       # Implement your check
       return False
   ```

2. **Call in `_infer_category()`**:
   ```python
   if self._has_my_breaking_pattern(before, after):
       return ChangeCategory.BREAKING
   ```

3. **Add governance check** in `_check_governance_rules()`:
   ```python
   if self._violates_my_rule(...):
       issues.append(GovernanceIssue(
           rule_code="MY_RULE_CODE",
           severity="error",
           message="..."
       ))
   ```

4. **Add test cases** in `test_api_classifier.py`

## Troubleshooting

### Classification seems incorrect

1. Check the `reasoning` field in the report—it shows which rules triggered
2. Verify `before`/`after` schemas are complete and accurate
3. Look for `governance_issues` that might explain the categorization

### Missing governance violations

1. Check that the violation pattern matches the rules exactly
2. Verify field names in schemas match (case-sensitive)
3. Review the rule code documentation above

### How are "medium" risk changes determined?

Medium risk includes:
- `FEATURE` changes (new functionality)
- `DEPRECATION` changes (requires migration)
- Non-high-risk auth or error-schema changes

## License

This toolkit is provided as-is for internal API governance use.

## Support

For questions or issues:
1. Review the examples in the `api_changes.json` file
2. Run the test suite to understand expected behavior
3. Check the governance rules documentation above

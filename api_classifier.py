"""
API Change Classification Toolkit

This module provides functionality to classify and validate API changes
based on structured change descriptions in api_changes.json.
"""

import json
import sys
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple


class ChangeCategory(Enum):
    BREAKING = "BREAKING"
    FEATURE = "FEATURE"
    IMPROVEMENT = "IMPROVEMENT"
    DEPRECATION = "DEPRECATION"
    INTERNAL = "INTERNAL"


class RiskLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class GovernanceRule(Enum):
    BREAKING_NEEDS_DEPRECATION = "BREAKING_NEEDS_DEPRECATION"
    REMOVAL_NOT_IMPROVEMENT = "REMOVAL_NOT_IMPROVEMENT"
    WIDENING_NOT_BREAKING = "WIDENING_NOT_BREAKING"
    MISCLASSIFIED_FEATURE = "MISCLASSIFIED_FEATURE"
    HIGH_RISK_AUTH = "HIGH_RISK_AUTH"
    HIGH_RISK_ERROR_SCHEMA = "HIGH_RISK_ERROR_SCHEMA"
    INCONSISTENT_RISK_LEVEL = "INCONSISTENT_RISK_LEVEL"
    STATUS_CODE_BREAKING = "STATUS_CODE_BREAKING"
    PAGINATION_DISRUPTIVE = "PAGINATION_DISRUPTIVE"
    SCHEMA_STRICTER = "SCHEMA_STRICTER"


def classify_change(change: Dict[str, Any]) -> Tuple[ChangeCategory, List[GovernanceRule], str]:
    """
    Classify a single API change and return category, triggered rules, and reason.
    """
    before = change.get('before')
    after = change.get('after')
    tags = change.get('tags', [])

    rules_triggered = []
    reason = ""

    # New endpoint
    if before is None and after is not None:
        return ChangeCategory.FEATURE, rules_triggered, "New endpoint added"

    # Removed endpoint
    if before is not None and after is None:
        rules_triggered.append(GovernanceRule.REMOVAL_NOT_IMPROVEMENT)
        return ChangeCategory.BREAKING, rules_triggered, "Endpoint removed"

    # Both exist, compare
    if before and after:
        # Check method and path
        if before.get('method') != after.get('method') or before.get('path') != after.get('path'):
            return ChangeCategory.BREAKING, rules_triggered, "Method or path changed"

        # Check auth
        before_auth = before.get('auth', {})
        after_auth = after.get('auth', {})
        if before_auth.get('required') != after_auth.get('required') or before_auth.get('type') != after_auth.get('type'):
            if 'auth' in tags:
                rules_triggered.append(GovernanceRule.HIGH_RISK_AUTH)
            return ChangeCategory.BREAKING, rules_triggered, "Authentication changed"

        # Check deprecation
        if after.get('deprecated') and not before.get('deprecated'):
            return ChangeCategory.DEPRECATION, rules_triggered, "Endpoint deprecated"

        # Check status codes
        before_codes = set(before.get('status_codes', []))
        after_codes = set(after.get('status_codes', []))
        if before_codes != after_codes:
            # If success codes changed or error codes added in breaking way
            before_success = {c for c in before_codes if c.startswith('2')}
            after_success = {c for c in after_codes if c.startswith('2')}
            if before_success != after_success:
                rules_triggered.append(GovernanceRule.STATUS_CODE_BREAKING)
                return ChangeCategory.BREAKING, rules_triggered, "Success status codes changed"

        # Check schemas
        before_req = before.get('request_schema', {})
        after_req = after.get('request_schema', {})
        if _schema_stricter(before_req, after_req):
            rules_triggered.append(GovernanceRule.SCHEMA_STRICTER)
            return ChangeCategory.BREAKING, rules_triggered, "Request schema stricter"

        before_resp = before.get('response_schema', {})
        after_resp = after.get('response_schema', {})
        if _schema_breaking(before_resp, after_resp):
            return ChangeCategory.BREAKING, rules_triggered, "Response schema breaking"

        before_err = before.get('error_response_schema', {})
        after_err = after.get('error_response_schema', {})
        if _schema_breaking(before_err, after_err):
            if 'error-schema' in tags:
                rules_triggered.append(GovernanceRule.HIGH_RISK_ERROR_SCHEMA)
            return ChangeCategory.BREAKING, rules_triggered, "Error schema breaking"

        # Check for widening (additive)
        if _schema_widening(before_resp, after_resp):
            rules_triggered.append(GovernanceRule.WIDENING_NOT_BREAKING)
            return ChangeCategory.FEATURE, rules_triggered, "Schema widened additively"

        # Check pagination
        if 'pagination' in tags:
            if _pagination_disruptive(before_req, after_req):
                rules_triggered.append(GovernanceRule.PAGINATION_DISRUPTIVE)
                return ChangeCategory.BREAKING, rules_triggered, "Pagination changed disruptively"

        # If no breaking changes, check for improvements
        if _is_improvement(change):
            return ChangeCategory.IMPROVEMENT, rules_triggered, "Non-breaking improvement"

        # Default to internal if no visible change
        return ChangeCategory.INTERNAL, rules_triggered, "No visible API change"

    # Fallback
    return ChangeCategory.INTERNAL, rules_triggered, "Unable to classify"


def _schema_stricter(before: Dict, after: Dict) -> bool:
    """Check if after schema is stricter than before (e.g., new required fields)."""
    before_req = set(before.get('required', []))
    after_req = set(after.get('required', []))
    if after_req - before_req:
        return True
    # Could check enum narrowing, but simplified
    return False


def _schema_breaking(before: Dict, after: Dict) -> bool:
    """Check if schema change is breaking (e.g., field removed, type changed)."""
    before_props = set(before.get('properties', {}).keys())
    after_props = set(after.get('properties', {}).keys())
    if before_props - after_props:
        return True
    # Check type changes
    for prop in before_props & after_props:
        if before['properties'][prop].get('type') != after['properties'][prop].get('type'):
            return True
    return False


def _schema_widening(before: Dict, after: Dict) -> bool:
    """Check if schema is widened (new optional fields)."""
    before_props = set(before.get('properties', {}).keys())
    after_props = set(after.get('properties', {}).keys())
    if after_props - before_props:
        return True
    return False


def _pagination_disruptive(before: Dict, after: Dict) -> bool:
    """Check if pagination change is disruptive."""
    # Simplified: if pagination params removed
    before_props = set(before.get('properties', {}).keys())
    after_props = set(after.get('properties', {}).keys())
    pagination_params = {'page', 'page_size', 'limit', 'offset'}
    if pagination_params & before_props and not (pagination_params & after_props):
        return True
    return False


def _is_improvement(change: Dict) -> bool:
    """Check if change is an improvement (e.g., better error messages)."""
    # Simplified: if error schema widened or new fields added without breaking
    before_err = change.get('before', {}).get('error_response_schema', {})
    after_err = change.get('after', {}).get('error_response_schema', {})
    if _schema_widening(before_err, after_err):
        return True
    return False


def normalize_risk_level(category: ChangeCategory, tags: List[str], team_risk: str) -> Tuple[RiskLevel, List[GovernanceRule]]:
    """Normalize risk level based on category and tags."""
    rules = []
    if category == ChangeCategory.BREAKING:
        risk = RiskLevel.HIGH
    elif category in [ChangeCategory.FEATURE, ChangeCategory.IMPROVEMENT]:
        risk = RiskLevel.MEDIUM if any(tag in ['auth', 'error-schema'] for tag in tags) else RiskLevel.LOW
    else:
        risk = RiskLevel.LOW

    team_risk_enum = RiskLevel(team_risk.lower()) if team_risk else RiskLevel.LOW
    if risk != team_risk_enum:
        rules.append(GovernanceRule.INCONSISTENT_RISK_LEVEL)

    return risk, rules


def check_misclassification(team_label: str, category: ChangeCategory) -> Optional[GovernanceRule]:
    """Check if team label matches our classification."""
    label_map = {
        'breaking': ChangeCategory.BREAKING,
        'feature': ChangeCategory.FEATURE,
        'improvement': ChangeCategory.IMPROVEMENT,
        'deprecation': ChangeCategory.DEPRECATION,
        'internal': ChangeCategory.INTERNAL,
    }
    team_cat = label_map.get(team_label.lower())
    if team_cat and team_cat != category:
        if team_cat == ChangeCategory.FEATURE and category == ChangeCategory.BREAKING:
            return GovernanceRule.MISCLASSIFIED_FEATURE
    return None


def process_changes(changes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Process all changes and return classification report."""
    report = []
    for change in changes:
        category, rules, reason = classify_change(change)
        risk, risk_rules = normalize_risk_level(category, change.get('tags', []), change.get('risk_level', 'low'))
        rules.extend(risk_rules)
        misclass = check_misclassification(change.get('team_label', ''), category)
        if misclass:
            rules.append(misclass)

        entry = {
            'id': change['id'],
            'canonical_category': category.value,
            'normalized_risk': risk.value,
            'triggered_rules': [r.value for r in rules],
            'reason': reason,
            'summary': change.get('summary', ''),
        }
        report.append(entry)
    return report


def main():
    if len(sys.argv) != 2:
        print("Usage: python api_classifier.py <api_changes.json>")
        sys.exit(1)

    with open(sys.argv[1], 'r') as f:
        changes = json.load(f)

    report = process_changes(changes)

    with open('classification_report.json', 'w') as f:
        json.dump(report, f, indent=2)

    # Print summary
    categories = {}
    for entry in report:
        cat = entry['canonical_category']
        categories[cat] = categories.get(cat, 0) + 1

    print("API Change Classification Summary:")
    for cat, count in categories.items():
        print("  {}: {}".format(cat, count))

    violations = [e for e in report if e['triggered_rules']]
    if violations:
        print("\nGovernance Violations: {}".format(len(violations)))
        for v in violations:
            print("  {}: {}".format(v['id'], ', '.join(v['triggered_rules'])))


if __name__ == '__main__':
    main()
"""
API Change Classification Toolkit

This module provides core classification logic for categorizing API changes
according to standardized change types and governance rules.
"""

import json
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple
from pathlib import Path


class ChangeCategory(Enum):
    """Canonical categories for API changes."""
    BREAKING = "BREAKING"
    FEATURE = "FEATURE"
    IMPROVEMENT = "IMPROVEMENT"
    DEPRECATION = "DEPRECATION"
    INTERNAL = "INTERNAL"


class RiskLevel(Enum):
    """Risk assessment for changes."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class GovernanceIssue:
    """Represents a governance rule violation or inconsistency."""
    rule_code: str
    severity: str  # "error", "warning", "info"
    message: str


@dataclass
class ClassificationResult:
    """Result of classifying a single API change."""
    id: str
    summary: str
    canonical_category: str
    canonical_risk_level: str
    team_label: str
    team_risk_level: str
    governance_issues: List[GovernanceIssue]
    reasoning: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "summary": self.summary,
            "canonical_category": self.canonical_category,
            "canonical_risk_level": self.canonical_risk_level,
            "team_label": self.team_label,
            "team_risk_level": self.team_risk_level,
            "governance_issues": [
                {
                    "rule_code": issue.rule_code,
                    "severity": issue.severity,
                    "message": issue.message,
                }
                for issue in self.governance_issues
            ],
            "reasoning": self.reasoning,
        }


class APIChangeClassifier:
    """Classifies API changes according to governance rules."""

    def __init__(self):
        self.results: List[ClassificationResult] = []

    def classify(self, change: Dict[str, Any]) -> ClassificationResult:
        """
        Classify a single API change and apply governance rules.

        Args:
            change: A change entry from api_changes.json

        Returns:
            ClassificationResult with category, risk level, and governance issues
        """
        change_id = change.get("id", "unknown")
        summary = change.get("summary", "")
        team_label = change.get("team_label", "")
        team_risk_level = change.get("risk_level", "medium")
        tags = set(change.get("tags", []))

        before = change.get("before")
        after = change.get("after")

        # Infer category based on before/after analysis
        inferred_category = self._infer_category(before, after, tags)

        # Determine canonical risk level
        canonical_risk_level = self._determine_risk_level(
            inferred_category, tags, before, after, team_risk_level
        )

        # Collect governance issues
        governance_issues = self._check_governance_rules(
            inferred_category,
            canonical_risk_level,
            team_label,
            team_risk_level,
            before,
            after,
            tags,
        )

        # Build reasoning
        reasoning = self._build_reasoning(before, after, tags)

        result = ClassificationResult(
            id=change_id,
            summary=summary,
            canonical_category=inferred_category.value,
            canonical_risk_level=canonical_risk_level.value,
            team_label=team_label,
            team_risk_level=team_risk_level,
            governance_issues=governance_issues,
            reasoning=reasoning,
        )

        self.results.append(result)
        return result

    def _infer_category(
        self, before: Optional[Dict], after: Optional[Dict], tags: Set[str]
    ) -> ChangeCategory:
        """
        Infer the canonical category based on before/after diff.

        Rules:
        - If after is null: BREAKING (endpoint removed)
        - If before is null: FEATURE (new endpoint)
        - If deprecated flag changed to true: DEPRECATION
        - If fields removed or schema narrowed: BREAKING
        - If fields added (optional) or schema widened: FEATURE
        - If only error messages or cosmetic improvements: IMPROVEMENT
        - If internal-only: INTERNAL
        """
        # Handle complete removal
        if after is None and before is not None:
            return ChangeCategory.BREAKING

        # Handle new endpoint
        if before is None and after is not None:
            return ChangeCategory.FEATURE

        # If both are None, default to internal
        if before is None and after is None:
            return ChangeCategory.INTERNAL

        # Check for deprecation flag
        if before and after:
            before_deprecated = before.get("deprecated", False)
            after_deprecated = after.get("deprecated", False)
            if not before_deprecated and after_deprecated:
                return ChangeCategory.DEPRECATION

        # Check for removed fields in response schema
        if self._has_removed_fields(before, after):
            return ChangeCategory.BREAKING

        # Check for narrowed types or stricter validation
        if self._has_narrowed_types(before, after):
            return ChangeCategory.BREAKING

        # Check for authentication tightening
        if self._has_auth_tightened(before, after):
            return ChangeCategory.BREAKING

        # Check for new required fields in request
        if self._has_new_required_fields(before, after):
            return ChangeCategory.BREAKING

        # Check for incompatible status code changes
        if self._has_incompatible_status_change(before, after):
            return ChangeCategory.BREAKING

        # Check for additive changes (new optional fields, new endpoints)
        if self._has_additive_changes(before, after):
            return ChangeCategory.FEATURE

        # Check for purely cosmetic improvements
        if self._is_cosmetic_improvement(before, after, tags):
            return ChangeCategory.IMPROVEMENT

        # Check if this is explicitly marked as internal (no visible changes)
        if not self._has_visible_changes(before, after):
            return ChangeCategory.INTERNAL

        # Default to improvement for minor changes
        return ChangeCategory.IMPROVEMENT

    def _has_removed_fields(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """Check if any fields were removed from response."""
        if not before or not after:
            return False

        before_props = self._get_schema_properties(before.get("response_schema"))
        after_props = self._get_schema_properties(after.get("response_schema"))

        if before_props and after_props:
            removed = set(before_props.keys()) - set(after_props.keys())
            return len(removed) > 0

        return False

    def _has_narrowed_types(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """Check if any types were narrowed or enums restricted."""
        if not before or not after:
            return False

        before_props = self._get_schema_properties(before.get("response_schema"))
        after_props = self._get_schema_properties(after.get("response_schema"))

        if before_props and after_props:
            for key in before_props:
                if key in after_props:
                    before_type = before_props[key].get("type")
                    after_type = after_props[key].get("type")
                    before_enum = before_props[key].get("enum")
                    after_enum = after_props[key].get("enum")

                    # Type changed (e.g., integer to string is type narrowing)
                    if before_type != after_type and before_type and after_type:
                        return True

                    # Enum restricted
                    if before_enum and after_enum:
                        if len(set(after_enum) - set(before_enum)) == 0:
                            if len(after_enum) < len(before_enum):
                                return True

        return False

    def _has_auth_tightened(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """Check if authentication was tightened."""
        if not before or not after:
            return False

        before_auth = before.get("auth") or {}
        after_auth = after.get("auth") or {}

        # Auth added when it wasn't required before
        before_required = before_auth.get("required", False) if isinstance(before_auth, dict) else False
        after_required = after_auth.get("required", False) if isinstance(after_auth, dict) else False

        if not before_required and after_required:
            return True

        # Auth type changed to stricter
        before_type = before_auth.get("type") if isinstance(before_auth, dict) else None
        after_type = after_auth.get("type") if isinstance(after_auth, dict) else None
        if before_type != after_type:
            # Any change in auth type is considered tightening
            return True

        return False

    def _has_new_required_fields(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """Check if new required fields were added to request."""
        if not before or not after:
            return False

        before_required = (
            before.get("request_schema", {}).get("required", [])
            if before.get("request_schema")
            else []
        )
        after_required = (
            after.get("request_schema", {}).get("required", [])
            if after.get("request_schema")
            else []
        )

        new_required = set(after_required) - set(before_required)
        return len(new_required) > 0

    def _has_incompatible_status_change(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """Check for incompatible status code changes."""
        if not before or not after:
            return False

        before_codes = set(before.get("status_codes", []))
        after_codes = set(after.get("status_codes", []))

        # Removed success codes (2xx)
        removed_2xx = [
            code
            for code in before_codes
            if code.startswith("2") and code not in after_codes
        ]
        if removed_2xx:
            return True

        # Removed error handling codes that clients might depend on
        # Only consider 4xx/5xx removals problematic if they're not just additions
        removed_error = before_codes - after_codes
        if removed_error and not removed_error.issubset({"4xx", "5xx"}):
            for code in removed_error:
                if code in ("400", "401", "403", "404", "500"):
                    return True

        return False

    def _has_additive_changes(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """Check for purely additive changes (new fields, new endpoints)."""
        if not before or not after:
            return False

        before_props = self._get_schema_properties(before.get("response_schema"))
        after_props = self._get_schema_properties(after.get("response_schema"))

        if before_props and after_props:
            new_fields = set(after_props.keys()) - set(before_props.keys())
            if new_fields:
                # Check that new fields are optional
                for field in new_fields:
                    required = (
                        after.get("response_schema", {}).get("required", [])
                        if after.get("response_schema")
                        else []
                    )
                    if field in required:
                        return False  # New required field = breaking
                return True

        # Check for new optional query/filter params
        before_req_props = self._get_schema_properties(before.get("request_schema"))
        after_req_props = self._get_schema_properties(after.get("request_schema"))

        if before_req_props and after_req_props:
            new_params = set(after_req_props.keys()) - set(before_req_props.keys())
            if new_params:
                before_required = (
                    before.get("request_schema", {}).get("required", [])
                    if before.get("request_schema")
                    else []
                )
                after_required = (
                    after.get("request_schema", {}).get("required", [])
                    if after.get("request_schema")
                    else []
                )
                # New params are additive only if not required
                if not any(param in after_required for param in new_params):
                    return True

        return False

    def _is_cosmetic_improvement(
        self, before: Optional[Dict], after: Optional[Dict], tags: Set[str]
    ) -> bool:
        """
        Check if change is purely cosmetic or observability improvement.
        Only returns True if we're confident it's safe.
        """
        if not before or not after:
            return False

        # Error schema changes with new fields (but no field removal) = improvement
        if "error-schema" in tags:
            error_before = before.get("error_response_schema")
            error_after = after.get("error_response_schema")

            if error_before and error_after:
                before_props = self._get_schema_properties(error_before)
                after_props = self._get_schema_properties(error_after)

                if before_props and after_props:
                    removed = set(before_props.keys()) - set(after_props.keys())
                    if not removed:  # No fields removed
                        return True

        # Additive status codes (especially for async 202) can be improvement
        before_codes = set(before.get("status_codes", []))
        after_codes = set(after.get("status_codes", []))
        if before_codes and after_codes:
            new_codes = after_codes - before_codes
            removed_codes = before_codes - after_codes
            if new_codes and not removed_codes:
                # Only new codes, no removed = additive
                return True

        return False

    def _has_visible_changes(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """
        Check if there are any visible API changes.
        Returns False if the change is truly internal (no visible impact).
        """
        if not before or not after:
            return True  # Endpoint changes are visible

        # Check if method/path changed (visible)
        if before.get("method") != after.get("method"):
            return True
        if before.get("path") != after.get("path"):
            return True

        # Check if schemas changed (visible)
        before_req_schema = before.get("request_schema")
        after_req_schema = after.get("request_schema")
        if before_req_schema != after_req_schema:
            return True

        before_resp_schema = before.get("response_schema")
        after_resp_schema = after.get("response_schema")
        if before_resp_schema != after_resp_schema:
            return True

        before_error_schema = before.get("error_response_schema")
        after_error_schema = after.get("error_response_schema")
        if before_error_schema != after_error_schema:
            return True

        # Check if auth changed (visible)
        if before.get("auth") != after.get("auth"):
            return True

        # Check if status codes changed (visible)
        if before.get("status_codes") != after.get("status_codes"):
            return True

        # No visible changes detected
        return False

    def _get_schema_properties(self, schema: Optional[Dict]) -> Optional[Dict]:
        """Extract properties from a schema object."""
        if not schema:
            return None
        return schema.get("properties", {}) if isinstance(schema, dict) else None

    def _determine_risk_level(
        self,
        category: ChangeCategory,
        tags: Set[str],
        before: Optional[Dict],
        after: Optional[Dict],
        team_risk: str,
    ) -> RiskLevel:
        """
        Determine the canonical risk level for a change.

        High-risk indicators:
        - BREAKING changes
        - Auth or security-related changes
        - Error schema changes
        - Pagination changes
        """
        # BREAKING is always high risk
        if category == ChangeCategory.BREAKING:
            return RiskLevel.HIGH

        # Auth or error-schema changes are high risk
        if "auth" in tags or "error-schema" in tags:
            return RiskLevel.HIGH

        # Pagination changes are high risk
        if "pagination" in tags:
            return RiskLevel.HIGH

        # DEPRECATION is medium risk
        if category == ChangeCategory.DEPRECATION:
            return RiskLevel.MEDIUM

        # FEATURE can be medium (if it affects core functionality)
        if category == ChangeCategory.FEATURE:
            return RiskLevel.MEDIUM

        # IMPROVEMENT and INTERNAL are low risk
        return RiskLevel.LOW

    def _check_governance_rules(
        self,
        category: ChangeCategory,
        risk_level: RiskLevel,
        team_label: str,
        team_risk: str,
        before: Optional[Dict],
        after: Optional[Dict],
        tags: Set[str],
    ) -> List[GovernanceIssue]:
        """
        Check all governance rules and return any violations.
        """
        issues = []
        team_label_lower = team_label.lower()

        # Rule: BREAKING changes must have deprecation/migration period
        if category == ChangeCategory.BREAKING:
            # Check if there's a deprecation period marker
            if not self._has_deprecation_marker(before, after):
                issues.append(
                    GovernanceIssue(
                        rule_code="BREAKING_WITHOUT_MIGRATION",
                        severity="error",
                        message="BREAKING change lacks explicit deprecation/migration period marker",
                    )
                )

        # Rule: Endpoint/field removal must not be IMPROVEMENT or INTERNAL
        has_removal = after is None or self._has_removed_fields(before, after)
        if has_removal:
            if category in (ChangeCategory.IMPROVEMENT, ChangeCategory.INTERNAL):
                issues.append(
                    GovernanceIssue(
                        rule_code="REMOVAL_MISCLASSIFIED",
                        severity="error",
                        message=f"Endpoint/field removal cannot be {category.value}; must be BREAKING",
                    )
                )
            # Also flag if team mislabeled the removal
            if team_label_lower in ("improvement", "internal"):
                issues.append(
                    GovernanceIssue(
                        rule_code="REMOVAL_MISCLASSIFIED",
                        severity="error",
                        message=f"Team labeled removal as '{team_label_lower}' but removals must be classified as BREAKING",
                    )
                )

        # Rule: Schema widening should not be BREAKING
        if self._has_schema_widened(before, after):
            if category == ChangeCategory.BREAKING:
                issues.append(
                    GovernanceIssue(
                        rule_code="WIDENING_NOT_BREAKING",
                        severity="warning",
                        message="Schema-widening change (new optional fields) should not be BREAKING",
                    )
                )

        # Rule: Misclassified team labels
        team_label_lower = team_label.lower()
        if (
            team_label_lower == "feature"
            and category == ChangeCategory.BREAKING
        ):
            issues.append(
                GovernanceIssue(
                    rule_code="MISCLASSIFIED_FEATURE_BREAKING",
                    severity="error",
                    message="Team classified as 'feature' but inferred as BREAKING change",
                )
            )

        if (
            team_label_lower == "improvement"
            and category == ChangeCategory.BREAKING
        ):
            issues.append(
                GovernanceIssue(
                    rule_code="MISCLASSIFIED_IMPROVEMENT_BREAKING",
                    severity="error",
                    message="Team classified as 'improvement' but inferred as BREAKING change",
                )
            )

        # Rule: Risk level coherence
        if risk_level == RiskLevel.HIGH and team_risk == "low":
            issues.append(
                GovernanceIssue(
                    rule_code="RISK_LEVEL_MISMATCH_HIGH",
                    severity="warning",
                    message=f"High-risk {category.value} change reported as 'low' risk",
                )
            )

        if category == ChangeCategory.BREAKING and team_risk == "low":
            issues.append(
                GovernanceIssue(
                    rule_code="BREAKING_LOW_RISK",
                    severity="error",
                    message="BREAKING change cannot be low risk",
                )
            )

        return issues

    def _has_deprecation_marker(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """Check if change includes a deprecation marker."""
        if not after:
            return False

        # Check for explicit deprecation flag
        if after.get("deprecated") is True:
            return True

        # Check for deprecation in response schema
        response_schema = after.get("response_schema", {})
        if isinstance(response_schema, dict):
            if response_schema.get("deprecated") is True:
                return True

        return False

    def _has_schema_widened(
        self, before: Optional[Dict], after: Optional[Dict]
    ) -> bool:
        """Check if schema was widened (backward compatible)."""
        if not before or not after:
            return False

        before_props = self._get_schema_properties(before.get("response_schema"))
        after_props = self._get_schema_properties(after.get("response_schema"))

        if before_props and after_props:
            new_fields = set(after_props.keys()) - set(before_props.keys())
            removed_fields = set(before_props.keys()) - set(after_props.keys())

            # Schema widening: new optional fields, no removals
            if new_fields and not removed_fields:
                after_required = (
                    after.get("response_schema", {}).get("required", [])
                    if after.get("response_schema")
                    else []
                )
                if not any(field in after_required for field in new_fields):
                    return True

        return False

    def _build_reasoning(
        self,
        before: Optional[Dict],
        after: Optional[Dict],
        tags: Set[str],
    ) -> Dict[str, Any]:
        """Build detailed reasoning for the classification."""
        reasoning = {"analysis": []}

        if before is None and after is not None:
            reasoning["analysis"].append("New endpoint added")
        elif after is None and before is not None:
            reasoning["analysis"].append("Endpoint removed (breaking)")
        else:
            if self._has_removed_fields(before, after):
                reasoning["analysis"].append("Fields removed from response (breaking)")

            if self._has_narrowed_types(before, after):
                reasoning["analysis"].append("Types narrowed or enums restricted (breaking)")

            if self._has_auth_tightened(before, after):
                reasoning["analysis"].append("Authentication requirements tightened (breaking)")

            if self._has_additive_changes(before, after):
                reasoning["analysis"].append("New optional fields or query parameters added")

            if "auth" in tags:
                reasoning["analysis"].append("Security-related change (high risk)")

            if "error-schema" in tags:
                reasoning["analysis"].append("Error response structure change")

        reasoning["tags"] = list(tags)
        return reasoning


def load_changes(filepath: Path) -> List[Dict[str, Any]]:
    """Load API changes from JSON file."""
    with open(filepath, "r") as f:
        return json.load(f)


def save_report(filepath: Path, results: List[ClassificationResult]) -> None:
    """Save classification report to JSON file."""
    report = {
        "summary": {
            "total_changes": len(results),
            "by_category": {},
            "by_risk_level": {},
            "governance_issues": [],
        },
        "changes": [result.to_dict() for result in results],
    }

    # Compute summary statistics
    categories = {}
    risk_levels = {}
    all_issues = []

    for result in results:
        # Count by category
        cat = result.canonical_category
        categories[cat] = categories.get(cat, 0) + 1

        # Count by risk level
        risk = result.canonical_risk_level
        risk_levels[risk] = risk_levels.get(risk, 0) + 1

        # Collect governance issues
        for issue in result.governance_issues:
            all_issues.append(
                {
                    "change_id": result.id,
                    "rule_code": issue.rule_code,
                    "severity": issue.severity,
                    "message": issue.message,
                }
            )

    report["summary"]["by_category"] = categories
    report["summary"]["by_risk_level"] = risk_levels
    report["summary"]["governance_issues"] = all_issues

    with open(filepath, "w") as f:
        json.dump(report, f, indent=2)


def print_summary(results: List[ClassificationResult]) -> None:
    """Print human-readable summary to stdout."""
    print("\n" + "=" * 80)
    print("API CHANGE CLASSIFICATION REPORT")
    print("=" * 80)

    # Count statistics
    categories = {}
    risk_levels = {}
    errors = []
    warnings = []

    for result in results:
        cat = result.canonical_category
        categories[cat] = categories.get(cat, 0) + 1

        risk = result.canonical_risk_level
        risk_levels[risk] = risk_levels.get(risk, 0) + 1

        for issue in result.governance_issues:
            if issue.severity == "error":
                errors.append((result.id, issue))
            elif issue.severity == "warning":
                warnings.append((result.id, issue))

    print(f"\nTotal Changes: {len(results)}")
    print("\nBy Category:")
    for cat, count in sorted(categories.items()):
        print(f"  {cat}: {count}")

    print("\nBy Risk Level:")
    for risk in ["high", "medium", "low"]:
        count = risk_levels.get(risk, 0)
        if count > 0:
            print(f"  {risk.upper()}: {count}")

    if errors:
        print(f"\n⚠️  GOVERNANCE VIOLATIONS ({len(errors)}):")
        for change_id, issue in errors:
            print(f"  [{issue.rule_code}] {change_id}: {issue.message}")

    if warnings:
        print(f"\n⚠️  WARNINGS ({len(warnings)}):")
        for change_id, issue in warnings:
            print(f"  [{issue.rule_code}] {change_id}: {issue.message}")

    if not errors and not warnings:
        print("\n✓ No governance violations detected.")

    print("\n" + "=" * 80 + "\n")

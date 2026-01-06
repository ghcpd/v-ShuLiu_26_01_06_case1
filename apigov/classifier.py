"""Core classification logic for API changes."""
from typing import Dict, Any, List
from .types import Category, normalize_risk
from . import rules


DEFAULT_RULES = {
    "REMOVAL": "R001",
    "TYPE_CHANGE": "R002",
    "AUTH_BREAK": "R003",
    "STATUS_CODE_CHANGE": "R004",
    "ADDITIVE_STATUS": "R005",
    "REMOVAL_DEPRECATED": "R006",
    "MISSING_DEPRECATION": "R007",
}


def classify_change(change: Dict[str, Any]) -> Dict[str, Any]:
    before = change.get("before")
    after = change.get("after")
    tags = change.get("tags") or []
    team_label = (change.get("team_label") or "").lower()
    team_risk = (change.get("risk_level") or "").lower()

    findings: List[str] = []
    rule_ids: List[str] = []
    policy_violations: List[str] = []

    # Default category
    category = None

    # Endpoint removal
    if rules.has_removed_endpoint(change):
        category = Category.BREAKING
        # removed endpoint
        rule_ids.append(DEFAULT_RULES["REMOVAL"])
        # if endpoint removal doesn't show prior deprecation, flag violation
        before_deprecated = bool((before or {}).get("deprecated") is True)
        if before_deprecated:
            rule_ids.append(DEFAULT_RULES["REMOVAL_DEPRECATED"])
        else:
            policy_violations.append("ENDPOINT_REMOVAL_WITHOUT_DEPRECATION")

    # Field removals
    elif before and after:
        removed_fields = rules.detect_removed_fields(before, after)
        if removed_fields:
            category = Category.BREAKING
            rule_ids.append(DEFAULT_RULES["REMOVAL"])
            # if those fields were deprecated in before, we mark REMOVAL_DEPRECATED
            b_props = (before.get("response_schema") or {}).get("properties") or {}
            for f in removed_fields:
                if b_props.get(f, {}).get("deprecated"):
                    rule_ids.append(DEFAULT_RULES["REMOVAL_DEPRECATED"])
                else:
                    policy_violations.append(f"FIELD_REMOVAL_{f}_WITHOUT_DEPRECATION")

        # Type changes in response
        type_changes = rules.response_type_changed(before, after)
        if type_changes:
            category = Category.BREAKING
            rule_ids.append(DEFAULT_RULES["TYPE_CHANGE"])
            policy_violations.append("RESPONSE_TYPE_CHANGED")

        # Auth tightened
        if rules.auth_tightened(before, after):
            category = Category.BREAKING
            rule_ids.append(DEFAULT_RULES["AUTH_BREAK"])
            policy_violations.append("AUTH_REQUIREMENT_TIGHTENED")

        # Status code diffs
        sc_cfg = rules.status_codes_changed(before, after)
        if sc_cfg.get("added") or sc_cfg.get("removed"):
            rule_ids.append(DEFAULT_RULES["STATUS_CODE_CHANGE"])
            if rules.is_additive_status_change(sc_cfg):
                rule_ids.append(DEFAULT_RULES["ADDITIVE_STATUS"])
                # additive successes should not be breaking
                if category is None:
                    category = Category.FEATURE
            else:
                # removed success or non-additive change may be breaking
                if sc_cfg.get("removed"):
                    category = Category.BREAKING
                    policy_violations.append("STATUS_CODE_REMOVED")

    # Additive / new endpoints or properties
    if category is None:
        if before is None and after is not None:
            # new endpoint
            category = Category.FEATURE
        else:
            # default to improvement if only additive properties added
            # detect added properties
            if before and after:
                added_props = rules.detect_added_properties(before, after)
                if added_props:
                    # if it's error-schema or observability, treat as IMPROVEMENT
                    if any(t in ["error-schema", "observability"] for t in tags):
                        category = Category.IMPROVEMENT
                    else:
                        category = Category.FEATURE
                else:
                    # no structural change detected -> INTERNAL or IMPROVEMENT
                    if "internal" in (change.get("tags") or []):
                        category = Category.INTERNAL
                    elif is_deprecation(change):
                        category = Category.DEPRECATION
                    else:
                        category = Category.IMPROVEMENT
            else:
                category = Category.IMPROVEMENT

    # Normalize risk and enforce tag-driven risk bumps
    normalized_risk = normalize_risk(team_risk)
    if normalized_risk == "low" and ("auth" in tags or "error-schema" in tags):
        # bump one level to medium
        normalized_risk = "medium"

    # If category is BREAKING, ensure deprecation or migration period is noted
    if category == Category.BREAKING:
        if not (is_deprecation(change) or any(r == DEFAULT_RULES["REMOVAL_DEPRECATED"] for r in rule_ids)):
            policy_violations.append("BREAKING_WITHOUT_MIGRATION_OR_DEPRECATION")

    # Detect misclassifications versus team label
    misclassified = False
    if team_label:
        mapped = team_label.strip().lower()
        # quick mapping
        label_map = {
            "breaking": Category.BREAKING,
            "feature": Category.FEATURE,
            "improvement": Category.IMPROVEMENT,
            "deprecation": Category.DEPRECATION,
            "internal": Category.INTERNAL,
        }
        team_cat = label_map.get(mapped)
        if team_cat and team_cat != category:
            misclassified = True
            findings.append(f"team_label '{team_label}' does not match inferred category {category.value}")

    # Category vs risk coherency
    if category == Category.BREAKING and normalized_risk == "low":
        findings.append("Breaking change reported as low risk")
        policy_violations.append("RISK_INCONSISTENT_WITH_BREAKING")

    result = {
        "id": change.get("id"),
        "summary": change.get("summary"),
        "category": category.value,
        "normalized_risk": normalized_risk,
        "team_label": change.get("team_label"),
        "team_risk": change.get("risk_level"),
        "rule_ids": sorted(set(rule_ids)),
        "policy_violations": sorted(set(policy_violations)),
        "misclassified": misclassified,
        "findings": findings,
    }
    return result


def is_deprecation(change: Dict[str, Any]) -> bool:
    return change.get("after") and change.get("after").get("deprecated") is True

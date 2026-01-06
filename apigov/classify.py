from enum import Enum
from typing import Any, Dict, List, Optional, Set


class Category(str, Enum):
    BREAKING = "BREAKING"
    FEATURE = "FEATURE"
    IMPROVEMENT = "IMPROVEMENT"
    DEPRECATION = "DEPRECATION"
    INTERNAL = "INTERNAL"


class RuleID:
    ENDPOINT_REMOVED = "policy.endpoint_removed"
    FIELD_REMOVED = "policy.field_removed"
    TYPE_CHANGED = "policy.type_changed"
    AUTH_TIGHTENED = "policy.auth_tightened"
    ADDED_OPTIONAL_FIELD = "info.added_optional_field"
    ADDED_STATUS_CODE = "info.added_status_code"
    DEPRECATION_FLAG = "info.deprecation_flagged"
    HIGH_RISK_TAG = "info.high_risk_tag"
    BREAKING_MISSING_DEPRECATION = "policy.breaking_missing_deprecation"
    INVALID_INPUT = "error.invalid_input"


RISK_MAP = {"low": "LOW", "medium": "MEDIUM", "high": "HIGH"}
HIGH_RISK_TAGS = {"auth", "error-schema"}


def _schema_properties(schema: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not schema or not isinstance(schema, dict):
        return {}
    return schema.get("properties", {})


def _schema_required(schema: Optional[Dict[str, Any]]) -> Set[str]:
    if not schema or not isinstance(schema, dict):
        return set()
    return set(schema.get("required", []))


def classify_change(change: Dict[str, Any]) -> Dict[str, Any]:
    """Classify a single change and produce governance notes.

    The decision logic is intentionally conservative: when in doubt we surface a
    higher-impact category and attach rule ids explaining why.
    """
    CATEGORY_PRIORITY = {
        Category.BREAKING: 50,
        Category.DEPRECATION: 40,
        Category.FEATURE: 30,
        Category.IMPROVEMENT: 20,
        Category.INTERNAL: 10,
    }

    def escalate_category(target: Dict[str, Any], new_cat: Category) -> None:
        """Set or escalate the category on the result according to priority."""
        current = target.get("category")
        if current is None:
            target["category"] = new_cat
            return
        # compare priority (support either Enum or string)
        cur_enum = current if isinstance(current, Category) else Category(current)
        if CATEGORY_PRIORITY[new_cat] > CATEGORY_PRIORITY[cur_enum]:
            target["category"] = new_cat

    result: Dict[str, Any] = {
        "id": change.get("id"),
        "summary": change.get("summary"),
        "team_label": change.get("team_label"),
        "team_risk": change.get("risk_level"),
        "tags": change.get("tags", []),
        "category": None,
        "normalized_risk": RISK_MAP.get((change.get("risk_level") or "").lower(), "UNKNOWN"),
        "rules_triggered": [],
        "reasons": [],
        "policy_violations": [],
    }

    before = change.get("before")
    after = change.get("after")

    # quick invalid input guard
    if before is None and after is None:
        result["category"] = Category.INTERNAL
        result["reasons"].append("no before/after data provided")
        result["rules_triggered"].append(RuleID.INVALID_INPUT)
        return result

    # endpoint removal
    if after is None:
        # removed endpoint -> breaking unless this is a documented deprecation on before
        result["category"] = Category.BREAKING
        result["rules_triggered"].append(RuleID.ENDPOINT_REMOVED)
        # check whether before explicitly marked deprecated
        if before and before.get("deprecated"):
            result["reasons"].append("endpoint removed but was previously marked deprecated")
            result["rules_triggered"].append(RuleID.DEPRECATION_FLAG)
        else:
            result["policy_violations"].append(
                {
                    "rule": RuleID.ENDPOINT_REMOVED,
                    "explanation": "Endpoint removal without prior deprecation or migration plan",
                }
            )
        # escalate risk for removals
        result["normalized_risk"] = "HIGH"
        return result

    # new endpoint (before is None)
    if before is None:
        result["category"] = Category.FEATURE
        result["reasons"].append("new endpoint added")
        # tags like auth or error-schema make new endpoints more sensitive
        if any(t in HIGH_RISK_TAGS for t in result["tags"]):
            result["rules_triggered"].append(RuleID.HIGH_RISK_TAG)
            if result["normalized_risk"] == "LOW":
                result["reasons"].append("team reported low risk but tags imply higher sensitivity")
        return result

    # compare auth changes
    if before.get("auth") != after.get("auth"):
        # detect tightening: required flag changed from False->True or type change from apiKey->oauth2
        before_auth = before.get("auth") or {}
        after_auth = after.get("auth") or {}
        tightened = False
        if before_auth.get("required") is False and after_auth.get("required") is True:
            tightened = True
        if before_auth.get("type") != after_auth.get("type"):
            tightened = True
        if tightened:
            escalate_category(result, Category.BREAKING)
            result["rules_triggered"].append(RuleID.AUTH_TIGHTENED)
            result["reasons"].append("authentication tightened or changed in an incompatible way")
            # auth-sensitive changes are high-risk by default
            result["normalized_risk"] = "HIGH"

    # status code changes
    before_codes = set(before.get("status_codes", []))
    after_codes = set(after.get("status_codes", []))
    added_codes = after_codes - before_codes
    removed_codes = before_codes - after_codes

    # if success-family codes removed (2xx -> non 2xx) or removed entirely -> breaking
    def is_success(code_str: str) -> bool:
        return code_str and code_str.isdigit() and code_str.startswith("2")

    removed_success = [c for c in removed_codes if is_success(c)]
    added_success = [c for c in added_codes if is_success(c)]

    if removed_success:
        result["category"] = Category.BREAKING
        result["rules_triggered"].append(RuleID.ENDPOINT_REMOVED)
        result["reasons"].append("removed success status code(s): %s" % (",".join(removed_success)))

    if added_success:
        # adding a new 2xx is usually additive and should not be breaking
        result["rules_triggered"].append(RuleID.ADDED_STATUS_CODE)
        result["reasons"].append("added success status code(s): %s" % (",".join(added_success)))

    # schema comparisons (response/request/error)
    schema_kinds = ["response_schema", "request_schema", "error_response_schema"]
    for kind in schema_kinds:
        b_schema = before.get(kind)
        a_schema = after.get(kind)
        b_props = _schema_properties(b_schema)
        a_props = _schema_properties(a_schema)
        b_required = _schema_required(b_schema)
        a_required = _schema_required(a_schema)

        # removed fields
        for prop in set(b_props) - set(a_props):
            # if property had deprecated flag before, allow but still mark as breaking info
            prop_meta = b_props.get(prop, {})
            if prop_meta.get("deprecated"):
                result["rules_triggered"].append(RuleID.FIELD_REMOVED)
                result["reasons"].append(f"removed deprecated field '{prop}' in {kind}")
                # treat as breaking but with deprecation justification
                escalate_category(result, Category.BREAKING)
                result["rules_triggered"].append(RuleID.DEPRECATION_FLAG)
            else:
                escalate_category(result, Category.BREAKING)
                result["rules_triggered"].append(RuleID.FIELD_REMOVED)
                result["reasons"].append(f"removed field '{prop}' in {kind}")
                result["policy_violations"].append(
                    {
                        "rule": RuleID.FIELD_REMOVED,
                        "explanation": f"Field '{prop}' was removed from {kind} without prior deprecation",
                    }
                )

        # added fields
        for prop in set(a_props) - set(b_props):
            # if added field is required -> breaking (clients must send/accept it)
            if prop in a_required and prop not in b_required:
                escalate_category(result, Category.BREAKING)
                result["rules_triggered"].append(RuleID.TYPE_CHANGED)
                result["reasons"].append(f"new required field '{prop}' in {kind}")
            else:
                escalate_category(result, Category.FEATURE)
                result["rules_triggered"].append(RuleID.ADDED_OPTIONAL_FIELD)
                result["reasons"].append(f"added optional field '{prop}' in {kind}")

        # type changes
        for prop in set(a_props).intersection(b_props):
            b_type = b_props.get(prop, {}).get("type")
            a_type = a_props.get(prop, {}).get("type")
            if b_type and a_type and b_type != a_type:
                # type change is breaking in most cases
                escalate_category(result, Category.BREAKING)
                result["rules_triggered"].append(RuleID.TYPE_CHANGED)
                result["reasons"].append(f"type changed for '{prop}' in {kind}: {b_type} -> {a_type}")

        # required field tightening
        for prop in a_required - b_required:
            escalate_category(result, Category.BREAKING)
            result["rules_triggered"].append(RuleID.TYPE_CHANGED)
            result["reasons"].append(f"field '{prop}' became required in {kind}")

    # decide default category if still unset
    if result.get("category") is None:
        # prefer IMPROVEMENT if teams labeled it that way, otherwise feature for additive
        team_label = (change.get("team_label") or "").lower()
        if team_label == "improvement":
            result["category"] = Category.IMPROVEMENT
        elif team_label == "deprecation":
            result["category"] = Category.DEPRECATION
        elif team_label == "internal":
            result["category"] = Category.INTERNAL
        else:
            result["category"] = Category.FEATURE

    # governance: every BREAKING must have a deprecation/migration note or be flagged
    if result["category"] == Category.BREAKING:
        # recognized deprecation: before or after marked deprecated or a removed field had deprecation
        has_deprecation = False
        if before.get("deprecated") or after.get("deprecated"):
            has_deprecation = True
        # or any rule flagged deprecation
        if RuleID.DEPRECATION_FLAG in result["rules_triggered"]:
            has_deprecation = True
        if not has_deprecation:
            result["policy_violations"].append(
                {
                    "rule": RuleID.BREAKING_MISSING_DEPRECATION,
                    "explanation": "Breaking change without an attached deprecation/migration window",
                }
            )

    # tag-driven risk nudges
    if any(t in HIGH_RISK_TAGS for t in result["tags"]):
        if result["normalized_risk"] == "LOW":
            result["policy_violations"].append(
                {
                    "rule": RuleID.HIGH_RISK_TAG,
                    "explanation": "Change uses sensitive tags (auth/error-schema) but was reported as low risk",
                }
            )

    # team label coherence checks (misclassification)
    label_lower = (change.get("team_label") or "").lower()
    if label_lower == "feature" and result["category"] == Category.BREAKING:
        result["reasons"].append("team labeled as 'feature' but change is classified BREAKING")
        result["policy_violations"].append(
            {
                "rule": "misclassification.feature_is_breaking",
                "explanation": "Team labeled as feature, rules infer breaking behavior",
            }
        )

    if label_lower in ("internal",) and result["category"] == Category.BREAKING:
        result["policy_violations"].append(
            {
                "rule": "misclassification.internal_is_breaking",
                "explanation": "Change marked internal but appears to break client contracts",
            }
        )

    return result


def run_classification(changes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    report = []
    for c in changes:
        report.append(classify_change(c))
    return report

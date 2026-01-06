from enum import Enum
from typing import Any, Dict, List, Optional, Set


class Category(str, Enum):
    BREAKING = "BREAKING"
    FEATURE = "FEATURE"
    IMPROVEMENT = "IMPROVEMENT"
    DEPRECATION = "DEPRECATION"
    INTERNAL = "INTERNAL"


# governance rule identifiers
RULE_REMOVE_ENDPOINT = "R-REMOVE-ENDPOINT"
RULE_REMOVE_FIELD = "R-REMOVE-FIELD"
RULE_NEW_REQUIRED = "R-NEW-REQUIRED"
RULE_NARROW_ENUM = "R-NARROW-ENUM"
RULE_STATUS_CODE_SHIFT = "R-STATUS-CODE-SHIFT"
RULE_AUTH_SENSITIVE = "R-AUTH-SENSITIVE"
RULE_ERROR_SCHEMA = "R-ERROR-SCHEMA"

POLICY_BREAKING_NO_DEPRECATION = "P-BREAKING-WITHOUT-DEPRECATION"


def normalize_risk(risk: Optional[str], tags: List[str]) -> str:
    if not risk:
        base = "medium"
    else:
        base = risk.lower()
        if base not in ("low", "medium", "high"):
            base = "medium"

    # bump risk for sensitive tags
    if "auth" in tags or "error-schema" in tags:
        if base == "low":
            base = "medium"
        elif base == "medium":
            base = "high"
    return base


def _status_families(codes: List[int]) -> Set[int]:
    families = set()
    for c in codes:
        try:
            code = int(str(c).strip())
        except Exception:
            continue
        families.add(code // 100)
    return families


def _schema_fields(schema: Optional[Dict[str, Any]]) -> Set[str]:
    if not schema:
        return set()
    props = schema.get("properties") or {}
    return set(props.keys())


def _required_fields(schema: Optional[Dict[str, Any]]) -> Set[str]:
    if not schema:
        return set()
    return set(schema.get("required") or [])


def _enum_map(schema: Optional[Dict[str, Any]]) -> Dict[str, List[Any]]:
    if not schema:
        return {}
    props = schema.get("properties") or {}
    enums = {}
    for k, v in props.items():
        if isinstance(v, dict) and "enum" in v:
            enums[k] = v["enum"]
    return enums


def classify_change(change: Dict[str, Any]) -> Dict[str, Any]:
    # required fields in change: id, summary, before, after, team_label, risk_level, tags
    result = {
        "id": change.get("id"),
        "summary": change.get("summary"),
        "team_label": change.get("team_label"),
        "team_risk": change.get("risk_level"),
        "tags": change.get("tags") or [],
        "canonical_category": None,
        "normalized_risk": None,
        "rule_ids": [],
        "policy_violations": [],
        "reasons": [],
        "misclassified": False,
    }

    before = change.get("before")
    after = change.get("after")
    tags = result["tags"]

    norm_risk = normalize_risk(change.get("risk_level"), tags)
    result["normalized_risk"] = norm_risk

    # quick checks
    # 1) removed endpoint
    if before and not after:
        result["canonical_category"] = Category.BREAKING
        result["rule_ids"].append(RULE_REMOVE_ENDPOINT)
        result["reasons"].append("Endpoint removed")
        # Enforcement: check for deprecation info
        if not change.get("deprecation"):
            result["policy_violations"].append(POLICY_BREAKING_NO_DEPRECATION)
            result["reasons"].append("Breaking change without declared deprecation/migration period")

    else:
        # Not an endpoint removal. Compare schemas for breaking indications.
        # Status codes
        before_codes = (before.get("status_codes") if before else []) or []
        after_codes = (after.get("status_codes") if after else []) or []
        if before_codes and after_codes:
            before_fams = _status_families(before_codes)
            after_fams = _status_families(after_codes)
            # If all 2xx before and no 2xx after, it's breaking
            if 2 in before_fams and 2 not in after_fams:
                result["canonical_category"] = Category.BREAKING
                result["rule_ids"].append(RULE_STATUS_CODE_SHIFT)
                result["reasons"].append("Previously successful responses no longer return 2xx status codes")

            # If new 2xx status code is added, that's generally additive (FEATURE)
            try:
                before_code_set = set(int(str(x).strip()) for x in before_codes)
                after_code_set = set(int(str(x).strip()) for x in after_codes)
            except Exception:
                before_code_set = set()
                after_code_set = set()
            added_codes = after_code_set - before_code_set
            if any((c // 100) == 2 for c in added_codes):
                # Do not downgrade a breaking finding
                if result["canonical_category"] is None:
                    result["canonical_category"] = Category.FEATURE
                result.setdefault("reasons", []).append(f"Added success status codes: {sorted(list(added_codes))}")

        # Schema fields (response)
        b_resp = (before.get("response_schema") if before else None)
        a_resp = (after.get("response_schema") if after else None)

        b_fields = _schema_fields(b_resp)
        a_fields = _schema_fields(a_resp)

        removed_fields = b_fields - a_fields
        added_fields = a_fields - b_fields

        if removed_fields:
            result.setdefault("rule_ids", []).append(RULE_REMOVE_FIELD)
            result.setdefault("reasons", []).append(f"Removed fields: {sorted(list(removed_fields))}")
            result["canonical_category"] = Category.BREAKING

        # New required fields (response)
        b_req = _required_fields(b_resp)
        a_req = _required_fields(a_resp)
        new_required = a_req - b_req
        if new_required:
            result.setdefault("rule_ids", []).append(RULE_NEW_REQUIRED)
            result.setdefault("reasons", []).append(f"New required fields: {sorted(list(new_required))}")
            result["canonical_category"] = Category.BREAKING

        # Narrowing enums (response)
        b_enums = _enum_map(b_resp)
        a_enums = _enum_map(a_resp)
        for k, b_vals in b_enums.items():
            a_vals = a_enums.get(k)
            if a_vals is not None and set(a_vals) < set(b_vals):
                result.setdefault("rule_ids", []).append(RULE_NARROW_ENUM)
                result.setdefault("reasons", []).append(f"Enum for field '{k}' narrowed")
                result["canonical_category"] = Category.BREAKING

        # Schema fields (request)
        b_req_schema = (before.get("request_schema") if before else None)
        a_req_schema = (after.get("request_schema") if after else None)
        b_req_fields = _schema_fields(b_req_schema)
        a_req_fields = _schema_fields(a_req_schema)
        removed_req_fields = b_req_fields - a_req_fields
        added_req_fields = a_req_fields - b_req_fields

        if removed_req_fields:
            result.setdefault("rule_ids", []).append(RULE_REMOVE_FIELD)
            result.setdefault("reasons", []).append(f"Removed request fields: {sorted(list(removed_req_fields))}")
            result["canonical_category"] = Category.BREAKING

        # New required fields (request)
        b_req_req = _required_fields(b_req_schema)
        a_req_req = _required_fields(a_req_schema)
        new_required_req = a_req_req - b_req_req
        if new_required_req:
            result.setdefault("rule_ids", []).append(RULE_NEW_REQUIRED)
            result.setdefault("reasons", []).append(f"New required request fields: {sorted(list(new_required_req))}")
            result["canonical_category"] = Category.BREAKING

        # If none of the above detected breaking, consider additive/widening
        if result["canonical_category"] is None:
            # new endpoint (before null) or new response/request fields
            if added_fields or added_req_fields or (after and not before):
                result["canonical_category"] = Category.FEATURE
                if added_fields:
                    result.setdefault("reasons", []).append(f"Added response fields: {sorted(list(added_fields))}")
                if added_req_fields:
                    result.setdefault("reasons", []).append(f"Added request fields: {sorted(list(added_req_fields))}")
            else:
                # If tags suggest a deprecation
                if "deprecation" in (after or {}):
                    result["canonical_category"] = Category.DEPRECATION
                else:
                    result["canonical_category"] = Category.IMPROVEMENT

    # tag-based rules (increase risk or mark specific rules)
    if "auth" in tags:
        result.setdefault("rule_ids", []).append(RULE_AUTH_SENSITIVE)
        result.setdefault("reasons", []).append("Change touches auth-related behavior")
    if "error-schema" in tags:
        result.setdefault("rule_ids", []).append(RULE_ERROR_SCHEMA)
        result.setdefault("reasons", []).append("Change touches error schema")

    # Determine misclassification between team_label and canonical
    team_label = (change.get("team_label") or "").lower()
    cat = result["canonical_category"]
    if team_label:
        if team_label in ("feature", "improvement") and cat == Category.BREAKING:
            result["misclassified"] = True
            result.setdefault("reasons", []).append(
                f"Team labeled as '{team_label}' but rule-inferred category is '{cat}'"
            )
        # If team says 'internal' but we detect endpoint removal, it's also suspicious
        if team_label == "internal" and cat == Category.BREAKING:
            result["misclassified"] = True
            result.setdefault("reasons", []).append("Internal change classified as breaking")

    # Risk coherence checks
    norm = result["normalized_risk"]
    if cat == Category.BREAKING and norm == "low":
        result.setdefault("policy_violations", []).append("P-LOW-RISK-BREAKING")
        result.setdefault("reasons", []).append("Breaking change declared as low risk")
    if (RULE_AUTH_SENSITIVE in result.get("rule_ids", [])) and norm == "low":
        result.setdefault("policy_violations", []).append("P-LOW-RISK-AUTH")
        result.setdefault("reasons", []).append("Auth-sensitive change declared as low risk")

    return result


def classify_all(changes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for c in changes:
        out.append(classify_change(c))
    return out

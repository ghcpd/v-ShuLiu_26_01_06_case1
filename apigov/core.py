import json
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class Category(str, Enum):
    BREAKING = "BREAKING"
    FEATURE = "FEATURE"
    IMPROVEMENT = "IMPROVEMENT"
    DEPRECATION = "DEPRECATION"
    INTERNAL = "INTERNAL"
    UNKNOWN = "UNKNOWN"


# Governance rule identifiers
RULES = {
    "R1": "remove-endpoint-or-field",
    "R2": "new-required-field",
    "R3": "status-code-incompatible-change",
    "R4": "auth-behavior-change",
    "R5": "widening-ok",
    "R6": "breaking-missing-deprecation",
    "R7": "high-risk-tag",
    "R8": "malformed-input",
}


def normalize_risk(risk: Optional[str], tags: List[str]) -> str:
    if not risk:
        base = "UNKNOWN"
    else:
        r = risk.strip().lower()
        if r in ("low", "l"):
            base = "LOW"
        elif r in ("medium", "med", "m"):
            base = "MEDIUM"
        elif r in ("high", "h"):
            base = "HIGH"
        else:
            base = "UNKNOWN"
    # tags that increase baseline
    if any(t in ("auth", "error-schema", "security") for t in tags):
        if base == "LOW":
            return "MEDIUM"
        if base == "UNKNOWN":
            return "MEDIUM"
        # MEDIUM/HIGH remain
    return base


def _schema_props(schema: Dict[str, Any]) -> Tuple[set, set]:
    props = set()
    required = set()
    if not schema:
        return props, required
    p = schema.get("properties") or {}
    props = set(p.keys())
    required = set(schema.get("required") or [])
    return props, required


def classify_change(change: Dict[str, Any]) -> Dict[str, Any]:
    """Classify a single change dict and return a report fragment."""
    report: Dict[str, Any] = {
        "id": change.get("id"),
        "summary": change.get("summary"),
        "team_label": change.get("team_label"),
        "team_risk": change.get("risk_level"),
        "tags": change.get("tags") or [],
        "category": Category.UNKNOWN.value,
        "normalized_risk": normalize_risk(change.get("risk_level"), change.get("tags") or []),
        "triggered_rules": [],
        "policy_violations": [],
        "reasons": [],
        "misclassified": False,
    }

    # Basic validation
    if not change.get("id"):
        report["category"] = Category.UNKNOWN.value
        report["triggered_rules"].append(RULES["R8"])
        report["reasons"].append("missing or empty 'id' field")
        report["policy_violations"].append(RULES["R8"])
        return report

    before = change.get("before")
    after = change.get("after")
    tags = report["tags"]

    # Removal of endpoint
    if before is not None and after is None:
        report["category"] = Category.BREAKING.value
        report["triggered_rules"].append(RULES["R1"])
        report["reasons"].append("endpoint removed")
        # BREAKING must have deprecation/migration info
        meta = change.get("metadata") or {}
        if not meta.get("deprecation") and not meta.get("migration"):
            report["policy_violations"].append(RULES["R6"])
            report["reasons"].append("breaking change without deprecation/migration period")
        # risk bump
        report["normalized_risk"] = "HIGH"

        # team label consistency
        if (change.get("team_label") or "").lower() in ("improvement", "feature", "internal"):
            report["misclassified"] = True
            report["reasons"].append("team labeled removal as non-breaking")
        return report

    # If both present, compare schemas/status codes/auth
    # Status code analysis (be permissive about types: allow strings)
    def _norm_status_codes(xs):
        out = set()
        for v in (xs or []):
            try:
                out.add(int(v))
            except Exception:
                # ignore non-numeric or malformed entries
                continue
        return out

    before_codes = _norm_status_codes(before.get("status_codes") if before else None)
    after_codes = _norm_status_codes(after.get("status_codes") if after else None)
    # If a previously successful 2xx code is removed and no equivalent provided -> breaking
    removed_2xx = {c for c in before_codes if 200 <= c < 300 and c not in after_codes}
    added_2xx = {c for c in after_codes if 200 <= c < 300 and c not in before_codes}
    if removed_2xx and not added_2xx:
        report["category"] = Category.BREAKING.value
        report["triggered_rules"].append(RULES["R3"])
        report["reasons"].append(f"removed successful status codes: {sorted(removed_2xx)}")

    # Auth changes
    before_auth = bool(before.get("auth_required")) if before else False
    after_auth = bool(after.get("auth_required")) if after else False
    if before_auth != after_auth:
        report["triggered_rules"].append(RULES["R4"])
        report["reasons"].append(f"auth_required: {before_auth} -> {after_auth}")
        # introducing auth is breaking for clients
        if after_auth and not before_auth:
            report["category"] = Category.BREAKING.value
            report["reasons"].append("introduced authentication requirement")
            report["normalized_risk"] = "HIGH"

    # Schema property-level checks (request and response)
    for side in ("request_schema", "response_schema"):
        b_schema = (before or {}).get(side) or {}
        a_schema = (after or {}).get(side) or {}
        b_props, b_required = _schema_props(b_schema)
        a_props, a_required = _schema_props(a_schema)

        # removed fields
        removed = b_props - a_props
        if removed:
            report["triggered_rules"].append(RULES["R1"])
            report["reasons"].append(f"removed fields from {side}: {sorted(removed)}")
            report["category"] = Category.BREAKING.value
            report["normalized_risk"] = "HIGH"

        # new required fields
        new_required = (a_required - b_required) & a_props
        if new_required:
            report["triggered_rules"].append(RULES["R2"])
            report["reasons"].append(f"new required fields in {side}: {sorted(new_required)}")
            report["category"] = Category.BREAKING.value
            report["normalized_risk"] = "HIGH"

        # additive optional fields -> widening
        added_optional = (a_props - b_props) - (a_required)
        if added_optional and report["category"] != Category.BREAKING.value:
            report["triggered_rules"].append(RULES["R5"])
            report["reasons"].append(f"added optional fields to {side}: {sorted(added_optional)}")
            # prefer FEATURE for additive capabilities
            report["category"] = Category.FEATURE.value

    # If no strong signal yet, infer from team_label and tags
    if report["category"] == Category.UNKNOWN.value:
        t = (change.get("team_label") or "").lower()
        if t in ("breaking", "breaking-change"):
            report["category"] = Category.BREAKING.value
        elif t in ("feature", "feat"):
            report["category"] = Category.FEATURE.value
        elif t in ("improvement", "improve"):
            report["category"] = Category.IMPROVEMENT.value
        elif t in ("deprecation", "deprecated"):
            report["category"] = Category.DEPRECATION.value
        elif t in ("internal",):
            report["category"] = Category.INTERNAL.value
        else:
            report["category"] = Category.IMPROVEMENT.value

    # Tag-based risk adjustments & rule triggers
    if any(t in ("auth", "error-schema") for t in tags):
        report["triggered_rules"].append(RULES["R7"])
        if report["normalized_risk"] == "LOW":
            report["normalized_risk"] = "MEDIUM"
        if report["category"] == Category.FEATURE.value and "auth" in tags:
            # auth usually requires review
            report["reasons"].append("auth-related change; requires higher scrutiny")

    # Widening should not be classified as BREAKING
    if RULES["R5"] in report["triggered_rules"] and report["category"] == Category.BREAKING.value:
        # if only triggered reason is widening, downgrade
        if all(r in (RULES["R5"],) for r in report["triggered_rules"]):
            report["category"] = Category.FEATURE.value
            report["reasons"].append("widening-only change downgraded to FEATURE")

    # Cross-checks: category vs team_label / risk
    if report["category"] == Category.BREAKING.value and (change.get("team_label") or "").lower() in ("feature", "improvement", "internal"):
        report["misclassified"] = True
        report["reasons"].append("team label understates breaking impact")
    if report["category"] == Category.BREAKING.value and report["normalized_risk"] == "LOW":
        report["policy_violations"].append(RULES["R6"])
        report["reasons"].append("breaking change reported as low risk")

    # If team marked as breaking but tool sees widening-only -> mark misclassification
    if (change.get("team_label") or "").lower() in ("breaking",) and RULES["R5"] in report["triggered_rules"] and report["category"] != Category.BREAKING.value:
        report["misclassified"] = True
        report["reasons"].append("team labeled widening-only change as breaking")

    return report


def run_classification(input_path: Path) -> Dict[str, Any]:
    data = json.loads(input_path.read_text())
    results = []
    for c in data:
        results.append(classify_change(c))
    summary = {
        "counts": {},
        "total": len(results),
        "by_category": {},
        "misclassifications": [r["id"] for r in results if r.get("misclassified")],
        "policy_violations": [ {"id": r["id"], "violations": r.get("policy_violations")} for r in results if r.get("policy_violations")],
    }
    for r in results:
        summary["by_category"].setdefault(r["category"], 0)
        summary["by_category"][r["category"]] += 1
    return {"results": results, "summary": summary}


def write_report(report: Dict[str, Any], out_path: Path) -> None:
    out_path.write_text(json.dumps(report, indent=2))

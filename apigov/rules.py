"""Governance rules and helpers."""
from typing import Any, Dict, List
from .types import Category


def has_removed_endpoint(change: Dict[str, Any]) -> bool:
    return change.get("after") is None and change.get("before") is not None


def detect_removed_fields(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    removed = []
    # check response_schema properties
    b_resp = before.get("response_schema") or {}
    a_resp = after.get("response_schema") or {}
    b_props = (b_resp.get("properties") or {}).keys()
    a_props = (a_resp.get("properties") or {}).keys()
    for p in set(b_props) - set(a_props):
        removed.append(p)
    return removed


def detect_added_properties(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    added = []
    b_resp = before.get("response_schema") or {}
    a_resp = after.get("response_schema") or {}
    b_props = (b_resp.get("properties") or {}).keys()
    a_props = (a_resp.get("properties") or {}).keys()
    for p in set(a_props) - set(b_props):
        added.append(p)
    return added


def is_deprecation(change: Dict[str, Any]) -> bool:
    after = change.get("after")
    if not after:
        return False
    return bool(after.get("deprecated") is True)


def response_type_changed(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    reasons = []
    b_resp = (before or {}).get("response_schema") or {}
    a_resp = (after or {}).get("response_schema") or {}
    b_props = b_resp.get("properties") or {}
    a_props = a_resp.get("properties") or {}
    for k, bval in b_props.items():
        if k in a_props:
            if bval.get("type") != a_props[k].get("type"):
                reasons.append(k)
    return reasons


def status_codes_changed(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, List[str]]:
    b_codes = set(((before or {}).get("status_codes") or []))
    a_codes = set(((after or {}).get("status_codes") or []))
    return {
        "added": sorted(list(a_codes - b_codes)),
        "removed": sorted(list(b_codes - a_codes))
    }


def auth_tightened(before: Dict[str, Any], after: Dict[str, Any]) -> bool:
    b = (before or {}).get("auth") or {}
    a = (after or {}).get("auth") or {}
    # tightened if required changed from False to True or type changed to stricter
    if b.get("required") is False and a.get("required") is True:
        return True
    if b.get("type") != a.get("type") and a.get("required") is True:
        return True
    return False


def is_additive_status_change(cfg: Dict[str, Any]) -> bool:
    # If added status code is 2xx and existing 2xx codes present, it's additive
    added = cfg.get("added", [])
    if not added:
        return False
    for c in added:
        try:
            if 200 <= int(c) < 300:
                return True
        except Exception:
            continue
    return False

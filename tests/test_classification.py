import json
from apigov.classifier import classify_change


def load_changes():
    with open("api_changes.json", "r", encoding="utf-8") as f:
        return json.load(f)


def test_classify_removal_flags():
    changes = load_changes()
    c = next(x for x in changes if x["id"] == "CHG-006")
    r = classify_change(c)
    assert r["category"] == "BREAKING"
    assert "ENDPOINT_REMOVAL_WITHOUT_DEPRECATION" in r["policy_violations"]
    assert r["misclassified"] is True


def test_removal_of_deprecated_field_not_violation():
    # CHG-001 removes phone_number which was deprecated in before
    changes = load_changes()
    c = next(x for x in changes if x["id"] == "CHG-001")
    r = classify_change(c)
    assert r["category"] == "BREAKING"
    # not a policy violation because field was deprecated
    assert not any("FIELD_REMOVAL_phone_number" in pv for pv in r["policy_violations"]) or len(r["policy_violations"]) == 0


def test_auth_tightening_is_breaking_and_misclassified():
    changes = load_changes()
    c = next(x for x in changes if x["id"] == "CHG-003")
    r = classify_change(c)
    assert r["category"] == "BREAKING"
    assert r["misclassified"] is True
    assert "AUTH_REQUIREMENT_TIGHTENED" in r["policy_violations"]


def test_adding_status_code_is_additive_feature():
    changes = load_changes()
    c = next(x for x in changes if x["id"] == "CHG-008")
    r = classify_change(c)
    assert r["category"] in ("FEATURE", "IMPROVEMENT")
    # team labeled 'breaking' but we expect misclassification
    assert r["misclassified"] is True


def test_incomplete_change_not_crash():
    changes = load_changes()
    c = next(x for x in changes if x["id"] == "CHG-010")
    r = classify_change(c)
    assert r["category"] == "FEATURE"

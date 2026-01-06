import json
from apigov.classify import run_classification, Category


def load_fixture():
    with open("api_changes.json", "r", encoding="utf8") as f:
        return json.load(f)


def test_classification_counts_and_basic_behaviour():
    changes = load_fixture()
    report = run_classification(changes)
    ids = {r["id"]: r for r in report}

    # CHG-001: removed deprecated field -> breaking but justified
    r1 = ids["CHG-001"]
    assert r1["category"] == Category.BREAKING
    assert any("deprecated" in s for s in r1["reasons"])
    # deprecation justification means no endpoint removal violation for this case
    assert not any(p["rule"] == "policy.endpoint_removed" for p in r1["policy_violations"]) 

    # CHG-002: added optional filter -> feature
    r2 = ids["CHG-002"]
    assert r2["category"] == Category.FEATURE

    # CHG-003: auth tightened -> breaking and high risk forced
    r3 = ids["CHG-003"]
    assert r3["category"] == Category.BREAKING
    assert r3["normalized_risk"] == "HIGH"
    # auth tightening should be one of the triggered rules
    assert any("auth_tightened" in r for r in r3["rules_triggered"]) or any(p["rule"] == "policy.auth_tightened" for p in r3.get("policy_violations", []))

    # CHG-006: endpoint removed without deprecation -> policy violation
    r6 = ids["CHG-006"]
    assert r6["category"] == Category.BREAKING
    assert any(p["rule"] == "policy.endpoint_removed" for p in r6["policy_violations"])

    # CHG-007: type changed int->string -> breaking and should surface misclassification (team labeled improvement)
    r7 = ids["CHG-007"]
    assert r7["category"] == Category.BREAKING
    assert any("type changed" in s for s in r7["reasons"]) or any(p["rule"] == "policy.type_changed" for p in r7["policy_violations"]) 


def test_misclassified_detection_and_incomplete_data():
    changes = load_fixture()
    report = run_classification(changes)
    ids = {r["id"]: r for r in report}

    # CHG-008: team marked the addition of 202 as BREAKING -> our rules treat adding a new 2xx as non-breaking
    r8 = ids["CHG-008"]
    assert r8["category"] in (Category.FEATURE, Category.IMPROVEMENT)
    assert any("added success status code" in s for s in r8["reasons"]) 

    # CHG-010: before is null, after present -> new endpoint should be a feature and not crash
    r10 = ids["CHG-010"]
    assert r10["category"] == Category.FEATURE


def test_report_structure_is_machine_readable():
    changes = load_fixture()
    report = run_classification(changes)
    for item in report:
        assert "id" in item
        assert "category" in item
        assert "normalized_risk" in item
        assert isinstance(item.get("rules_triggered"), list)
        assert isinstance(item.get("policy_violations"), list)

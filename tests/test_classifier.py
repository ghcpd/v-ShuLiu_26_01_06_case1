import json
import os
from api_classifier.classifier import (
    classify_change,
    classify_all,
    RULE_REMOVE_ENDPOINT,
    RULE_NEW_REQUIRED,
    RULE_AUTH_SENSITIVE,
    RULE_ERROR_SCHEMA,
    POLICY_BREAKING_NO_DEPRECATION,
    Category,
)


SAMPLE_ROOT = os.path.dirname(os.path.dirname(__file__))


def load_sample():
    with open(os.path.join(SAMPLE_ROOT, "api_changes.json")) as f:
        return json.load(f)


def test_add_optional_field_is_feature():
    changes = load_sample()
    # CHG-002 adds 'status' filter
    c = next(filter(lambda x: x["id"] == "CHG-002", changes))
    r = classify_change(c)
    assert r["canonical_category"] == Category.FEATURE
    assert not r["misclassified"]


def test_endpoint_removal_is_breaking_and_policy_violation():
    changes = load_sample()
    c = next(filter(lambda x: x["id"] == "CHG-006", changes))
    r = classify_change(c)
    assert r["canonical_category"] == Category.BREAKING
    assert POLICY_BREAKING_NO_DEPRECATION in r["policy_violations"]
    assert r["misclassified"] is True


def test_new_required_field_is_breaking_and_misclassified():
    changes = load_sample()
    c = next(filter(lambda x: x["id"] == "CHG-011", changes))
    r = classify_change(c)
    assert r["canonical_category"] == Category.BREAKING
    assert RULE_NEW_REQUIRED in r["rule_ids"]
    assert r["misclassified"] is True


def test_error_schema_tag_detected():
    changes = load_sample()
    c = next(filter(lambda x: x["id"] == "CHG-004", changes))
    r = classify_change(c)
    assert RULE_ERROR_SCHEMA in r["rule_ids"]
    # it is additive (adds request_id) -> improvement
    assert r["canonical_category"] in (Category.IMPROVEMENT, Category.FEATURE)


def test_add_success_status_code_is_not_breaking():
    changes = load_sample()
    c = next(filter(lambda x: x["id"] == "CHG-008", changes))
    r = classify_change(c)
    assert r["canonical_category"] == Category.FEATURE


def test_incomplete_data_is_handled():
    changes = load_sample()
    c = next(filter(lambda x: x["id"] == "CHG-010", changes))
    r = classify_change(c)
    assert r["canonical_category"] == Category.FEATURE


def test_classify_all_runs():
    changes = load_sample()
    report = classify_all(changes)
    assert isinstance(report, list)
    assert len(report) == len(changes)

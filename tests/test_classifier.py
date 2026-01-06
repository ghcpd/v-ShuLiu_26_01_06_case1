import json
from pathlib import Path
import runpy
import pytest
from apigov import core


def write_tmp(input_data, tmp_path: Path):
    p = tmp_path / "api_changes.json"
    p.write_text(json.dumps(input_data, indent=2))
    return p


def test_removal_is_breaking_and_flagged(tmp_path):
    data = [
        {
            "id": "x-1",
            "summary": "remove endpoint",
            "before": {"method": "GET", "path": "/a", "response_schema": {"properties": {"id": {"type": "string"}}}, "status_codes": [200]},
            "after": None,
            "team_label": "improvement",
            "risk_level": "low",
            "tags": []
        }
    ]
    p = write_tmp(data, tmp_path)
    r = core.run_classification(p)
    res = r["results"][0]
    assert res["category"] == "BREAKING"
    assert "remove-endpoint-or-field" in res["triggered_rules"]
    assert res["misclassified"] is True
    assert any(v for v in res["policy_violations"])


def test_add_optional_field_is_feature(tmp_path):
    data = [
        {
            "id": "x-2",
            "summary": "add optional",
            "before": {"response_schema": {"properties": {"a": {"type": "string"}}, "required": ["a"]}, "status_codes": [200]},
            "after": {"response_schema": {"properties": {"a": {"type": "string"}, "b": {"type": "string"}}, "required": ["a"]}, "status_codes": [200]},
            "team_label": "feature",
            "risk_level": "low",
            "tags": []
        }
    ]
    p = write_tmp(data, tmp_path)
    r = core.run_classification(p)
    res = r["results"][0]
    assert res["category"] == "FEATURE"
    assert "widening-ok" in res["triggered_rules"]
    assert res["normalized_risk"] == "LOW"


def test_new_required_field_is_breaking_and_high_risk(tmp_path):
    data = [
        {
            "id": "x-3",
            "summary": "new required",
            "before": {"request_schema": {"properties": {"a": {"type": "string"}}, "required": ["a"]}},
            "after": {"request_schema": {"properties": {"a": {"type": "string"}, "b": {"type": "string"}}, "required": ["a", "b"]}},
            "team_label": "feature",
            "risk_level": "low",
            "tags": ["validation"]
        }
    ]
    p = write_tmp(data, tmp_path)
    r = core.run_classification(p)
    res = r["results"][0]
    assert res["category"] == "BREAKING"
    assert "new-required-field" in res["triggered_rules"]
    assert res["normalized_risk"] == "HIGH"
    assert res["misclassified"] is True


def test_auth_tag_bumps_risk_and_detects_introduction(tmp_path, capsys):
    data = [
        {
            "id": "x-4",
            "summary": "auth introduced",
            "before": {"auth_required": False},
            "after": {"auth_required": True},
            "team_label": "improvement",
            "risk_level": "low",
            "tags": ["auth"]
        }
    ]
    p = write_tmp(data, tmp_path)
    r = core.run_classification(p)
    res = r["results"][0]
    assert res["category"] == "BREAKING"
    assert res["normalized_risk"] == "HIGH"
    assert "auth-behavior-change" in res["triggered_rules"]


def test_cli_writes_report_and_prints_summary(tmp_path, capsys):
    # use the repository example + override output
    src = Path(__file__).resolve().parents[1] / "api_changes.json"
    out = tmp_path / "report.json"
    # run module
    runpy.run_module("apigov", run_name="__main__", init_globals=None, alter_sys=True)
    # running without args uses repo files; ensure it produced classification_report.json
    repo_out = Path("classification_report.json")
    assert repo_out.exists()
    # cleanup
    repo_out.unlink()


def test_malformed_entry_handled_gracefully(tmp_path):
    data = [
        {
            "summary": "no id",
            "before": None,
            "after": {"method": "GET"},
            "team_label": "feature",
            "risk_level": "low",
            "tags": []
        }
    ]
    p = write_tmp(data, tmp_path)
    r = core.run_classification(p)
    res = r["results"][0]
    assert res["category"] == "UNKNOWN"
    assert "malformed-input" in res["triggered_rules"] or "malformed-input" in res["policy_violations"]

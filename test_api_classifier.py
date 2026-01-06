"""
Test suite for API change classification toolkit.

Run with: pytest test_api_classifier.py -v
"""

import pytest
import json
import tempfile
from pathlib import Path
from api_classifier import (
    APIChangeClassifier,
    ChangeCategory,
    RiskLevel,
    load_changes,
    save_report,
    ClassificationResult,
)


class TestAPIChangeClassifier:
    """Test suite for API change classification."""

    @pytest.fixture
    def classifier(self):
        """Create a fresh classifier for each test."""
        return APIChangeClassifier()

    def test_new_endpoint_is_feature(self, classifier):
        """Test that new endpoints are classified as FEATURE."""
        change = {
            "id": "CHG-001",
            "summary": "Add new endpoint",
            "before": None,
            "after": {
                "method": "GET",
                "path": "/v1/new",
                "status_codes": ["200"],
            },
            "team_label": "feature",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.FEATURE.value
        assert result.canonical_risk_level == RiskLevel.MEDIUM.value

    def test_removed_endpoint_is_breaking(self, classifier):
        """Test that removed endpoints are classified as BREAKING."""
        change = {
            "id": "CHG-002",
            "summary": "Remove endpoint",
            "before": {
                "method": "GET",
                "path": "/v1/old",
                "status_codes": ["200"],
            },
            "after": None,
            "team_label": "internal",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.BREAKING.value
        assert result.canonical_risk_level == RiskLevel.HIGH.value

    def test_removed_field_is_breaking(self, classifier):
        """Test that removed fields are classified as BREAKING."""
        change = {
            "id": "CHG-003",
            "summary": "Remove field from response",
            "before": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "deprecated_field": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "team_label": "improvement",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.BREAKING.value

    def test_new_optional_field_is_feature(self, classifier):
        """Test that new optional fields are classified as FEATURE."""
        change = {
            "id": "CHG-004",
            "summary": "Add optional field to response",
            "before": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "new_field": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "team_label": "feature",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.FEATURE.value

    def test_tightened_auth_is_breaking(self, classifier):
        """Test that tightened authentication is BREAKING."""
        change = {
            "id": "CHG-005",
            "summary": "Require OAuth for endpoint",
            "before": {
                "method": "POST",
                "path": "/v1/data",
                "auth": {
                    "type": "apiKey",
                    "required": False,
                },
                "status_codes": ["201"],
            },
            "after": {
                "method": "POST",
                "path": "/v1/data",
                "auth": {
                    "type": "oauth2",
                    "required": True,
                },
                "status_codes": ["201"],
            },
            "team_label": "feature",
            "risk_level": "medium",
            "tags": ["auth"],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.BREAKING.value
        assert result.canonical_risk_level == RiskLevel.HIGH.value

    def test_deprecation_flag_is_deprecation_category(self, classifier):
        """Test that deprecation flags are classified as DEPRECATION."""
        change = {
            "id": "CHG-006",
            "summary": "Deprecate v1 endpoint",
            "before": {
                "method": "GET",
                "path": "/v1/metrics",
                "deprecated": False,
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/metrics",
                "deprecated": True,
                "status_codes": ["200"],
            },
            "team_label": "deprecation",
            "risk_level": "medium",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.DEPRECATION.value

    def test_error_schema_change_is_improvement(self, classifier):
        """Test that error schema improvements are IMPROVEMENT."""
        change = {
            "id": "CHG-007",
            "summary": "Add request_id to error response",
            "before": {
                "method": "GET",
                "path": "/v1/data",
                "error_response_schema": {
                    "type": "object",
                    "properties": {
                        "error": {"type": "string"},
                    },
                },
                "status_codes": ["200", "400"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/data",
                "error_response_schema": {
                    "type": "object",
                    "properties": {
                        "error": {"type": "string"},
                        "request_id": {"type": "string"},
                    },
                },
                "status_codes": ["200", "400"],
            },
            "team_label": "improvement",
            "risk_level": "low",
            "tags": ["error-schema"],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.IMPROVEMENT.value
        assert result.canonical_risk_level == RiskLevel.HIGH.value  # error-schema is high risk

    def test_new_optional_query_param_is_feature(self, classifier):
        """Test that new optional query parameters are FEATURE."""
        change = {
            "id": "CHG-008",
            "summary": "Add optional status filter",
            "before": {
                "method": "GET",
                "path": "/v1/orders",
                "request_schema": {
                    "type": "object",
                    "properties": {
                        "page": {"type": "integer"},
                    },
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/orders",
                "request_schema": {
                    "type": "object",
                    "properties": {
                        "page": {"type": "integer"},
                        "status": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "team_label": "feature",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.FEATURE.value

    def test_new_required_field_is_breaking(self, classifier):
        """Test that new required fields are BREAKING."""
        change = {
            "id": "CHG-009",
            "summary": "Add required field to request",
            "before": {
                "method": "POST",
                "path": "/v1/orders",
                "request_schema": {
                    "type": "object",
                    "required": ["user_id"],
                    "properties": {
                        "user_id": {"type": "string"},
                    },
                },
                "status_codes": ["201"],
            },
            "after": {
                "method": "POST",
                "path": "/v1/orders",
                "request_schema": {
                    "type": "object",
                    "required": ["user_id", "amount"],
                    "properties": {
                        "user_id": {"type": "string"},
                        "amount": {"type": "number"},
                    },
                },
                "status_codes": ["201"],
            },
            "team_label": "feature",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.BREAKING.value

    def test_governance_breaking_without_migration(self, classifier):
        """Test governance rule: BREAKING without deprecation marker."""
        change = {
            "id": "CHG-010",
            "summary": "Remove field without deprecation",
            "before": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "old_field": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "team_label": "feature",
            "risk_level": "high",
            "tags": [],
        }

        result = classifier.classify(change)
        assert any(issue.rule_code == "BREAKING_WITHOUT_MIGRATION" for issue in result.governance_issues)

    def test_governance_removal_misclassified_as_improvement(self, classifier):
        """Test governance rule: removal classified as IMPROVEMENT."""
        change = {
            "id": "CHG-011",
            "summary": "Remove field and label as improvement",
            "before": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "phone_number": {"type": "string", "deprecated": True},
                    },
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "team_label": "improvement",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert any(issue.rule_code == "REMOVAL_MISCLASSIFIED" for issue in result.governance_issues)

    def test_governance_feature_labeled_as_breaking(self, classifier):
        """Test governance rule: team labeled as feature but is breaking."""
        change = {
            "id": "CHG-012",
            "summary": "Tighten auth but labeled feature",
            "before": {
                "method": "POST",
                "path": "/v1/payments",
                "auth": {"type": "apiKey", "required": False},
                "status_codes": ["201"],
            },
            "after": {
                "method": "POST",
                "path": "/v1/payments",
                "auth": {"type": "oauth2", "required": True},
                "status_codes": ["201"],
            },
            "team_label": "feature",
            "risk_level": "medium",
            "tags": ["auth"],
        }

        result = classifier.classify(change)
        assert any(issue.rule_code == "MISCLASSIFIED_FEATURE_BREAKING" for issue in result.governance_issues)

    def test_governance_breaking_labeled_low_risk(self, classifier):
        """Test governance rule: BREAKING labeled as low risk."""
        change = {
            "id": "CHG-013",
            "summary": "Remove field but mark low risk",
            "before": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "field": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                    },
                },
                "status_codes": ["200"],
            },
            "team_label": "breaking",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert any(issue.rule_code == "BREAKING_LOW_RISK" for issue in result.governance_issues)

    def test_governance_high_risk_labeled_low_risk(self, classifier):
        """Test governance rule: high-risk change labeled as low risk."""
        change = {
            "id": "CHG-014",
            "summary": "Auth change marked low risk",
            "before": {
                "method": "POST",
                "path": "/v1/data",
                "auth": None,
                "status_codes": ["201"],
            },
            "after": {
                "method": "POST",
                "path": "/v1/data",
                "auth": {"type": "oauth2", "required": True},
                "status_codes": ["201"],
            },
            "team_label": "feature",
            "risk_level": "low",
            "tags": ["auth"],
        }

        result = classifier.classify(change)
        assert any(issue.rule_code == "RISK_LEVEL_MISMATCH_HIGH" for issue in result.governance_issues)

    def test_narrowed_enum_is_breaking(self, classifier):
        """Test that narrowed enums are BREAKING."""
        change = {
            "id": "CHG-015",
            "summary": "Restrict enum values",
            "before": {
                "method": "GET",
                "path": "/v1/data",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "status": {"type": "string", "enum": ["a", "b", "c"]},
                    },
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/data",
                "response_schema": {
                    "type": "object",
                    "properties": {
                        "status": {"type": "string", "enum": ["a", "b"]},
                    },
                },
                "status_codes": ["200"],
            },
            "team_label": "feature",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.BREAKING.value

    def test_additive_status_codes(self, classifier):
        """Test that new status codes (like 202) are IMPROVEMENT."""
        change = {
            "id": "CHG-016",
            "summary": "Add 202 for async jobs",
            "before": {
                "method": "POST",
                "path": "/v1/jobs",
                "status_codes": ["201", "400"],
            },
            "after": {
                "method": "POST",
                "path": "/v1/jobs",
                "status_codes": ["201", "202", "400"],
            },
            "team_label": "feature",
            "risk_level": "low",
            "tags": [],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.IMPROVEMENT.value

    def test_internal_logging_change(self, classifier):
        """Test that internal logging changes are INTERNAL."""
        change = {
            "id": "CHG-017",
            "summary": "Add internal audit logging",
            "before": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "status_codes": ["200"],
            },
            "team_label": "internal",
            "risk_level": "low",
            "tags": ["audit", "logging"],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.INTERNAL.value

    def test_incomplete_data_handling(self, classifier):
        """Test robustness when before/after are minimal."""
        change = {
            "id": "CHG-018",
            "summary": "Minimal change specification",
            "before": None,
            "after": {
                "method": "GET",
                "path": "/v1/new",
                "status_codes": ["200"],
            },
            "team_label": "feature",
            "risk_level": "medium",
            "tags": [],
        }

        result = classifier.classify(change)
        # Should still classify without error
        assert result.canonical_category == ChangeCategory.FEATURE.value
        assert result.id == "CHG-018"


class TestLoadAndSaveReport:
    """Test JSON loading and report saving."""

    def test_load_changes_from_json(self):
        """Test loading changes from JSON file."""
        test_data = [
            {
                "id": "TEST-001",
                "summary": "Test change",
                "before": None,
                "after": {"method": "GET", "path": "/v1/test"},
                "team_label": "feature",
                "risk_level": "low",
                "tags": [],
            }
        ]

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(test_data, f)
            temp_path = Path(f.name)

        try:
            changes = load_changes(temp_path)
            assert len(changes) == 1
            assert changes[0]["id"] == "TEST-001"
        finally:
            temp_path.unlink()

    def test_save_report(self):
        """Test saving classification report."""
        results = [
            ClassificationResult(
                id="TEST-001",
                summary="Test change",
                canonical_category="FEATURE",
                canonical_risk_level="medium",
                team_label="feature",
                team_risk_level="low",
                governance_issues=[],
                reasoning={"analysis": []},
            )
        ]

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            temp_path = Path(f.name)

        try:
            save_report(temp_path, results)
            with open(temp_path) as f:
                report = json.load(f)

            assert "summary" in report
            assert "changes" in report
            assert len(report["changes"]) == 1
            assert report["summary"]["total_changes"] == 1
            assert "FEATURE" in report["summary"]["by_category"]
        finally:
            temp_path.unlink()


class TestRealWorldScenarios:
    """Test real-world API change scenarios."""

    @pytest.fixture
    def classifier(self):
        """Create classifier for integration tests."""
        return APIChangeClassifier()

    def test_remove_deprecated_phone_field_scenario(self, classifier):
        """Real scenario: remove deprecated phone_number field (CHG-001)."""
        change = {
            "id": "CHG-001",
            "summary": "Remove deprecated field `phone_number` from user profile response",
            "before": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "required": ["id", "email"],
                    "properties": {
                        "id": {"type": "string"},
                        "email": {"type": "string", "format": "email"},
                        "phone_number": {"type": "string", "deprecated": True},
                    },
                },
                "status_codes": ["200", "404"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/users/{id}",
                "response_schema": {
                    "type": "object",
                    "required": ["id", "email"],
                    "properties": {
                        "id": {"type": "string"},
                        "email": {"type": "string", "format": "email"},
                    },
                },
                "status_codes": ["200", "404"],
            },
            "team_label": "improvement",
            "risk_level": "low",
            "tags": ["user", "response-schema"],
        }

        result = classifier.classify(change)
        # This should be BREAKING (field removal), not IMPROVEMENT
        assert result.canonical_category == ChangeCategory.BREAKING.value
        assert any(
            issue.rule_code == "REMOVAL_MISCLASSIFIED"
            for issue in result.governance_issues
        )
        assert any(
            issue.rule_code == "MISCLASSIFIED_IMPROVEMENT_BREAKING"
            for issue in result.governance_issues
        )

    def test_optional_filter_parameter_scenario(self, classifier):
        """Real scenario: add optional status filter (CHG-002)."""
        change = {
            "id": "CHG-002",
            "summary": "Add optional filter parameter `status` to list orders endpoint",
            "before": {
                "method": "GET",
                "path": "/v1/orders",
                "request_schema": {
                    "type": "object",
                    "properties": {
                        "page": {"type": "integer"},
                        "page_size": {"type": "integer"},
                    },
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/orders",
                "request_schema": {
                    "type": "object",
                    "properties": {
                        "page": {"type": "integer"},
                        "page_size": {"type": "integer"},
                        "status": {"type": "string", "enum": ["open", "closed", "cancelled"]},
                    },
                },
                "status_codes": ["200"],
            },
            "team_label": "feature",
            "risk_level": "low",
            "tags": ["orders", "query"],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.FEATURE.value
        assert len(result.governance_issues) == 0

    def test_auth_tightening_scenario(self, classifier):
        """Real scenario: tighten auth from optional to required OAuth (CHG-003)."""
        change = {
            "id": "CHG-003",
            "summary": "Tighten authentication from optional API key to required OAuth token on payments API",
            "before": {
                "method": "POST",
                "path": "/v1/payments",
                "auth": {"type": "apiKey", "required": False},
                "status_codes": ["201", "400", "401"],
            },
            "after": {
                "method": "POST",
                "path": "/v1/payments",
                "auth": {"type": "oauth2", "required": True, "scopes": ["payments:write"]},
                "status_codes": ["201", "400", "401", "403"],
            },
            "team_label": "feature",
            "risk_level": "medium",
            "tags": ["auth", "payments"],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.BREAKING.value
        assert result.canonical_risk_level == RiskLevel.HIGH.value
        assert any(
            issue.rule_code == "MISCLASSIFIED_FEATURE_BREAKING"
            for issue in result.governance_issues
        )

    def test_type_change_scenario(self, classifier):
        """Real scenario: change field type from integer to string (CHG-007)."""
        change = {
            "id": "CHG-007",
            "summary": "Change `total` field type from integer to string in billing summary",
            "before": {
                "method": "GET",
                "path": "/v1/billing/summary",
                "response_schema": {
                    "type": "object",
                    "properties": {"total": {"type": "integer"}},
                },
                "status_codes": ["200"],
            },
            "after": {
                "method": "GET",
                "path": "/v1/billing/summary",
                "response_schema": {
                    "type": "object",
                    "properties": {"total": {"type": "string"}},
                },
                "status_codes": ["200"],
            },
            "team_label": "improvement",
            "risk_level": "low",
            "tags": ["billing", "response-schema"],
        }

        result = classifier.classify(change)
        assert result.canonical_category == ChangeCategory.BREAKING.value


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

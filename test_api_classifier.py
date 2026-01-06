import json
import pytest
from api_classifier import (
    ChangeCategory, RiskLevel, GovernanceRule,
    classify_change, normalize_risk_level, check_misclassification, process_changes
)


def test_classify_new_endpoint():
    change = {
        'before': None,
        'after': {'method': 'GET', 'path': '/v1/new'},
        'tags': []
    }
    cat, rules, reason = classify_change(change)
    assert cat == ChangeCategory.FEATURE
    assert reason == "New endpoint added"


def test_classify_removed_endpoint():
    change = {
        'before': {'method': 'GET', 'path': '/v1/old'},
        'after': None,
        'tags': []
    }
    cat, rules, reason = classify_change(change)
    assert cat == ChangeCategory.BREAKING
    assert GovernanceRule.REMOVAL_NOT_IMPROVEMENT in rules


def test_classify_breaking_auth():
    change = {
        'before': {'method': 'POST', 'path': '/v1/test', 'auth': {'required': False}},
        'after': {'method': 'POST', 'path': '/v1/test', 'auth': {'required': True}},
        'tags': ['auth']
    }
    cat, rules, reason = classify_change(change)
    assert cat == ChangeCategory.BREAKING
    assert GovernanceRule.HIGH_RISK_AUTH in rules


def test_classify_deprecation():
    change = {
        'before': {'method': 'GET', 'path': '/v1/test', 'deprecated': False},
        'after': {'method': 'GET', 'path': '/v1/test', 'deprecated': True},
        'tags': []
    }
    cat, rules, reason = classify_change(change)
    assert cat == ChangeCategory.DEPRECATION


def test_classify_schema_breaking():
    change = {
        'before': {
            'method': 'GET', 'path': '/v1/test',
            'response_schema': {'properties': {'field': {'type': 'string'}}}
        },
        'after': {
            'method': 'GET', 'path': '/v1/test',
            'response_schema': {'properties': {}}  # field removed
        },
        'tags': []
    }
    cat, rules, reason = classify_change(change)
    assert cat == ChangeCategory.BREAKING


def test_classify_improvement():
    change = {
        'before': {
            'method': 'GET', 'path': '/v1/test',
            'error_response_schema': {'properties': {'error': {'type': 'string'}}}
        },
        'after': {
            'method': 'GET', 'path': '/v1/test',
            'error_response_schema': {'properties': {'error': {'type': 'string'}, 'request_id': {'type': 'string'}}}
        },
        'tags': []
    }
    cat, rules, reason = classify_change(change)
    assert cat == ChangeCategory.IMPROVEMENT


def test_normalize_risk_level():
    risk, rules = normalize_risk_level(ChangeCategory.BREAKING, [], 'low')
    assert risk == RiskLevel.HIGH
    assert GovernanceRule.INCONSISTENT_RISK_LEVEL in rules


def test_check_misclassification():
    rule = check_misclassification('feature', ChangeCategory.BREAKING)
    assert rule == GovernanceRule.MISCLASSIFIED_FEATURE


def test_process_changes():
    changes = [
        {
            'id': 'test-1',
            'before': None,
            'after': {'method': 'GET', 'path': '/v1/new'},
            'team_label': 'feature',
            'risk_level': 'low',
            'tags': [],
            'summary': 'New endpoint'
        }
    ]
    report = process_changes(changes)
    assert len(report) == 1
    assert report[0]['canonical_category'] == 'FEATURE'
    assert report[0]['normalized_risk'] == 'low'


def test_incomplete_data():
    change = {
        'id': 'test-incomplete',
        'before': None,
        'after': {'method': 'GET', 'path': '/v1/unknown'},
        'team_label': 'feature',
        'risk_level': 'medium',
        'tags': []
    }
    cat, rules, reason = classify_change(change)
    assert cat == ChangeCategory.FEATURE  # Should handle incomplete gracefully
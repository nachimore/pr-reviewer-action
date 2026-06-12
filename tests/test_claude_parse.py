"""Tests for the JSON fence-stripping + validation path in claude.py."""

import json

import pytest

from pr_reviewer import claude
from pr_reviewer.models import Severity, Verdict

VALID_JSON = {
    "verdict": "request_changes",
    "summary": "A couple of real issues.",
    "strengths": ["Clear naming", "Good test coverage"],
    "findings": [
        {
            "path": "src/app.py",
            "line": 12,
            "severity": "must_fix",
            "comment": "Unhandled None",
            "fix": "Guard with an early return",
            "suggestion": "if x is None:\n    return",
            "line_anchorable": True,
        }
    ],
}


def test_parses_bare_json():
    result = claude._parse(json.dumps(VALID_JSON))
    assert result.verdict == Verdict.request_changes
    assert result.findings[0].severity == Severity.must_fix


def test_strips_json_fences():
    fenced = "```json\n" + json.dumps(VALID_JSON) + "\n```"
    result = claude._parse(fenced)
    assert result.summary == "A couple of real issues."


def test_strips_bare_fences():
    fenced = "```\n" + json.dumps(VALID_JSON) + "\n```"
    result = claude._parse(fenced)
    assert len(result.findings) == 1


def test_invalid_json_raises():
    with pytest.raises(json.JSONDecodeError):
        claude._parse("not json at all")


def test_schema_violation_raises():
    from pydantic import ValidationError

    bad = dict(VALID_JSON)
    bad["verdict"] = "approve"  # not in the contract — never auto-approve
    with pytest.raises(ValidationError):
        claude._parse(json.dumps(bad))

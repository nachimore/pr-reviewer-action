"""Tests for orchestration helpers in review.py: verdict mapping and inline filtering."""

import review
from pr_reviewer.models import Finding, ReviewResult, Severity, Verdict


def test_verdict_mapping():
    assert review._map_verdict(Verdict.request_changes) == "REQUEST_CHANGES"
    assert review._map_verdict(Verdict.comment) == "COMMENT"


def _result(findings):
    return ReviewResult(
        verdict=Verdict.comment, summary="s", strengths=["ok"], findings=findings
    )


def test_inline_filtering_keeps_only_valid_locations():
    findings = [
        Finding(  # valid: anchorable and line present in diff
            path="src/app.py", line=10, severity=Severity.must_fix,
            comment="bug", fix="fix it", suggestion=None, line_anchorable=True,
        ),
        Finding(  # dropped: line not in the diff
            path="src/app.py", line=999, severity=Severity.should_fix,
            comment="ghost", fix="n/a", suggestion=None, line_anchorable=True,
        ),
        Finding(  # dropped: structural (not anchorable) → belongs in body, not inline
            path="src/app.py", line=10, severity=Severity.nit,
            comment="structural", fix="split", suggestion=None, line_anchorable=False,
        ),
        Finding(  # dropped: unknown file
            path="other.py", line=1, severity=Severity.must_fix,
            comment="huh", fix="n/a", suggestion=None, line_anchorable=True,
        ),
    ]
    valid_lines = {"src/app.py": {10, 11, 12}}
    comments = review._build_inline_comments(_result(findings), valid_lines)
    assert len(comments) == 1
    assert comments[0]["path"] == "src/app.py"
    assert comments[0]["line"] == 10
    assert comments[0]["side"] == "RIGHT"
    assert comments[0]["body"].startswith("bug")

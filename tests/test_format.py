"""Tests for review-body and inline-comment formatting."""

from pr_reviewer.format import inline_comment_body, review_body
from pr_reviewer.models import Finding, ReviewResult, Severity, Verdict


def _finding(**kw):
    base = dict(
        path="src/app.py",
        line=10,
        severity=Severity.should_fix,
        comment="Something is off",
        fix="Do the thing",
        suggestion=None,
        line_anchorable=False,
    )
    base.update(kw)
    return Finding(**base)


def test_clean_pr_shows_only_whats_good():
    result = ReviewResult(
        verdict=Verdict.comment,
        summary="Looks solid.",
        strengths=["Tidy diff", "Good tests"],
        findings=[],
    )
    body = review_body(result)
    assert "### What's Good" in body
    assert "### Issues" not in body
    assert "- Tidy diff" in body


def test_structural_findings_grouped_by_severity():
    result = ReviewResult(
        verdict=Verdict.request_changes,
        summary="Needs work.",
        strengths=["Reasonable structure"],
        findings=[
            _finding(severity=Severity.must_fix, comment="Big file", fix="Split it"),
            _finding(severity=Severity.nit, comment="Odd name", fix="Rename"),
        ],
    )
    body = review_body(result)
    assert "**Must Fix**" in body
    assert "**Nit**" in body
    assert "**Should Fix**" not in body  # empty tier omitted
    assert "`src/app.py` — Big file. → Split it" in body


def test_line_anchorable_findings_excluded_from_body():
    result = ReviewResult(
        verdict=Verdict.comment,
        summary="One inline note.",
        strengths=["Fine"],
        findings=[_finding(line_anchorable=True, comment="Inline only")],
    )
    body = review_body(result)
    assert "Inline only" not in body
    assert "### Issues" not in body


def test_inline_comment_renders_fix_arrow():
    f = _finding(line_anchorable=True, comment="Unhandled None.", fix="Add a guard")
    body = inline_comment_body(f)
    assert body == "Unhandled None. → Add a guard"


def test_inline_comment_with_suggestion_block():
    f = _finding(line_anchorable=True, comment="Off by one", fix="Use <=", suggestion="x <= n")
    body = inline_comment_body(f)
    assert "```suggestion\nx <= n\n```" in body


def test_suggestion_fence_widens_around_backticks():
    f = _finding(
        line_anchorable=True,
        comment="Wrap it",
        fix="Use a fence",
        suggestion="text with ``` inside",
    )
    body = inline_comment_body(f)
    # Inner ``` must not prematurely close the suggestion block.
    assert "````suggestion" in body

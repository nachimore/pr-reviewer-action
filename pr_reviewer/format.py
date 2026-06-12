"""Render the posted review: the body markdown and the inline-comment bodies.

The body is what a human reads first, so the format is fixed (see README). Plain
markdown, no emoji, reviewer voice. Line-anchorable findings post inline and are
NOT repeated in the body; structural findings live in the body only.
"""

from __future__ import annotations

from typing import List

from .models import Finding, ReviewResult, Severity

_SEVERITY_HEADERS = [
    (Severity.must_fix, "Must Fix"),
    (Severity.should_fix, "Should Fix"),
    (Severity.nit, "Nit"),
]


def _finding_bullet(finding: Finding) -> str:
    """`path` — <comment>. → <fix>"""
    comment = finding.comment.rstrip().rstrip(".")
    return f"- `{finding.path}` — {comment}. → {finding.fix}"


def review_body(result: ReviewResult) -> str:
    """Assemble the Code Review markdown body from summary, strengths, and the
    non-line-anchorable (structural) findings grouped by severity."""
    lines: List[str] = ["## Code Review", ""]

    if result.summary.strip():
        lines.append(result.summary.strip())
        lines.append("")

    if result.strengths:
        lines.append("### What's Good")
        for strength in result.strengths:
            lines.append(f"- {strength.strip()}")
        lines.append("")

    structural = [f for f in result.findings if not f.line_anchorable]
    grouped = {
        severity: [f for f in structural if f.severity == severity]
        for severity, _ in _SEVERITY_HEADERS
    }

    if any(grouped.values()):
        lines.append("### Issues")
        lines.append("")
        for severity, header in _SEVERITY_HEADERS:
            bucket = grouped[severity]
            if not bucket:
                continue
            lines.append(f"**{header}**")
            for finding in bucket:
                lines.append(_finding_bullet(finding))
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _suggestion_fence(suggestion: str) -> str:
    """Wrap a suggestion in a ```suggestion block, widening the fence if the
    suggestion itself contains a triple-backtick (GitHub's escaping rule)."""
    fence = "```"
    while fence in suggestion:
        fence += "`"
    return f"{fence}suggestion\n{suggestion}\n{fence}"


def inline_comment_body(finding: Finding) -> str:
    """Body for an inline review comment: the comment, then → fix, then an optional
    ```suggestion block."""
    comment = finding.comment.rstrip().rstrip(".")
    parts = [f"{comment}. → {finding.fix}"]
    if finding.suggestion is not None and finding.suggestion.strip():
        parts.append("")
        parts.append(_suggestion_fence(finding.suggestion.rstrip("\n")))
    return "\n".join(parts)

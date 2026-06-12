#!/usr/bin/env python3
"""Entrypoint: orchestrate one PR review run.

diff -> filter/validate -> Claude -> strict JSON -> validated, batched review.

Exit codes: non-zero only on genuine failures (missing config, auth, API errors).
A clean "no issues" and a model hiccup both exit 0 — the PR check is never failed
by the review's *content*, only by infrastructure problems.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Optional

from pr_reviewer import claude, config, diff, format, github_api, rubric
from pr_reviewer.models import ReviewResult, Verdict

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pr_reviewer.review")


def _read_pr_number(event_path: str) -> Optional[int]:
    """Pull the PR number out of the GitHub event payload."""
    with open(event_path, "r", encoding="utf-8") as handle:
        event = json.load(handle)
    if "pull_request" in event and isinstance(event["pull_request"], dict):
        return event["pull_request"].get("number") or event.get("number")
    return event.get("number")


def _map_verdict(verdict: Verdict) -> str:
    """Verdict -> reviews API event. The Action never auto-approves."""
    return "REQUEST_CHANGES" if verdict == Verdict.request_changes else "COMMENT"


def _build_inline_comments(result: ReviewResult, valid_lines) -> list:
    """Keep only line-anchorable findings whose (path, line) exists in the diff.

    Dropped findings (hallucinated or uncommentable locations) are logged. This is
    what guarantees comments never land on lines the API would reject."""
    comments = []
    dropped = 0
    for finding in result.findings:
        if not finding.line_anchorable:
            continue
        lines = valid_lines.get(finding.path)
        if lines and finding.line in lines:
            comments.append(
                github_api.build_inline_comment(
                    finding.path, finding.line, format.inline_comment_body(finding)
                )
            )
        else:
            dropped += 1
    if dropped:
        log.info("Dropped %d inline finding(s) whose location was not in the diff.", dropped)
    return comments


def main() -> int:
    cfg = config.load()
    gh = github_api.GitHubClient(cfg.github_token, cfg.owner, cfg.repo)

    pr_number = _read_pr_number(cfg.event_path)
    if pr_number is None:
        log.error("Could not determine PR number from event payload; nothing to review.")
        return 0

    raw_diff = gh.get_pr_diff(pr_number)

    if len(raw_diff.encode("utf-8")) > cfg.max_diff_bytes:
        msg = (
            f"## Code Review\n\nDiff too large for automated review "
            f"({len(raw_diff.encode('utf-8'))} bytes > {cfg.max_diff_bytes} limit). "
            "Skipping — review manually."
        )
        gh.post_simple_comment(pr_number, msg)
        log.info("Diff exceeded max_diff_bytes; posted a notice and exited.")
        return 0

    parsed = diff.parse(raw_diff, cfg.ignore_globs)
    if parsed.ignored_files:
        log.info("Ignored %d file(s) via ignore_globs: %s",
                 len(parsed.ignored_files), ", ".join(parsed.ignored_files))

    if not parsed.filtered_text.strip():
        gh.post_simple_comment(
            pr_number, "## Code Review\n\nNo reviewable changes after filtering ignored files."
        )
        log.info("Nothing to review after filtering; posted a notice and exited.")
        return 0

    rubric_text = rubric.load(cfg.rubric_path)

    head_sha = _read_head_sha(cfg.event_path)

    try:
        result = claude.review(cfg.anthropic_api_key, cfg.model, rubric_text, parsed.filtered_text)
    except claude.ReviewUnavailable as exc:
        log.warning("Model output unparseable after retry (%s); degrading to a notice.", exc)
        gh.post_simple_comment(
            pr_number,
            "## Code Review\n\nAutomated review could not be completed (model returned "
            "unparseable output). No findings posted.",
        )
        return 0

    inline = _build_inline_comments(result, parsed.valid_lines)
    body = format.review_body(result)
    event = _map_verdict(result.verdict)

    gh.post_review(pr_number, head_sha, inline, event=event, body=body)
    log.info("Review complete: %s, %d inline comment(s).", event, len(inline))
    return 0


def _read_head_sha(event_path: str) -> str:
    """Head SHA of the PR — the commit_id the review comments anchor to."""
    with open(event_path, "r", encoding="utf-8") as handle:
        event = json.load(handle)
    pr = event.get("pull_request") or {}
    head = pr.get("head") or {}
    return head.get("sha", "")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (config.ConfigError, github_api.GitHubError) as exc:
        # Genuine infrastructure failures — fail the check loudly.
        log.error("%s", exc)
        sys.exit(1)

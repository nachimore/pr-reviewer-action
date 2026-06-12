"""GitHub API: fetch the PR diff and post a single batched review.

Two-call pending-review pattern:
  1. POST .../pulls/{n}/reviews with commit_id + comments[] -> a PENDING review
  2. POST .../pulls/{n}/reviews/{id}/events to submit it with the verdict + body

If there are no inline comments we submit a single review with body + verdict only.
Auth via ``Authorization: Bearer {token}``.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

import requests

log = logging.getLogger("pr_reviewer.github_api")

API_ROOT = "https://api.github.com"
_TIMEOUT = 30


class GitHubError(RuntimeError):
    """A genuine GitHub API failure (auth, network, rejected request)."""


class GitHubClient:
    def __init__(self, token: str, owner: str, repo: str):
        self._owner = owner
        self._repo = repo
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "pr-reviewer-action",
            }
        )

    def _pulls_url(self, pr_number: int, suffix: str = "") -> str:
        base = f"{API_ROOT}/repos/{self._owner}/{self._repo}/pulls/{pr_number}/reviews"
        return base + suffix

    def get_pr_diff(self, pr_number: int) -> str:
        """Fetch the unified diff for a PR (Accept: ...github.v3.diff)."""
        url = f"{API_ROOT}/repos/{self._owner}/{self._repo}/pulls/{pr_number}"
        resp = self._session.get(
            url, headers={"Accept": "application/vnd.github.v3.diff"}, timeout=_TIMEOUT
        )
        if resp.status_code != 200:
            raise GitHubError(f"Fetching diff failed: {resp.status_code} {resp.text[:300]}")
        return resp.text

    def post_simple_comment(self, pr_number: int, body: str) -> None:
        """Post a plain COMMENT review with a body and no inline comments.

        Used for graceful degradation (diff too large, model output unparseable).
        """
        self._submit_review(pr_number, event="COMMENT", body=body, comments=None, commit_id=None)

    def post_review(
        self,
        pr_number: int,
        commit_id: str,
        comments: List[Dict],
        event: str,
        body: str,
    ) -> None:
        """Post a batched review: inline comments + body + verdict event."""
        self._submit_review(
            pr_number,
            event=event,
            body=body,
            comments=comments or None,
            commit_id=commit_id,
        )

    def _submit_review(
        self,
        pr_number: int,
        event: str,
        body: str,
        comments: Optional[List[Dict]],
        commit_id: Optional[str],
    ) -> None:
        payload: Dict = {"event": event, "body": body}
        if commit_id:
            payload["commit_id"] = commit_id
        if comments:
            payload["comments"] = comments

        resp = self._session.post(self._pulls_url(pr_number), json=payload, timeout=_TIMEOUT)
        if resp.status_code not in (200, 201):
            raise GitHubError(
                f"Submitting review failed: {resp.status_code} {resp.text[:500]}"
            )
        log.info("Posted %s review on PR #%s (%d inline comments).",
                 event, pr_number, len(comments or []))


def build_inline_comment(path: str, line: int, body: str) -> Dict:
    """Build a single reviews-API inline comment object (RIGHT side)."""
    return {"path": path, "line": line, "side": "RIGHT", "body": body}

"""Anthropic call + strict-JSON parse/validate.

One structured call per PR (no agentic loop). The model is told to return only
JSON matching the ``models.ReviewResult`` schema. We strip stray fences, parse,
and validate with pydantic. On failure we retry once with a terse reminder; if it
still fails the caller degrades to a plain COMMENT — the PR check never crashes on
a model hiccup.
"""

from __future__ import annotations

import json
import logging
import re

import anthropic
from pydantic import ValidationError

from .models import ReviewResult

log = logging.getLogger("pr_reviewer.claude")

MAX_TOKENS = 4000

SYSTEM_PROMPT = """\
You are a senior software engineer performing a focused, high-signal code review of a \
pull request diff. Apply the provided rubric.

Return ONLY a single valid JSON object — no prose, no markdown, no code fences. The \
object MUST match this schema exactly:

{
  "verdict": "comment" | "request_changes",
  "summary": "1-2 sentence overall assessment",
  "strengths": ["what was done well — short, specific, reviewer voice"],
  "findings": [
    {
      "path": "src/foo.py",
      "line": 42,
      "severity": "must_fix" | "should_fix" | "nit",
      "comment": "what's wrong and why — one idea, concise",
      "fix": "the concrete action to take",
      "suggestion": "optional replacement code for that line, or null",
      "line_anchorable": true
    }
  ]
}

Rules:
- Use "request_changes" only when there is at least one must_fix finding; otherwise "comment".
- Only reference lines that appear in the diff (added or context lines on the new side). \
Do NOT invent line numbers.
- Set "line_anchorable" to true for a finding about a specific line; false for a \
whole-file or structural point (e.g. "this 2,000-line file should be split").
- Prefer concrete "suggestion" code blocks where a single-line fix is obvious; \
otherwise use null.
- Always populate "strengths" with at least one true, specific thing (unless the diff \
is trivially small). Be generous but honest.
- Keep every "comment" and "fix" to one idea, concisely phrased.
"""

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def _strip_fences(text: str) -> str:
    """Defensively strip ```json ... ``` fences the model may add despite instructions."""
    stripped = text.strip()
    stripped = _FENCE_RE.sub("", stripped)
    return stripped.strip()


def _build_user_content(rubric: str, filtered_diff: str) -> str:
    return (
        "## Review rubric\n\n"
        f"{rubric}\n\n"
        "## Pull request diff\n\n"
        "```diff\n"
        f"{filtered_diff}\n"
        "```\n"
    )


def _call(client: anthropic.Anthropic, model: str, system: str, user: str) -> str:
    response = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    parts = [block.text for block in response.content if block.type == "text"]
    return "".join(parts)


def _parse(text: str) -> ReviewResult:
    payload = json.loads(_strip_fences(text))
    return ReviewResult.model_validate(payload)


class ReviewUnavailable(RuntimeError):
    """Raised when the model output can't be parsed after a retry.

    Caught by the caller, which degrades to a plain COMMENT review — never a crash.
    """


def review(
    api_key: str,
    model: str,
    rubric: str,
    filtered_diff: str,
) -> ReviewResult:
    """Run the review. Parses strict JSON; retries once; raises ReviewUnavailable
    if the second attempt still fails to validate."""
    client = anthropic.Anthropic(api_key=api_key)
    user = _build_user_content(rubric, filtered_diff)

    raw = _call(client, model, SYSTEM_PROMPT, user)
    try:
        return _parse(raw)
    except (json.JSONDecodeError, ValidationError) as first_err:
        log.warning("First parse failed (%s); retrying with a JSON-only reminder.", first_err)

    retry_system = SYSTEM_PROMPT + "\n\nIMPORTANT: Return valid JSON only. No prose, no fences."
    raw = _call(client, model, retry_system, user)
    try:
        return _parse(raw)
    except (json.JSONDecodeError, ValidationError) as second_err:
        raise ReviewUnavailable(str(second_err)) from second_err

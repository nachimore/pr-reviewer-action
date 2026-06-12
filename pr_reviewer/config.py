"""Read & validate environment/inputs into a typed config.

Composite-action inputs are exported as ``INPUT_*`` env vars by ``action.yml``;
GitHub injects ``GITHUB_*``. We hard-fail on anything genuinely required.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List


class ConfigError(RuntimeError):
    """Raised when a required input is missing — a genuine, exit-non-zero failure."""


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Missing required input: {name}")
    return value


def _split_globs(raw: str) -> List[str]:
    return [g.strip() for g in raw.split(",") if g.strip()]


@dataclass(frozen=True)
class Config:
    anthropic_api_key: str
    github_token: str
    github_repository: str  # "owner/repo"
    event_path: str  # GITHUB_EVENT_PATH
    model: str
    rubric_path: str
    max_diff_bytes: int
    ignore_globs: List[str] = field(default_factory=list)

    @property
    def owner(self) -> str:
        return self.github_repository.split("/", 1)[0]

    @property
    def repo(self) -> str:
        return self.github_repository.split("/", 1)[1]


DEFAULT_MODEL = "claude-sonnet-4-6"
DEFAULT_RUBRIC_PATH = ".github/pr-review-rubric.md"
DEFAULT_MAX_DIFF_BYTES = 400_000
DEFAULT_IGNORE_GLOBS = "*.lock,package-lock.json,*.svg,dist/**,build/**"


def load() -> Config:
    """Build a Config from the environment. Hard-fails on missing required keys."""
    raw_max = os.environ.get("INPUT_MAX_DIFF_BYTES", "").strip() or str(DEFAULT_MAX_DIFF_BYTES)
    try:
        max_diff_bytes = int(raw_max)
    except ValueError as exc:
        raise ConfigError(f"max_diff_bytes must be an integer, got {raw_max!r}") from exc

    return Config(
        anthropic_api_key=_required("INPUT_ANTHROPIC_API_KEY"),
        github_token=_required("GITHUB_TOKEN"),
        github_repository=_required("GITHUB_REPOSITORY"),
        event_path=_required("GITHUB_EVENT_PATH"),
        model=os.environ.get("INPUT_MODEL", "").strip() or DEFAULT_MODEL,
        rubric_path=os.environ.get("INPUT_RUBRIC_PATH", "").strip() or DEFAULT_RUBRIC_PATH,
        max_diff_bytes=max_diff_bytes,
        ignore_globs=_split_globs(
            os.environ.get("INPUT_IGNORE_GLOBS", "").strip() or DEFAULT_IGNORE_GLOBS
        ),
    )

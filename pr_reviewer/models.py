"""Pydantic models for the strict-JSON contract Claude must return.

The model is instructed to emit exactly this shape (see ``claude.py``). Validation
here is the gate: anything that doesn't parse triggers a retry, then graceful
degradation — the PR check never crashes on a model hiccup.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class Verdict(str, Enum):
    """Overall review verdict. Capped at comment/request_changes — the Action
    never auto-approves; a human always merges (see README "How it stays safe")."""

    comment = "comment"
    request_changes = "request_changes"


class Severity(str, Enum):
    """Three tiers that map straight onto the review-body section headers."""

    must_fix = "must_fix"
    should_fix = "should_fix"
    nit = "nit"


class Finding(BaseModel):
    path: str = Field(..., description="Repo-relative file path the finding is about.")
    line: int = Field(..., description="1-based line number on the RIGHT (new) side of the diff.")
    severity: Severity
    comment: str = Field(..., description="What's wrong and why — one idea, concise.")
    fix: str = Field(..., description="The concrete action to take (rendered after a → arrow).")
    suggestion: Optional[str] = Field(
        None, description="Optional replacement code for that line/range, or null."
    )
    line_anchorable: bool = Field(
        ...,
        description=(
            "True if the finding is about a specific line (posts inline); "
            "False for whole-file/structural points (body only)."
        ),
    )


class ReviewResult(BaseModel):
    verdict: Verdict
    summary: str = Field(..., description="1-2 sentence overall assessment.")
    strengths: List[str] = Field(
        default_factory=list, description="What was done well — short, specific, reviewer voice."
    )
    findings: List[Finding] = Field(default_factory=list)

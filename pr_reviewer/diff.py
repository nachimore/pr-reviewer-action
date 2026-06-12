"""Unified-diff parsing — the robustness centerpiece.

The GitHub reviews API rejects inline comments on lines that aren't part of the
diff. Models occasionally reference lines outside the hunks, so before posting we
build, per file, the exact set of RIGHT-side (new) line numbers a comment may
anchor to: every added (`+`) and context (` `) line. Findings whose `(path, line)`
isn't in that set are dropped upstream (see review.py), never sent to the API.

Ignored files (per ``ignore_globs``) are filtered here so they never reach Claude.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from typing import Dict, List, Set

# @@ -old_start,old_count +new_start,new_count @@ (counts optional → default 1)
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass
class ParsedDiff:
    """Result of parsing a unified diff."""

    valid_lines: Dict[str, Set[int]]  # file -> RIGHT-side line numbers a comment may anchor to
    filtered_text: str  # the diff text minus ignored files (this is what Claude sees)
    ignored_files: List[str]  # paths dropped by ignore_globs (for logging)


def matches_any(path: str, globs: List[str]) -> bool:
    """True if ``path`` matches any ignore glob.

    Patterns containing ``/`` match against the full path; ``dir/**`` matches
    anything under ``dir/``. Bare patterns (no slash) match the basename, so
    ``*.lock`` catches ``deep/nested/yarn.lock`` and ``package-lock.json`` catches
    it at any depth.
    """
    basename = path.rsplit("/", 1)[-1]
    for glob in globs:
        if glob.endswith("/**"):
            prefix = glob[:-3]
            if path == prefix or path.startswith(prefix + "/"):
                return True
        if "/" in glob:
            if fnmatch.fnmatch(path, glob):
                return True
        else:
            if fnmatch.fnmatch(basename, glob):
                return True
    return False


def _new_path_from_header(line: str) -> str:
    """Extract the new-file path from a ``+++ b/path`` header."""
    raw = line[len("+++ ") :].strip()
    if raw == "/dev/null":
        return ""
    # Strip a single leading "b/" (git's default destination prefix).
    if raw.startswith("b/"):
        raw = raw[2:]
    return raw


def parse(raw_diff: str, ignore_globs: List[str]) -> ParsedDiff:
    """Parse a unified diff into a validation map + a filtered diff text.

    Walks each file's hunks, tracking the new-side line counter, recording every
    addable/commentable RIGHT-side line. Files matching ``ignore_globs`` are
    excluded from both the map and the filtered text.
    """
    valid_lines: Dict[str, Set[int]] = {}
    ignored_files: List[str] = []
    kept_blocks: List[List[str]] = []

    current_path = ""
    current_block: List[str] = []
    keep_current = True
    new_lineno = 0

    def flush() -> None:
        if current_block and keep_current:
            kept_blocks.append(current_block)

    for line in raw_diff.splitlines():
        if line.startswith("diff --git "):
            # New file section — close out the previous one.
            flush()
            current_block = [line]
            current_path = ""
            keep_current = True
            new_lineno = 0
            continue

        if not current_block:
            # Preamble before the first "diff --git" (rare) — ignore.
            continue

        current_block.append(line)

        if line.startswith("+++ "):
            current_path = _new_path_from_header(line)
            if current_path and matches_any(current_path, ignore_globs):
                keep_current = False
                ignored_files.append(current_path)
            elif current_path:
                valid_lines.setdefault(current_path, set())
            continue

        hunk = _HUNK_RE.match(line)
        if hunk:
            new_lineno = int(hunk.group(1))
            continue

        if not current_path or not keep_current:
            continue

        # Within a hunk body: classify by the leading marker.
        if line.startswith("+"):
            valid_lines[current_path].add(new_lineno)
            new_lineno += 1
        elif line.startswith("-"):
            # Removed from the new side — not commentable on RIGHT.
            pass
        elif line.startswith("\\"):
            # "\ No newline at end of file" — metadata, not a real line.
            pass
        else:
            # Context line (leading space, or a blank line inside a hunk).
            valid_lines[current_path].add(new_lineno)
            new_lineno += 1

    flush()

    # Drop files that were ignored (their keys may have been seeded before the
    # ignore check on a malformed diff; keep the map clean).
    for ignored in ignored_files:
        valid_lines.pop(ignored, None)

    filtered_text = "\n".join("\n".join(block) for block in kept_blocks)
    if filtered_text:
        filtered_text += "\n"

    return ParsedDiff(
        valid_lines=valid_lines,
        filtered_text=filtered_text,
        ignored_files=ignored_files,
    )

"""Tests for ignore-glob matching."""

import pytest

from pr_reviewer.diff import matches_any

GLOBS = ["*.lock", "package-lock.json", "*.svg", "dist/**", "build/**"]


@pytest.mark.parametrize(
    "path,expected",
    [
        ("yarn.lock", True),
        ("deep/nested/yarn.lock", True),  # bare pattern matches basename at any depth
        ("package-lock.json", True),
        ("frontend/package-lock.json", True),
        ("logo.svg", True),
        ("dist/bundle.js", True),
        ("dist/sub/dir/x.js", True),
        ("build/output.txt", True),
        ("src/app.py", False),
        ("dist", True),  # dir/** also matches the directory entry itself
        ("notdist/file.js", False),
        ("README.md", False),
    ],
)
def test_matches_any(path, expected):
    assert matches_any(path, GLOBS) is expected


def test_empty_globs_match_nothing():
    assert matches_any("anything.lock", []) is False

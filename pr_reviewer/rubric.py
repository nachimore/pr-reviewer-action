"""Load the review rubric from the consumer repo, or fall back to a built-in default.

Keeping the rubric in the *consumer* repo (default ``.github/pr-review-rubric.md``)
is the whole point: each project tunes what "good" means without forking the Action.
The built-in default means the Action works with zero config.
"""

from __future__ import annotations

import os

DEFAULT_RUBRIC = """\
# Default PR review rubric

Review like a thoughtful senior engineer. Prioritise, in order:

1. **Correctness & bugs** — logic errors, off-by-one, null/None handling, race
   conditions, incorrect error handling, broken edge cases.
2. **Security** — hard-coded secrets, injection (SQL/shell/template), missing
   authz/authn checks, unsafe deserialization, path traversal.
3. **Error handling & resilience** — swallowed exceptions, missing timeouts,
   unbounded retries, resource leaks.
4. **Tests** — is new behaviour covered? Are the tests meaningful or tautological?
5. **Readability & maintainability** — unclear names, dead code, duplicated logic,
   functions that do too much.

Style nits (formatting, import order, naming preferences) are low-severity — mark
them `nit` and keep them brief. Never block a PR on style alone.

Credit what is done well. Be specific and concrete; reference the actual code.
"""


def load(rubric_path: str) -> str:
    """Return the rubric text: the file if it exists in the checkout, else the default."""
    if rubric_path and os.path.isfile(rubric_path):
        with open(rubric_path, "r", encoding="utf-8") as handle:
            text = handle.read().strip()
        if text:
            return text
    return DEFAULT_RUBRIC

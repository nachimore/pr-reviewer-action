# PR review rubric

Copy this file into your repo at `.github/pr-review-rubric.md` and edit it to match
how your team reviews. The Action reads it on every run; if it's absent, a sensible
built-in default is used instead.

Review like a thoughtful senior engineer. Be specific, reference the actual code, and
credit what was done well. Prioritise in this order:

## 1. Correctness & bugs (highest priority)

- Logic errors, off-by-one, wrong operators, inverted conditions.
- Null / `None` / undefined handling and unhandled edge cases.
- Concurrency: races, shared mutable state, missing locks.
- Incorrect or missing error handling around fallible calls.

## 2. Security

- Hard-coded secrets, API keys, or tokens.
- Injection: SQL, shell, template, or command injection from unsanitised input.
- Missing authentication / authorization checks on protected paths.
- Unsafe deserialization, path traversal, SSRF.

## 3. Error handling & resilience

- Swallowed or over-broad exceptions that hide failures.
- Missing timeouts on network/IO; unbounded retries or loops.
- Resource leaks (files, sockets, connections not closed).

## 4. Tests

- Is the new behaviour covered by a test?
- Are the tests meaningful, or do they assert tautologies?
- Are failure paths and edge cases exercised, not just the happy path?

## 5. Readability & maintainability

- Unclear names, dead code, copy-pasted logic.
- Functions doing too much; missing or misleading docstrings/comments.

## Severity guidance

- `must_fix` — correctness or security defects that should block merge.
- `should_fix` — real issues worth addressing but not merge-blocking.
- `nit` — style, naming, formatting preferences. Keep these brief and never block on them.

Do not nitpick formatting that a linter/formatter already owns.

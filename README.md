# pr-reviewer-action

A reusable GitHub Action that reviews pull requests with the Claude API and posts a single, batched review with inline suggestions.

The review logic is written from scratch — not a wrapper around another action. It fetches the PR diff, validates which lines are actually commentable, sends the diff to Claude with a pluggable rubric, parses a strict-JSON response, and posts one batched review through the GitHub reviews API.

## Why

PR review turnaround is often measured in days, not hours. A first-pass automated review — correctness, security, error handling, tests — lands within minutes of a push, so humans review code that's already had the obvious issues flagged. It never merges for you; a human always does.

## How it works

```mermaid
flowchart LR
    A[pull_request event] --> B[Fetch PR diff]
    B --> C[Parse + validate diff lines<br/>apply ignore globs]
    C --> D[Claude<br/>diff + rubric]
    D --> E[Strict JSON<br/>pydantic-validated]
    E --> F[Drop findings on<br/>lines not in the diff]
    F --> G[Batched review<br/>inline + body + verdict]
```

The robustness detail that makes this real: the GitHub reviews API **rejects** inline comments on lines that aren't part of the diff. The diff parser builds, per file, the exact set of commentable RIGHT-side line numbers; any finding whose location isn't in that set is dropped before posting. No API rejections, no crashes.

## Quick start

**1. Add your Anthropic key** as a repo secret named `ANTHROPIC_API_KEY` (Settings → Secrets and variables → Actions).

**2. Add a workflow** at `.github/workflows/pr-review.yml`:

```yaml
name: pr-review
on:
  pull_request:
    types: [opened, synchronize, reopened]
permissions:
  contents: read
  pull-requests: write
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: nachimore/pr-reviewer-action@v1
        with:
          anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
```

**3. (Optional) Add a rubric** at `.github/pr-review-rubric.md` to tune what "good" means for your team. Copy [`examples/pr-review-rubric.md`](examples/pr-review-rubric.md) as a starting point. With no rubric, a sensible built-in default is used.

## Inputs

| input | required | default | notes |
|-------|----------|---------|-------|
| `anthropic_api_key` | yes | — | Pass via secrets. |
| `github_token` | no | `${{ github.token }}` | Needs `pull-requests: write`. |
| `model` | no | `claude-sonnet-4-6` | Any Claude model string. |
| `rubric_path` | no | `.github/pr-review-rubric.md` | Relative to consumer repo root; falls back to a built-in default. |
| `max_diff_bytes` | no | `400000` | Above this, the review is skipped and a notice is posted. |
| `ignore_globs` | no | `*.lock,package-lock.json,*.svg,dist/**,build/**` | Comma-separated; these files never reach Claude. |

## Demo

This repo dogfoods itself: every PR triggers the [`self-review`](.github/workflows/self-review.yml) workflow.

<!-- Replace with a screenshot of a real posted review, e.g. docs/demo-review.png -->
<!-- ![Example review](docs/demo-review.png) -->

## How it stays safe

- **Diff-line validation.** Inline comments are only ever posted on lines that exist in the diff (added or context lines, RIGHT side). Hallucinated or out-of-hunk locations are dropped, with a count logged.
- **Never auto-merges, never auto-approves.** The verdict is capped at `COMMENT` or `REQUEST_CHANGES`. A human always merges.
- **Size cap.** Diffs over `max_diff_bytes` are skipped with a posted notice rather than blindly sent.
- **Graceful degradation.** Unparseable model output retries once, then posts a "couldn't complete" notice and exits 0 — a model hiccup never fails the PR check.

## Limitations

- Each run is stateless — the latest commit is reviewed fresh; there's no threaded re-review state across pushes.
- Single structured call per PR (no conversational/agentic loop).
- Anthropic only — no multi-provider routing.
- Very large diffs are skipped, not chunked.

## Tuning

- **Rubric** — the highest-leverage knob. Edit `.github/pr-review-rubric.md` to match your team's priorities and severity bar.
- **Model** — set `model:` to trade cost for capability.
- **Severity** — findings are tiered `must_fix` / `should_fix` / `nit`; only a `must_fix` produces a `REQUEST_CHANGES` verdict.

## Development

```bash
pip install -r requirements.txt pytest
pytest -q
```

Module layout: [`review.py`](review.py) orchestrates; [`pr_reviewer/`](pr_reviewer/) holds the pieces — `config`, `github_api`, `diff` (line validation), `claude` (API + JSON parse), `format` (review body), `rubric`, `models` (the JSON contract).

## License

MIT © Nachiket More

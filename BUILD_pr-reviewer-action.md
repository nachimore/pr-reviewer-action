# Claude Code build plan — `pr-reviewer-action`

Paste this whole file into Claude Code as the task brief. Build under the GitHub account `nachimore`.
Stop at each **HUMAN CHECKPOINT** and ask me before proceeding.

---

## Who this is for / positioning

Owner: Nachiket More, Founding Engineer at BeHooked, targeting Applied AI / LLM Engineer roles.
GitHub handle: `nachimore`. Portfolio: `nachiketmore.com`. This repo is linked from the résumé and
the portfolio Work section, so it must be real, clean, and defensible.

## Non-negotiable rules

1. **Audit before claiming. Never fabricate.** No invented numbers, no fake usage stats. Every number
   in the README comes from a real run I can reproduce; otherwise use `TODO(measure)`.
2. **Sanitize.** Nothing from BeHooked's private code ships: no secrets, keys, internal URLs, customer
   data, credit/pricing logic, or provider identities. Keep the default rubric generic.
3. **No dead links.** Only link the portfolio/other repos once they exist.
4. **License:** MIT unless I say otherwise at checkpoint 0.
5. **README standard:** one-line what-it-is → problem → how it works (Mermaid diagram) → setup/usage →
   limitations (honest) → link back to `nachiketmore.com`. No emoji, plain technical prose, no filler.
6. Create the repo **private first**; flip to public only after I approve at the final checkpoint.
7. Match my style in prose: brief, plain, technical, no em dashes, no filler.

## HUMAN CHECKPOINT 0 — before any code

Confirm: license (default MIT), and the `ANTHROPIC_API_KEY` to use for the demo run (as a repo
secret; never commit it).

---

## What

A GitHub Action that runs Claude against a configurable rubric on every pull request and posts a
structured review. Consumable by others as `uses: nachimore/pr-reviewer-action@v1`.

## Architecture (locked)

- **Language:** Python, using the official `anthropic` SDK. Not raw HTTP.
- **Model:** `claude-sonnet-4-6` (configurable via input).
- **Action type:** composite action (`action.yml` at repo root) that sets up Python and runs the
  package. Not a single-file script.
- **Package layout:** a `pr_reviewer/` package, not one file. Suggested modules:
  - `__main__.py` — entrypoint, reads env/inputs, orchestrates
  - `github_client.py` — fetch PR diff + metadata, post review + inline comments
  - `reviewer.py` — build the prompt, call Claude, parse the response
  - `rubric.py` — load/merge the rubric
  - `format.py` — render the review body, group findings, map inline comments
  - `models.py` — the typed contract (dataclasses / pydantic)
- **Safety cap (locked):** the action may post a review of type `COMMENT` or `REQUEST_CHANGES` only.
  It must **never** post `APPROVE` or auto-merge. A human always merges.

## Trigger behavior (decision — default; make it a configurable input `trigger_mode`)

Default `trigger_mode: smart`:
- Run on `opened` and `reopened`.
- Run on `synchronize`, but only if the head SHA changed since the last review, and skip if a review
  by this action is already in flight for the PR.
- Rationale: reviewing every push is noisy and burns tokens on trivial commits; reviewing only on
  open lets the review go stale after the first fix. Smart/debounced is the middle ground.

Also support `trigger_mode: on_open` (opened/reopened only). If I told you to flip the default to
`on_open`, do that instead.

## The model contract (locked JSON)

Claude must return JSON matching:
```
{
  "strengths": [string, ...],          // always present, may be short
  "findings": [
    {
      "severity": "must_fix" | "should_fix" | "nit",
      "path": string,                  // file path
      "line": number | null,           // null if whole-file / structural
      "line_anchorable": boolean,      // true => post as inline comment
      "problem": string,
      "fix": string
    }, ...
  ],
  "summary_verdict": "comment" | "request_changes"
}
```
Validate strictly; on parse failure, retry once with a "return only valid JSON" reminder, then fail
soft with a clear log rather than posting garbage.

## Review body format (locked — reproduce exactly)

```
## Code Review

### What's Good
- <strength>
- <strength>

### Issues

**Must Fix**
- `path` — problem. → fix

**Should Fix**
- `path` — problem. → fix

**Nit**
- `path` — problem. → fix
```
Rules: strengths section always present. Omit any tier with no findings (no empty headers). No emoji.
Findings where `line_anchorable` is true post as **inline review comments** on the specific line;
structural / whole-file findings appear **only** in the review body. `summary_verdict` maps to the
GitHub review event (`COMMENT` or `REQUEST_CHANGES`).

## Inputs (`action.yml`)

- `anthropic_api_key` (required)
- `model` (default `claude-sonnet-4-6`)
- `rubric_path` (default a bundled `default_rubric.md`)
- `trigger_mode` (default `smart`)
- `max_diff_bytes` (guard for huge PRs; if exceeded, review changed files up to the cap and note the
  truncation in the body — never silently drop)
- `github_token` (default `${{ github.token }}`)

## Rubric

Ship a sensible `default_rubric.md` (correctness, tests, security, error handling, readability,
API/interface design). Let users override with `rubric_path` (markdown or YAML). Keep the default
generic — no BeHooked-specific rubric items.

## Tests (minimal but real)

- JSON contract parsing (valid, invalid, retry path)
- review-body rendering: tier grouping, empty-tier omission, format string
- inline-vs-body routing based on `line_anchorable`
- verdict → GitHub event mapping
No live API calls in tests; mock the SDK.

## README + demo

- Problem statement, Mermaid diagram of the flow (PR event → diff → Claude → parse → post review +
  inline comments), setup (add the action to a workflow, set the `ANTHROPIC_API_KEY` secret), inputs
  table, limitations, tuning tips.
- **Real demo PR inside this repo**: open a PR with a deliberately flawed change, let the action run
  against the real key, and screenshot the actual posted review + one inline comment. Put the
  screenshot in the README. Real run, not mocked.
- **Do not** put any "review turnaround improved from ~1 day to <2 hrs" claim in this repo. That
  belongs to the BeHooked internal context, not this generic public tool.

## Definition of done

Public repo (after checkpoint), `v1` tag, working demo PR with a real screenshot, tests green in CI,
topics `github-actions` `code-review` `claude` `ai-tools`, README complete.

## HUMAN CHECKPOINT 1

Show me the demo PR review output and the README before tagging `v1`.

## Final checkpoint — before public

Confirm it builds/runs clean from a fresh clone; confirm no secrets in git history (not just the
working tree); flip to public, add topics, pin to the `nachimore` profile; verify the résumé/portfolio
link resolves. Report the public URL.

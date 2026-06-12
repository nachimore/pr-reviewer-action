# Build Plan — `pr-reviewer-action`

A reusable GitHub Action that reviews pull requests with the Claude API. The review
logic is written from scratch (not a wrapper around `claude-code-action`): it fetches
the PR diff, sends it to Claude with a configurable rubric, parses a strict-JSON
response, validates the suggested comment locations against the diff, and posts a single
batched review through the GitHub reviews API.

This is a portfolio repo. It must read as deliberate applied-AI engineering: clean module
boundaries, defensible robustness (diff-line validation, graceful degradation), and a
README a reviewer can skim in 60 seconds.

---

## 1. Goals & non-goals

**Goals**
- Composite action consumable as `uses: nachimore/pr-reviewer-action@v1`.
- Own review logic in Python: diff → Claude → strict JSON → validated review.
- Pluggable rubric living in the *consumer* repo.
- Batched pending review with inline suggestions and a correct event type
  (`COMMENT` / `APPROVE` / `REQUEST_CHANGES`).
- Repo dogfoods itself; a demo PR shows real output.

**Non-goals**
- No conversational/agentic loop — single structured call per PR.
- No multi-provider routing. Anthropic only.
- No incremental/threaded re-review state across pushes (each run is stateless; latest
  commit is reviewed fresh).

---

## 2. Final repo layout

```
pr-reviewer-action/
├── action.yml                 # composite action definition + inputs
├── review.py                  # entrypoint: orchestrates the whole run
├── pr_reviewer/
│   ├── __init__.py
│   ├── config.py              # read & validate env/inputs
│   ├── github_api.py          # diff fetch, reviews API (pending + submit)
│   ├── diff.py                # unified-diff parse → valid {file: {lines}} map
│   ├── claude.py              # Anthropic call + JSON parse/validate
│   ├── format.py              # findings + strengths → Code Review markdown body
│   ├── rubric.py              # load rubric file, fall back to built-in default
│   └── models.py              # pydantic models for the JSON contract
├── requirements.txt
├── examples/
│   └── pr-review-rubric.md    # sample rubric a consumer would copy
├── .github/workflows/
│   └── self-review.yml        # dogfood = the live demo
├── README.md
└── LICENSE                    # MIT, "Nachiket More"
```

(A single-file `review.py` is acceptable if the package split feels heavy, but the module
split above is the stronger portfolio signal. Prefer it unless it bloats.)

---

## 3. `action.yml` (composite)

Inputs:

| input | required | default | notes |
|-------|----------|---------|-------|
| `anthropic_api_key` | yes | — | passed through to env |
| `github_token` | no | `${{ github.token }}` | needs `pull-requests: write` |
| `model` | no | `claude-sonnet-4-6` | model string is an input so it's tunable |
| `rubric_path` | no | `.github/pr-review-rubric.md` | relative to consumer repo root |
| `max_diff_bytes` | no | `400000` | above this, skip review + post a notice |
| `ignore_globs` | no | `*.lock,package-lock.json,*.svg,dist/**,build/**` | comma-separated |

Runtime: `using: composite`. Steps: (1) `actions/setup-python@v5` pin 3.12, (2)
`pip install -r requirements.txt` (path resolved via `${{ github.action_path }}`), (3) run
`python ${{ github.action_path }}/review.py` with all inputs exported as `INPUT_*` env vars
plus `GITHUB_TOKEN`, `GITHUB_REPOSITORY`, `GITHUB_EVENT_PATH`.

---

## 4. `review.py` orchestration (the spine)

Pseudocode for the entrypoint — each step delegates to a module:

```
1. cfg = config.load()                      # env → typed config; hard-fail on missing keys
2. event = read GITHUB_EVENT_PATH json      # get pr number + head sha
3. raw_diff = github_api.get_pr_diff(...)   # Accept: application/vnd.github.v3.diff
4. if len(raw_diff) > cfg.max_diff_bytes:
       github_api.post_simple_comment("Diff too large for automated review (N bytes).")
       exit 0
5. valid_lines = diff.parse_addable_lines(raw_diff, cfg.ignore_globs)
       # {filepath: set(int line numbers on RIGHT side)}; also the filtered diff text
6. rubric = rubric.load(cfg.rubric_path)    # file or built-in default
7. result = claude.review(filtered_diff, rubric, cfg.model)   # -> ReviewResult
8. inline = [c for c in result.findings if c.line_anchorable
             and c.path in valid_lines and c.line in valid_lines[c.path]]
       # drop hallucinated/uncommentable locations; log how many were dropped
9. body = format.review_body(result)        # Code Review markdown (§6a)
10. github_api.post_review(pr, head_sha, inline, event=map_verdict(result.verdict),
                           body=body)
```

Exit non-zero only on genuine failures (auth, API error). A clean "no issues found" is a
success that posts a `COMMENT` review whose body is just the **What's Good** section (the
Action never auto-approves — see §6).

---

## 5. Diff handling — `diff.py`

The robustness detail that makes this real: **the GitHub reviews API rejects comments on
lines that aren't part of the diff.** The model will sometimes reference lines outside the
hunks. So:

- Parse the unified diff hunk headers (`@@ -a,b +c,d @@`) per file.
- Walk each hunk, tracking the new-file line counter; record every added (`+`) and context
  line number into `valid_lines[file]`. (Comments are allowed on added and context lines on
  the RIGHT side.)
- Apply `ignore_globs` filtering here so ignored files never reach Claude.
- Return both the filtered diff text (to send) and the `valid_lines` map (to validate
  against in step 8).

Findings whose `(path, line)` aren't in the map are dropped, with a count logged. This is
worth a sentence in the README under "limitations / how it stays safe."

---

## 6. Claude call & JSON contract — `claude.py` + `models.py`

**Endpoint:** `POST https://api.anthropic.com/v1/messages`, headers
`x-api-key`, `anthropic-version: 2023-06-01`, `content-type: application/json`.
`max_tokens` ~4000. `model` from config.

**System prompt** instructs: act as a senior code reviewer; apply the provided rubric;
return **only** valid JSON matching the schema, no prose, no markdown fences. Be specific;
prefer concrete `suggestion` blocks; do not invent line numbers — only comment on lines
present in the diff.

**User content:** the rubric, then the filtered diff.

**JSON contract** (pydantic models in `models.py`):

```json
{
  "verdict": "comment | request_changes",
  "summary": "1-2 sentence overall assessment",
  "strengths": [
    "what was done well — short, specific, reviewer voice"
  ],
  "findings": [
    {
      "path": "src/foo.py",
      "line": 42,
      "severity": "must_fix | should_fix | nit",
      "comment": "what's wrong and why — one idea, concise",
      "fix": "the concrete action to take (rendered after a → arrow)",
      "suggestion": "optional replacement code for that line/range, or null",
      "line_anchorable": true
    }
  ]
}
```

Notes on the contract:
- `severity` is exactly the three tiers `must_fix | should_fix | nit` so it maps straight
  onto the review-body section headers (§6a) with no translation.
- `strengths` drives the **What's Good** section — never omit it from the schema; the model
  should always find something true to credit (empty list only if the diff is trivially small).
- `fix` is the concrete remedy; the body formatter renders each finding as
  `` `path` — <comment>. → <fix> ``.
- `line_anchorable`: the model marks whether the finding is about a specific line (inline
  comment) or a whole-file/structural point (body only — e.g. "file is 2,279 lines → split it").
- `verdict` is capped at `comment | request_changes` — no `approve` (see mapping below).

Parsing: strip any stray ```` ```json ```` fences defensively, `json.loads`, validate with
pydantic. On parse failure: retry once with a terse "return valid JSON only" reminder; if it
still fails, post a `COMMENT` review saying automated review couldn't be completed and exit 0
(don't fail the PR check on a model hiccup).

**Comment body assembly (inline comments):** for each `line_anchorable` finding, the inline
comment body is the `comment` text, then `→ <fix>`, then if `suggestion` is non-null append a
` ```suggestion ` block. Use the 4-backtick/tilde escaping rule when the suggestion itself
contains a fence (carry over the edge-case handling from the github-pr-review skill).

**Verdict → event mapping (locked):** `request_changes` → `REQUEST_CHANGES`; everything else
→ `COMMENT`. **The Action never auto-approves** — a human always merges. There is no
`approve` verdict in the contract. (An `allow_approve` input could be added later if wanted,
but ships off.)

---

## 6a. Review body format — `format.py` (the posted comment)

The review *body* (submitted with the review in §7, step 2) is assembled from `summary`,
`strengths`, and the non-`line_anchorable` findings grouped by severity. This is the part a
human reads first, so the format is fixed — reproduce it exactly, plain markdown, no emoji,
reviewer voice:

```markdown
## Code Review

### What's Good
- <strength>
- <strength>

### Issues

**Must Fix**
- `path/to/file` — <comment>. → <fix>

**Should Fix**
- `path/to/file` — <comment>. → <fix>

**Nit**
- `path/to/file` — <comment>. → <fix>
```

Formatting rules:
- Bullets: one idea each, ~12 words max, start with the file path in backticks where a file
  is implicated; otherwise lead with the action.
- Omit any severity tier that has no findings. Omit the entire **Issues** section if there
  are none (a clean PR shows only **What's Good**).
- `line_anchorable` findings go **inline** on the code (§6) AND are *not* repeated in the
  body. Whole-file / structural findings (`line_anchorable: false`) appear only in the body.
- Never emit placeholder text or "misc/minor" filler — if a section is empty, drop it.

---

## 7. GitHub reviews API — `github_api.py`

Two-call pending-review pattern (same shape as the github-pr-review skill):

1. `POST /repos/{owner}/{repo}/pulls/{n}/reviews` with `commit_id=head_sha` and a
   `comments[]` array (`path`, `line`, `side=RIGHT`, `body`) built from the
   `line_anchorable` findings whose location passed diff validation (§5). Returns a
   `PENDING` review id.
2. `POST /repos/{owner}/{repo}/pulls/{n}/reviews/{id}/events` with `event` (from the verdict
   mapping) and `body` = the formatted **Code Review** markdown from §6a.

If there are no inline comments, skip the `comments[]` array and submit a review with the
formatted body + verdict only. Auth via `Authorization: Bearer {GITHUB_TOKEN}`. Use
`requests` or stdlib `urllib`; `requests` is fine, add to requirements.

---

## 8. Rubric — `rubric.py` + `examples/pr-review-rubric.md`

`rubric.load(path)`: if the file exists in the consumer checkout, read it; else use a
sensible built-in default string so the Action works with zero config. Ship a real example
under `examples/` covering: correctness/bugs, security (secrets, injection, authz),
error handling, tests, readability, and "leave style nits low-severity." Keep it markdown so
it's human-editable and self-documenting.

---

## 9. Demo / dogfood — `.github/workflows/self-review.yml`

```yaml
name: self-review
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
      - uses: ./                      # the local action
        with:
          anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
          rubric_path: examples/pr-review-rubric.md
```

The demo PR (manual step §11) triggers this and produces the screenshot.

---

## 10. README requirements

In order: one-line what-it-is → the problem it solves (slow PR turnaround; cite the
day → <2hr framing if accurate) → **Mermaid architecture diagram** (PR event → fetch diff →
parse/validate → Claude → JSON → batched review) → Quick start (3 steps: add
`ANTHROPIC_API_KEY` secret, add the workflow, add a rubric) → inputs table → **screenshot of
a real posted review** → How it stays safe (diff-line validation, never auto-merges, size
cap) → Limitations → Tuning (rubric, model, severity) → License. Minimal surface, dense
substance.

---

## 11. Manual steps Nachiket must do (cannot be automated here)

1. Create the GitHub repo `pr-reviewer-action` and push.
2. Add repo secret `ANTHROPIC_API_KEY`.
3. Open a demo PR against the repo (e.g. a small intentional bug) to trigger `self-review`.
4. Screenshot the posted review; drop it in `README.md` (e.g. `docs/demo-review.png`).
5. Repo settings → topics: `github-actions`, `code-review`, `claude`, `ai-tools`.
6. Pin to GitHub profile.
7. Tag a release `v1` so `@v1` consumers work.

---

## 12. Acceptance criteria

- Public repo; `self-review` workflow runs green on a PR and posts one batched review.
- A demo PR exists with a real review visible; screenshot in README.
- Comments only ever land on lines that exist in the diff (no API rejections).
- Bad/empty model output degrades to a COMMENT, never crashes the check.
- README has the Mermaid diagram, inputs table, and screenshot.

---

## 13. Locked decisions

1. **Auto-approve:** no. The Action caps at `COMMENT` / `REQUEST_CHANGES`; a human always
   merges. No `approve` verdict in the contract.
2. **Default model:** `claude-sonnet-4-6` (an `action.yml` input, so tunable per consumer).
3. **GitHub handle:** `nachimore` → repo at `github.com/nachimore/pr-reviewer-action`.
4. **Structure:** package split (`pr_reviewer/` modules), not a single-file script.
5. **Review body:** fixed **Code Review** format per §6a — `What's Good` always present,
   issues grouped `Must Fix / Should Fix / Nit`, each `` `path` — problem. → fix ``.
   Line-specific findings post inline; structural findings live in the body only.

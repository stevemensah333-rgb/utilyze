# Handoff: Utilyze Pilot 0 (from Claude Code to a Codex operator session), 2026-12-12

## Read this first: you are the operator, not a worker
- `AGENTS.md` at the repo root is the **worker contract**: the rules for the Codex workers that the
  orchestrator launches inside `runs/<task_id>/`. Q1 qualified with that exact text. **Do not follow it
  as your own rules, and do not edit it** without Stephen's approval.
- Your rules as operator are in `CLAUDE.md` (written for Claude Code; they apply to any operator).
  The spec, `docs/superpowers/specs/2026-12-12-pilot0-design.md`, is the authority; if `CLAUDE.md` and
  the spec disagree, the spec wins; tell Stephen.
- Hard rules, short form:
  - Never run a real `codex exec` in tests or development. Tests use `tests/fakes/fake_codex.py`.
    Live runs only when Stephen's message says "live run approved", within the number he approves.
  - No API keys, no paid services. No `git push --force`, no visibility changes, no PRs/issues without asking.
    Pushing completed steps to the private `origin` (`main`) is allowed.
  - `pilot/verify.py` and `tasks/logistic_fit/check.py`: any change needs Omarion's review before
    the next live run (he signed off at `96a2956`; diagnostics were added since in `0982f29`/`ca56e8f`).
  - Evidence before claims: show the command and its output.
- Usage note: a Codex operator on the same login (tech@utilyze.ai) draws from the same usage pool as
  the workers. During live runs this mixes into the usage readings; say so in any report.

## Where things stand (`main` at the commit that adds this file)
- **M1 done** (single worker, verifier, CLI, fake Codex). Suite: 378 passed; ruff clean.
- **Q1 PASSED on attempt 2** (3/3 ACCEPTED, no human input). Full record: `reports/q1.md`, probe notes
  `reports/q1-probe-notes.md`.
- Pinned: model `gpt-5.6-luna`, reasoning effort `medium` (spec §5; `gpt-6.1-sol` is not in this
  account's catalog). Codex CLI 0.146.1. Worker venv: `<home>/.utilyze-pilot0-worker-venv` (ready).
- Live state lives outside the repo: queue DB and truth files under `<home>/.utilyze-pilot0/`, run
  worktrees under `<home>/.utilyze-pilot0-worktrees/` (tasks logistic_fit-0001..0008; seeds 101–108 used).
- **Live-run budget: none approved now.** All approved runs were used (8 total this session).

## Open items for Stephen
1. Usage readings after the Q1 runs (placeholder at the end of `reports/q1.md`).
2. Proposed `AGENTS.md` wording change (not applied): "If something you need is missing, stop and
   report `blocked`" → "…if a command you ran shows that something you need is missing…".
3. Run 0007's `duration_s` (monotonic clock) excluded ~4 min of likely laptop sleep; derive durations
   from wall-clock timestamps (or record both) before the M3 report.

## Next: Milestone 2 (approved, ON HOLD until Stephen says go)
- Plan: `docs/superpowers/plans/2026-12-12-pilot0-m2.md` (12 tasks: attempts table, retry/recovery,
  `pilot run --workers 2`, fake extensions, Q2/Q3 e2e on the fake). Decisions already taken:
  fresh retries use `run/<task_id>-a<n>` (spec §5.4 step 1); extra workers print why they exit;
  resume stays behind `PILOT_RESUME_ENABLED` (default off) and is tested only on the fake.
- Before building, re-read the M2 plan's tasks that touch the event parser and fake Codex: real
  event shapes are now known (fixture `tests/fixtures/real_events/probe1_model_not_found.jsonl`;
  real runs emit `agent_message` progress items with `status: "in_progress"`, `command_execution`,
  `file_change`, and `turn.completed.usage` with `cached_input_tokens`, `reasoning_output_tokens`).
- Process used so far: one task at a time, TDD (failing test first), a separate reviewer per task,
  full suite + ruff before every push, work on a branch, fast-forward `main` when green.

## Commands
```
uv sync
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
uv run pilot --help          # submit / run --once / status / verify / dry-run / setup-worker-env
uv run pilot dry-run --seed 1   # prints the exact codex argv; runs nothing
```

## Suggested first prompt for the Codex operator session
"You are the operator for this repo, not a worker. Read docs/HANDOFF.md, then CLAUDE.md, then the spec.
Treat AGENTS.md as the worker contract only; do not follow or edit it. Do not run any real `codex exec`
unless I say 'live run approved'. Confirm the state (run the test suite and show the output), then wait
for my instruction."

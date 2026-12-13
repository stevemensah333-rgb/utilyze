# CLAUDE.md — Utilyze Pilot 0 (Codex worker qualification)

## What this repo is

Pilot 0 proves that one Codex worker, on one machine, can take an admitted task, finish it
unattended, and leave a receipt that a separate verifier accepts or rejects. Then it proves the
same for two workers in parallel, with a queue and crash recovery.

Codex is the worker. **We do not build an agent.** We build the small Python orchestrator around
the Codex CLI: goals → admission → queue → runner → receipt → verifier.

Read `docs/superpowers/specs/2026-12-12-pilot0-design.md` before any non-trivial change.
It is the source of truth. If this file and the spec disagree, the spec wins; tell the user.

## Hard rules

1. **Never run a real `codex exec` in tests or during development.** Unit and integration
   tests use the fake Codex (`tests/fakes/fake_codex.py`). A real run happens only when the
   user's message says "live run approved". Real runs spend the team's shared usage allowance.
2. **Zero incremental spend.** No API keys, no paid services, no cloud resources. Do not set
   `CODEX_API_KEY` unless the user tells you to.
3. **No outward writes without asking**, with one exception. Local commits are fine. Pushing to
   the existing private `origin` (stevemensah333-rgb/utilyze) is allowed after each completed step.
   Never force-push, never change the repo's visibility, and never open PRs or issues or send
   messages without asking.
4. **Don't guess Codex CLI flags.** Use only flags listed in the spec's "Codex CLI facts"
   section or found in `docs/reference/codex-help.txt`. If something is missing, say so and stop.
5. **Evidence before claims.** Never say a test, run or check "passed" without showing the command
   and its output in the same message (use `verification-before-completion`).
6. **Don't import Utilyze governance vocabulary.** Terms like Writer02, Chat C, F01, GALAXY,
   crystallization HOLD do not belong in this code. This pilot has exactly one admission rule set
   (see spec). If a task seems to need them, stop and ask.
7. Stay in scope. The spec lists what is out of scope (router, knowledge graph, VM adapter,
   Codex SDK/Cloud, multiple VMs). Propose additions; don't build them.

## Stack and commands

- Python 3.12, managed with `uv`. Dependencies: numpy, scipy, pyyaml, jsonschema; dev: pytest, ruff.
- State: SQLite via the standard-library `sqlite3`. No ORM, no web server, no async framework.
- Parallel workers are subprocesses (`subprocess.Popen`); coordination goes through the queue.

```
uv sync                         # install
uv run pytest -q                # all tests (must never call real codex)
uv run ruff check . && uv run ruff format --check .
uv run pilot --help             # orchestrator CLI
```

## Code layout and ownership

| Path | Responsibility | Owner |
| --- | --- | --- |
| `pilot/config.py` | Paths and settings (state dir, worktree root, timeouts, tolerance) | Stephen |
| `pilot/goals.py` | Load and validate `goals.yaml` | Stephen |
| `pilot/admit.py` | Admission: authority, capacity, cost. Pure functions | Stephen |
| `pilot/queue.py` | SQLite queue: submit, admit, claim, complete, fail, interrupt | Stephen |
| `pilot/codex_client.py` | Builds and runs the `codex exec` command; the only module that touches Codex | Stephen |
| `pilot/runner.py` | Worktree, inputs, prompt, invoke Codex, collect outputs, write receipt | Stephen |
| `pilot/receipt.py` | Receipt model, hashing, schema validation | Stephen |
| `pilot/verify.py` | Independent verification → `verdict.json`. Never imports runner | Omarion |
| `pilot/cli.py` | `pilot submit / run / status / verify / report` | Stephen |
| `tasks/logistic_fit/` | Task template, data generator, checker, result schema | Omarion (check.py), Stephen (rest) |
| `schemas/` | JSON Schemas for receipt, verdict | Shared |
| `tests/` | pytest; `tests/fakes/fake_codex.py` is the fake worker | Shared |

`verify.py` must not import from `runner.py` or `codex_client.py`. Independence is the point.

Before the first live run, Omarion reviews `verify.py` and `check.py`; live runs wait for his sign-off.

## Conventions

Don't add defensive code for a failure that hasn't occurred and isn't in the spec's threat model. Propose it with the scenario instead.

- Cross-platform: Kenny's hosts may be Windows. Use `pathlib`, no shell-only scripts, no
  `shell=True`, pass argument lists to `subprocess`.
- Timestamps: UTC, ISO 8601 with `Z`.
- Every JSON file written by the orchestrator is validated against its schema before writing.
- Small pure functions where possible; side effects (git, subprocess, filesystem) at the edges.
- Type hints on public functions. No print-debugging left in commits.
- Errors carry a reason string that ends up in the queue row or the verdict. No silent `except`.

## Testing

- TDD (`test-driven-development`): write the failing test first for `admit`, `queue`, `receipt`,
  `verify`, and the event parser.
- The fake Codex is an executable Python script that mimics `codex exec --json`: it prints JSON
  Lines events, writes the `-o` file, and can be told (via env vars) to succeed, fail, hang,
  write outside its folder, or return a wrong answer. Integration tests drive the real runner
  against it.
- A test that needs real Codex is a bug.

## Skills to use

| When | Skill |
| --- | --- |
| Turning the spec into tasks | `writing-plans` |
| Isolating a build task | `using-git-worktrees` |
| Writing code | `test-driven-development` |
| Working through a plan | `subagent-driven-development` (or `executing-plans` if the user wants to watch) |
| Anything failing or flaky | `systematic-debugging` |
| Before merge | `requesting-code-review`; on feedback, `receiving-code-review` |
| Before saying "done"/"passed" | `verification-before-completion` |
| Closing a branch | `finishing-a-development-branch` |

Do not re-run `brainstorming`; the design is approved.

## Glossary

- **Goal:** a founder priority in `goals.yaml`. Only goals authorise work.
- **Admitted:** a task that passed all three admission checks.
- **Slot:** one concurrent worker. Global ceiling: 2.
- **Receipt:** `receipt.json`, the runner's factual record of a run.
- **Verdict:** `verdict.json`, the verifier's ACCEPTED/REJECTED decision with reasons.
  Only ACCEPTED runs count.

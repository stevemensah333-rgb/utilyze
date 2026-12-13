# Utilyze Pilot 0

A Python command-line orchestrator around the Codex CLI. It queues synthetic
logistic-fit tasks, runs up to two workers, recovers interrupted attempts, and
independently verifies their outputs. This pilot currently supports only the
`logistic_fit` task type; it is not a general-purpose task runner.

There is no web server. The dashboard is a self-contained, read-only HTML snapshot.

## Purpose and scope

Pilot 0 tests whether Codex can complete bounded work unattended and leave evidence
that an independent verifier can reproduce. It measures execution, correctness,
concurrency, crash recovery, duration, and token usage before attempting a larger
multi-machine system.

The qualification workload fits a noisy logistic growth curve, estimating `K`, `r`,
and `t0` with standard errors. The runner generates the input data; the true
parameters stay outside the worker checkout. Workers write a fitting script,
pytest tests, and a structured JSON result. The verifier compares the estimates to
the private truth using the configured tolerance (default 5%) and checks the
supporting evidence. See the [task prompt](tasks/logistic_fit/task.md) and
[checker](tasks/logistic_fit/check.py).

The implementation covers a single host with a global ceiling of two concurrent
workers. General task routing, arbitrary research tasks, multiple VMs, a Codex SDK
integration, and a web application are outside this pilot's scope.

The recorded qualifications are:

| Test | What it establishes | Evidence |
| --- | --- | --- |
| Q1 | One worker completes tasks unattended | [Q1 report](reports/q1.md) |
| Q2 | Two workers execute concurrently with separate resources | [Q2 report](reports/q2.md) |
| Q3 | A third task waits, and a killed worker recovers on a fresh attempt | [Q3 report](reports/q3.md) |
| Q4 | Fresh clones reproduce saved verdicts under the same verifier version | [Q4 report](reports/q4.md) |

All four have passing campaigns recorded as of 2026-12-13. Earlier failures and
diagnostic re-verifications remain in the reports. See the
[qualification report](reports/qualification.md) for per-test and per-run metrics.
These results describe the tested machine, CLI, model, and workload; they do not
establish qualification on other hosts or accounts.

## Architecture

```mermaid
flowchart TD
    Goals[goals.yaml] --> Admission[Admission: authority, capacity policy, zero incremental cost]
    Submit[pilot submit] --> Admission
    Admission --> Queue[(SQLite queue and attempt history)]
    Queue --> Workers[Worker manager: at most two slots]
    Workers --> Runner[Runner: Git worktree, input data, task prompt]
    Runner --> Codex[Supervised Codex CLI process]
    Codex --> Artifacts[Code, tests, JSON result, event log]
    Artifacts --> Receipt[Runner writes receipt and commits run branch]
    Receipt --> Verify[Independent verifier]
    Truth[Private truth outside worker checkout] --> Verify
    Verify --> Verdict[ACCEPTED or REJECTED verdict]
    Verdict --> Queue
    Queue --> Exports[Qualification report and offline dashboard]
    Receipt --> Exports
    Verdict --> Exports
```

1. **Admission:** an active goal must authorize the task type and have a valid
   concurrency policy; declared incremental cost must be zero. Actual capacity is
   checked atomically when claiming work, so tasks can wait in the queue.
2. **Execution:** the runner claims a slot, creates an isolated Git worktree and
   run branch, generates data, and invokes Codex from `runs/<task_id>/`. The worker
   uses the prepared Python environment and may write only inside that directory.
3. **Evidence:** the runner records the invocation, timings, token usage, changed
   files, and artifact hashes in a schema-validated receipt, then commits the run.
   Logs and outputs are retained for inspection.
4. **Verification:** a separate command validates the receipt, hashes, scope,
   result schema, numerical accuracy, and forbidden truth-access evidence. If
   these pass, it runs worker tests from a copied run directory using a command
   built by the verifier. Only this step can mark a task accepted.
5. **Recovery:** an authenticated supervisor owns each Codex process. After a
   worker dies, recovery confirms orphan cleanup before releasing capacity and
   starting an eligible retry. A fresh retry preserves earlier evidence in a
   separate `.a2` worktree/branch. Resume remains off for live use.
6. **Reproduction and reporting:** fresh-clone verification checks committed
   evidence using a trusted verifier snapshot. Reports combine private queue
   history, receipts, verdicts, and the manual qualification reports.

The runner does not judge correctness, and recovery cannot accept a task.
For the full contract, including process ownership and verifier isolation, read
the [design spec](docs/superpowers/specs/2026-12-12-pilot0-design.md).

## Setup

Requirements: Git, `uv`, and Python 3.12 (managed by `uv`). Real workers also require
the Codex CLI installed and signed in to the intended ChatGPT workspace. No API key
is required for the qualified workflow.

Fresh-clone verification currently requires **macOS with `sandbox-exec`**. Other
hosts fail closed for that command; Linux and Windows isolation are not qualified.
The recorded live runs used Codex CLI **0.146.1**. The pinned CLI interface is
documented in [Codex CLI facts](docs/reference/codex-help.txt); compatibility with
other CLI versions must be checked before live use.

Run these commands from the repository root:

```sh
uv sync
uv run pilot --help
```

Before running workers, prepare their separate Python environment:

```sh
uv run pilot setup-worker-env
```

This creates a separate Python 3.12 environment with numpy, scipy, and pytest.
Dependency installation happens during setup; workers do not install packages.
You can check the installed CLI and saved login without starting a worker:

```sh
codex --version
codex login status
```

The model defaults to `gpt-5.6-luna` with medium reasoning effort. That is the model
qualified on this machine; availability on another account is not guaranteed.

## View existing results

```sh
uv run pilot status
uv run pilot status --runs
```

Open `reports/dashboard.html` in your browser. On macOS:

```sh
open reports/dashboard.html
```

The committed dashboard and reports are snapshots from real qualification runs.
They can be viewed without Codex or the private queue database. To regenerate them
from this machine's saved state:

```sh
uv run pilot report
uv run pilot dashboard
```

These commands overwrite the report/dashboard snapshots. A new clone does not
include the private state, so regenerating there will not reproduce the committed
results. Qualification history is in `reports/q1.md` through `reports/q4.md`.
Exports read saved evidence without running worker code. Home paths and supported
representations of the local secret key are redacted. The dashboard shows task
counts, accepted rate, Q1–Q4 outcomes, attempt metrics, verdict reasons, receipt
fields, and changed files. Its accepted rate is accepted tasks divided by all
tasks, including failures and queued work.

Manual usage notes and intervention counts must be supplied again when regenerating
the qualification report; see the
[reporting reference](docs/reference/pilot-reporting.md). Receipt token counts
describe worker usage, while workspace allowance changes may also include operator
usage on the same login.

## Preview without starting Codex

```sh
uv run pilot dry-run --seed 132
```

This prints the planned invocation and starts no worker.

## Run a real task

Real runs consume the signed-in workspace's Codex usage. Operator agents must get
explicit live-run approval and stay within the approved budget. The commands below
are instructions, not authorization to start additional runs.

Start from a clean, committed checkout. Choose a seed that has never been submitted
in this queue; `132` is an example, not a permanently reserved seed.

```sh
export PILOT_RESUME_ENABLED=0
uv run pilot submit --goal G1 --type logistic_fit --seed 132
uv run pilot run --once
uv run pilot status
```

`run --once` processes the next admitted task, which may be an older queued task.
Use the task ID printed by `submit`/`status` for verification:

```sh
uv run pilot verify TASK_ID
uv run pilot verify TASK_ID --fresh-clone
```

Replace `TASK_ID` with the actual ID, for example `logistic_fit-0032`. A completed
worker run does not count as accepted until independent verification says
`ACCEPTED`. Fresh-clone verification compares against the saved original verdict;
after a verifier update, re-verify the original first. Verification starts no Codex
worker but does execute the task's code and tests.

Successful verification exits `0`; a rejected verdict exits `1`; usage/configuration
errors generally exit `2`. A fresh-clone `MATCH` for a rejected verdict still exits
`1`: the reproduction matched, but the task remains rejected. Full verdict equality
excludes only the verification timestamp and requires the same `verifier_version`.

For two parallel workers, submit tasks with distinct new seeds, then run:

```sh
uv run pilot run --workers 2
```

This drains admitted work, including older queued tasks and eligible retries; it
is not limited to two total invocations. The default maximum is two attempts per
task. Set `PILOT_MAX_ATTEMPTS=1` before running to disable retries.

### Command reference

Prefix each command below with `uv run pilot`. Use `--help` after a subcommand for
its complete argument list.

| Command | Purpose |
| --- | --- |
| `setup-worker-env` | Prepare the worker interpreter and dependencies |
| `submit --goal G1 --type logistic_fit --seed N` | Validate admission and enqueue a task; does not start Codex |
| `dry-run --seed N` | Print the planned invocation without creating a run |
| `run --once` | Process one admitted task, including startup recovery |
| `run --workers 2` | Process queued work with up to two workers |
| `status` | Show current task states and reasons |
| `status --runs` | Show attempt history, slots, PIDs, intervals, and outcomes |
| `status --runs --json` | Export attempt metadata as JSON, omitting control secrets |
| `verify TASK_ID` | Independently verify the original run and save its verdict |
| `verify TASK_ID --fresh-clone` | Reproduce the saved verdict from a new local clone |
| `report` | Write `reports/qualification.md` from saved evidence |
| `dashboard` | Write the offline `reports/dashboard.html` snapshot |

Task states distinguish execution from correctness: `admitted` means queued,
`running` means claimed, and `completed` means execution finished. Verification
then sets `accepted` or `verify_rejected`. Admission rejection (`rejected`),
execution failure (`failed`), and interruption (`interrupted`) retain reasons.
Prior attempt outcomes remain in history even if a later attempt succeeds.

## Local state

Defaults are outside the repository:

| Location | Contents |
| --- | --- |
| `~/.utilyze-pilot0/` | SQLite queue, private truth, secret key, verification evidence |
| `~/.utilyze-pilot0-worktrees/` | Per-attempt Git worktrees; worker cwd is `runs/<task_id>/` inside each |
| `~/.utilyze-pilot0-worker-venv/` | Worker Python environment |

Overrides: `PILOT_STATE_DIR`, `PILOT_WORKTREE_ROOT`, and `PILOT_WORKER_VENV`. Keep
these outside the repository and preserve the original state for verification.
Never commit the private state or `secret.key`. Worker artifacts are under
`runs/<task_id>/` in their worktrees, not necessarily in your main checkout.

## Configuration

Settings are read from environment variables; see
[pilot/config.py](pilot/config.py) for the full validation rules.

| Variable | Default | Meaning |
| --- | --- | --- |
| `PILOT_STATE_DIR` | `~/.utilyze-pilot0` | Private queue and verification state |
| `PILOT_WORKTREE_ROOT` | `~/.utilyze-pilot0-worktrees` | Per-attempt checkouts |
| `PILOT_WORKER_VENV` | `~/.utilyze-pilot0-worker-venv` | Prepared worker environment |
| `PILOT_MODEL` | `gpt-5.6-luna` | Explicit model passed to Codex |
| `PILOT_REASONING_EFFORT` | `medium` | Explicit reasoning effort |
| `PILOT_TIMEOUT_S` | `1200` | Worker execution timeout in seconds |
| `PILOT_VERIFY_TIMEOUT_S` | `300` | Worker-test timeout in seconds |
| `PILOT_MAX_ATTEMPTS` | `2` | Attempt ceiling; only `1` or `2` allowed |
| `PILOT_RESUME_ENABLED` | `0` | Resume switch; keep off for live use |

Changing a model or execution setting does not qualify that configuration. Do not
change tolerance or verifier rules to make a failed qualification pass.

## Repository layout

| Path | Responsibility |
| --- | --- |
| [goals.yaml](goals.yaml) | Active goals, authorized task types, concurrency policy |
| [pilot/cli.py](pilot/cli.py) | Command interface |
| [pilot/admit.py](pilot/admit.py), [pilot/queue.py](pilot/queue.py) | Admission, task state, atomic claims and attempt history |
| [pilot/runner.py](pilot/runner.py), [pilot/codex_client.py](pilot/codex_client.py) | Worktree setup, invocation, artifact collection and receipts |
| [pilot/workers.py](pilot/workers.py), [pilot/recovery.py](pilot/recovery.py), [pilot/supervision.py](pilot/supervision.py) | Parallel workers, owned-process cleanup and retries |
| [pilot/verify.py](pilot/verify.py), [pilot/fresh_verify.py](pilot/fresh_verify.py) | Independent verification and clone comparison |
| [pilot/reporting.py](pilot/reporting.py), [pilot/dashboard.py](pilot/dashboard.py) | Saved-evidence exports |
| [tasks/logistic_fit/](tasks/logistic_fit/) | Prompt, data generator, numerical checker and output schema |
| [schemas/](schemas/) | Receipt, verdict and process-proof schemas |
| [tests/](tests/) | Unit/integration tests and fake Codex |
| [reports/](reports/) | Committed real qualification evidence and dashboard |

## Development

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

Tests use fake Codex, not real workers. Changes to `pilot/verify.py` or
`tasks/logistic_fit/check.py` require Omarion's review before subsequent live runs.
Fake test results do not qualify live behavior. Only commit generated qualification
reports from real evidence; tests generate their own temporary exports.

## Common issues

- **Duplicate seed:** inspect `uv run pilot status --json`, then choose an unused
  seed. Seeds are unique per task type within a queue.
- **Missing worker interpreter or dependencies:** run
  `uv run pilot setup-worker-env` before starting workers.
- **Login/model error:** check `codex login status`, the intended workspace, and
  the pinned CLI/model configuration. A new checkout does not include your login.
- **Completed but not accepted:** run `verify TASK_ID` and inspect its reasons.
  The runner finishing is not a correctness decision.
- **Fresh verification reports an unsupported host:** native isolation is currently
  macOS-only; do not bypass it to claim Q4.
- **Fresh verification has no baseline or uses an older version:** run ordinary
  `verify TASK_ID` with the current verifier before the clone comparison. Previous
  verifier versions remain historical evidence.
- **A slot stays occupied after interruption:** inspect `status --runs` and the
  recovery error. Unknown process ownership retains capacity rather than risking
  killing an unrelated process. Do not manually clear the queue to conceal this.
- **Reports are empty on a new machine:** private queue, truth, receipts and run
  branches are not all supplied by a source clone. View the committed snapshots,
  or use the original machine's preserved state and worktrees.

## Further reading

- [Design spec](docs/superpowers/specs/2026-12-12-pilot0-design.md): architecture,
  admission rules, receipt/verdict contracts, and qualification criteria.
- [Verification and reporting reference](docs/reference/pilot-reporting.md):
  clone isolation, versioned baselines, metrics, privacy, and export behavior.
- [Operator instructions](CLAUDE.md) and [worker contract](AGENTS.md): separate
  responsibilities and live-run restrictions.
- [M2 readiness and sign-off](docs/superpowers/plans/2026-12-12-pilot0-m2-readiness.md):
  implementation and review evidence, including the approved verifier change.
- [Historical handoff](docs/HANDOFF.md): initial operator context. Its original
  milestone and usage status predates the latest qualification reports.

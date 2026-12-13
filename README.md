# Utilyze Pilot 0

**A command-line tool for running and independently checking Codex workers on one
machine.** It also produces a read-only HTML dashboard. There is no server or GUI
for submitting or controlling tasks.

Pilot 0 asks: can a worker finish a task unattended, can two workers run safely in
parallel, and can a crashed run recover without losing its evidence? Its current
workload is a synthetic logistic-curve fit, not arbitrary coding or research work.

- [Try it safely with fake Codex](#try-it-safely-with-fake-codex)
- [Run with your ChatGPT account](#run-with-your-chatgpt-account)
- [Inspect tasks and results](#inspect-tasks-and-results)
- [Architecture and files](#architecture-and-files)
- [Configuration and limits](#configuration-and-limits)
- [Development and further reading](#development-and-further-reading)

## Prerequisites

- **macOS or Linux**, with a terminal running Bash or Zsh. Windows is not a
  supported onboarding path. Only macOS has been live-qualified; see the verifier
  isolation limits below.
- **Git** and access to this private repository. If cloning says “Repository not
  found,” sign in to GitHub with an account granted access; ChatGPT sign-in is
  separate from GitHub access.
- **uv**, which manages the project's Python 3.12 environment and dependencies.
  Install it using the [official uv instructions](https://docs.astral.sh/uv/getting-started/installation/),
  reopen your terminal, and check `uv --version`. You do not need to activate a venv
  manually. Setup needs network access to download missing dependencies/Python.
- **For real workers only:** the Codex CLI and a ChatGPT account/workspace with
  Codex access and available allowance. The fake walkthrough needs neither Codex
  installed nor a ChatGPT login.

Check the basic tools:

```sh
git --version
uv --version
uv python install 3.12
```

The commands in this README are run by you in a terminal. They do not authorize an
operator agent to start real runs beyond an explicitly approved live-run budget.

## Try it safely with fake Codex

This is the recommended first run. Copy the **entire block** into Bash or Zsh. It
clones into a new temporary directory, uses temporary queue/truth/worktree/worker
venv locations, and explicitly replaces Codex with the shipped fake Python script.
It makes **zero real Codex calls** and consumes no worker ChatGPT allowance. It
uses local CPU/disk and may download Python dependencies. The subshell restores
any environment settings you had when it finishes.

```sh
(
  set -eu

  # Ignore inherited Pilot/fake settings so this demo is self-contained.
  for name in $(env | sed -n 's/^\(PILOT_[A-Za-z0-9_]*\|FAKE_CODEX_[A-Za-z0-9_]*\)=.*/\1/p'); do
    unset "$name"
  done

  export PILOT_DEMO_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/utilyze-demo.XXXXXX")"
  git clone https://github.com/stevemensah333-rgb/utilyze.git "$PILOT_DEMO_ROOT/repo"
  cd "$PILOT_DEMO_ROOT/repo"

  export PILOT_STATE_DIR="$PILOT_DEMO_ROOT/state"
  export PILOT_WORKTREE_ROOT="$PILOT_DEMO_ROOT/worktrees"
  export PILOT_WORKER_VENV="$PILOT_DEMO_ROOT/worker-venv"
  export PILOT_RESUME_ENABLED=0
  export PILOT_MAX_ATTEMPTS=1

  uv sync
  uv run pilot setup-worker-env

  # PILOT_CODEX_CMD must be a JSON array of arguments, not a shell command string.
  export PILOT_CODEX_CMD="$(uv run python - <<'PY'
import json
import sys
from pathlib import Path
print(json.dumps([sys.executable, str(Path("tests/fakes/fake_codex.py").resolve())]))
PY
)"
  export FAKE_CODEX_MODE=success

  uv run pilot submit --goal G1 --type logistic_fit --seed 1
  uv run pilot run --once
  uv run pilot verify logistic_fit-0001
  uv run pilot status
  uv run pilot status --runs
  uv run pilot report
  uv run pilot dashboard

  printf '\nDemo files are at: %s\nDashboard: %s/repo/reports/dashboard.html\n' \
    "$PILOT_DEMO_ROOT" "$PILOT_DEMO_ROOT"
)
```

On an empty demo queue, the important output is:

```text
logistic_fit-0001 admitted
logistic_fit-0001 completed
logistic_fit-0001 ACCEPTED
task_id  status  attempts  slot  reason
logistic_fit-0001  accepted  1  -
```

Setup also prints package installation messages and `worker env ready: ...`.
`status --runs` prints an attempt row with slot, worker/Codex-process PIDs, claim
and finish timestamps, and execution outcome. `report` and `dashboard` print their
absolute output paths. PIDs and durations vary; the process labelled `codex_pid`
is the fake Python process in this walkthrough.

Open the printed `dashboard.html` path in your browser (File → Open). On macOS,
`open /the/printed/path/dashboard.html` works; on a desktop Linux machine use
`xdg-open /the/printed/path/dashboard.html`. Replace that path with the actual
printed one. There is nothing to serve and no port to visit.

**This demo proves plumbing, not live qualification.** Q1–Q4 indicators remain
`NOT RUN` until qualification campaigns have been recorded for the current state.
The earlier campaign records were removed from the active queue and report files
at the user's request; the historical links below refer to Git history. The
generated dashboard is a snapshot, not a live monitor. Do not commit the
demo-generated report/dashboard as real evidence.
The directory is left in place so you can inspect it; delete only the printed demo
directory when finished. Its run branches/worktrees belong to that temporary clone.

## Run with your ChatGPT account

### 1. Install Codex and sign in

Follow [OpenAI's Codex CLI installation instructions](https://developers.openai.com/codex/cli).
The recorded live qualifications used **codex-cli 0.146.1**. The CLI flags this
repository expects are recorded in [the CLI reference](docs/reference/codex-help.txt);
a newer CLI is not automatically qualified. If you already use npm, the tested
version can be installed with `npm install -g @openai/codex@0.146.1`.

Use ChatGPT subscription login, **not API keys**:

```sh
codex --version
codex login
codex login status
```

Complete the browser's **Sign in with ChatGPT** flow using the intended account
and workspace. Status should indicate `Logged in using ChatGPT`. Do not use
`--with-api-key` or set `OPENAI_API_KEY`/`CODEX_API_KEY` for this workflow. If status
reports API-key authentication, switch to ChatGPT login before running workers.
See [OpenAI's authentication guide](https://developers.openai.com/codex/auth).

### 2. Clone and prepare both Python environments

These commands use the persistent default state locations, unlike the fake demo.
Use a fresh terminal so you have not retained temporary or fake overrides:

```sh
git clone https://github.com/stevemensah333-rgb/utilyze.git utilyze
cd utilyze
uv sync
uv run pilot setup-worker-env
uv run pilot --help
```

`uv sync` prepares the orchestrator's `.venv`. `setup-worker-env` prepares a
**separate** Python 3.12 interpreter with numpy, scipy, and pytest, prints its path,
and is safe to run again if already ready. Workers use that interpreter and do not
install packages themselves. The runner supplies its own Git commit identity;
you need not configure one just to execute tasks.

Keep the checkout committed and clean before a real campaign. Use `git status
--short` to check. Run all `uv run pilot ...` commands from the repo root.

### 3. Choose an available model

The default is `gpt-5.6-luna`, with `medium` reasoning. If your account does not
have that model, open `codex`, use its `/model` picker to see models available to
that account, note the exact model ID, then exit without submitting a task. Set
`PILOT_MODEL` to that ID in the terminal where you will run Pilot:

```sh
export PILOT_MODEL="the-exact-model-id-from-your-picker"
export PILOT_REASONING_EFFORT=medium
```

The value above is a placeholder: replace it with an actual available ID. Use an
effort supported by that model. Pilot passes the model explicitly and ignores
Codex user configuration, so changing the CLI's own default alone is insufficient.
A different model is a new configuration: the published qualification does not
transfer to it, and successful execution is not guaranteed. A model-access error
is a failed run, not a reason to disable verification.

### 4. Submit, run, and verify

The following is a concrete example for a **new, empty queue**. It submits seed 1
and gets task ID `logistic_fit-0001`. If this machine already has tasks, inspect
`uv run pilot status --json`, choose an unused seed, and use the actual ID printed
by submit. Seeds cannot be reused for the same task type in one queue.

```sh
export PILOT_RESUME_ENABLED=0
export PILOT_MAX_ATTEMPTS=1
uv run pilot submit --goal G1 --type logistic_fit --seed 1
# logistic_fit-0001 admitted

uv run pilot dry-run --seed 1
# Prints the planned argv/cwd without starting a worker or changing the queue.

uv run pilot run --once
# logistic_fit-0001 completed

uv run pilot verify logistic_fit-0001
# logistic_fit-0001 ACCEPTED  (only if every independent check passes)
```

`run --once` starts real Codex and spends allowance. It takes the **oldest admitted
task**, which might be an older queued task. `completed` is an execution outcome,
not acceptance. Only `verify` sets `accepted` or `verify_rejected`; failures print
reasons. These are expected successful output examples, not a promise every real
worker will pass. Verification runs saved worker code/tests, but starts no Codex.

For two parallel workers, submit two different unused seeds, then run
`uv run pilot run --workers 2`. This drains the queue; it is **not a two-run budget
limit**. It can process older queued tasks too. `PILOT_MAX_ATTEMPTS=1` above disables
retries. The default is two attempts; crash recovery may consume another real
invocation. Keep `PILOT_RESUME_ENABLED=0`; live resume remains unqualified.

### Time and allowance

Plan roughly **90 seconds and about 1.5 percentage points of weekly allowance per
real invocation** as a rough budgeting estimate, not a fixed price or measured
per-run tariff. With ChatGPT login there is no separate API charge in this
workflow, but runs consume the workspace's included Codex allowance; this does
not make the subscription itself free.

The [Q1 timing tables](https://github.com/stevemensah333-rgb/utilyze/blob/c30117d/reports/q1.md) include an 85.3-second probe, several
52–88-second runs, and a much slower sleep-affected run. Later
[Q2 timings](https://github.com/stevemensah333-rgb/utilyze/blob/c30117d/reports/q2.md) include roughly 41–91 seconds. The reports' allowance
readings are coarse, incomplete, and mixed with operator usage: **they do not
establish a reliable 1.5%-per-run measurement**. Model, plan, task, retries, and
limits can change consumption. Record your own before/after usage and leave
headroom for recovery. Fake runs consume zero worker model allowance; operator
activity on the same login can still consume allowance separately.

## Inspect tasks and results

```sh
uv run pilot status
uv run pilot status --runs
uv run pilot status --runs --json
uv run pilot report
uv run pilot dashboard
```

- `status`: current task state, attempt count, current slot, and last reason.
- `status --runs`: historical attempts, slots, PIDs, timestamps, and outcomes.
- `report`: overwrites `reports/qualification.md` with per-test/per-run evidence,
  durations, tokens, model, and verdicts. Missing usage is unknown, not zero.
- `dashboard`: overwrites `reports/dashboard.html`. Open it directly in a browser.
  It shows counts, accepted/all-tasks rate, Q1–Q4 results, attempt metrics, verdict
  reasons, receipt fields, and changed files. No server, scripts, buttons, or CDN.

Exports read saved evidence without executing worker code. They redact home paths
and supported representations of the local secret key. Generated files are not
live views; run the commands again after verification to update them. Manual usage
notes and intervention counts must be supplied again to `report` when needed;
see the [reporting reference](docs/reference/pilot-reporting.md).

### Reproduce a verdict from a fresh clone

On the qualified macOS host, after ordinary verification:

```sh
uv run pilot verify logistic_fit-0001 --fresh-clone
# logistic_fit-0001 fresh-clone MATCH
# ...prepared verifier version and snapshot notice...
# logistic_fit-0001 ACCEPTED
```

This clones locally to a new temporary directory and pins the run commit. It uses
a trusted verifier snapshot with state-supplied truth, denying access to the
original checkout/run/state during execution. It compares every verdict field
except the timestamp, using the same verifier version. It does not change the
original verdict or start Codex. After verifier/checker source changes, re-verify
the originals before clone comparisons. Full Q4 needs three complete rounds over
all current completed verdicts; one `MATCH` is only one check.

Verification exits `0` for ACCEPTED, `1` for REJECTED, and generally `2` for
configuration/evidence errors. A fresh-clone `MATCH` of a rejected verdict still
exits `1`: reproduction matched, but the task remains rejected.

## Architecture and files

```mermaid
flowchart LR
    Goals[goals.yaml] --> Admit[Admission]
    Submit[pilot submit] --> Admit
    Admit --> Queue[(SQLite queue)]
    Queue --> Run[Runner and owned process supervisor]
    Run --> Codex[Codex CLI or fake]
    Codex --> Evidence[Code, tests, result, events]
    Evidence --> Receipt[Receipt and run-branch commit]
    Receipt --> Verify[Independent verifier]
    Truth[Private truth] --> Verify
    Verify --> Verdict[ACCEPTED or REJECTED]
    Verdict --> Queue
    Queue --> Export[Report and offline dashboard]
    Receipt --> Export
    Verdict --> Export
```

Admission requires an active goal authorizing the task type, a valid concurrency
policy, and zero declared incremental cost. Atomic slot claims enforce the global
ceiling of two. The runner creates inputs and a Git worktree, then launches Codex
from `runs/<task_id>/`. The worker writes code in `work/` and tests in `tests/`.
Private true parameters stay outside the worker checkout.

The receipt records invocation, model, timing, token usage, file hashes, and
changed files. The independent verifier checks schema, hashes, write scope,
numerical accuracy, and truth-access evidence before running worker tests in a
copied run directory. Its test command is constructed by the verifier:
`python -m pytest tests -q -p no:cacheprovider`. Worker output never supplies that
command. The runner and recovery cannot mark a task accepted.

Recovery authenticates the invocation's supervisor rather than killing whatever
happens to have a recorded PID. It confirms owned-process cleanup before slot
reuse. A fresh second attempt preserves history on a separate `.a2` branch/worktree.

| Path | Purpose |
| --- | --- |
| [goals.yaml](goals.yaml) | Active goals and allowed task types |
| [pilot/](pilot/) | CLI, queue, runner, supervision, verifier, and exports |
| [tasks/logistic_fit/](tasks/logistic_fit/) | Prompt, data generator, checker, result schema |
| [schemas/](schemas/) | Receipt, verdict, and process-proof contracts |
| [tests/fakes/fake_codex.py](tests/fakes/fake_codex.py) | Local Codex substitute used above and in tests |
| [reports/](reports/) | Current saved-state report and dashboard snapshot |

Default runtime locations are outside the source repository:

| Location | Contents |
| --- | --- |
| `<home>/.utilyze-pilot0/` | SQLite queue, private truth, secret key, verification evidence |
| `~/.utilyze-pilot0-worktrees/` | Run branches' worktrees and their `runs/<task_id>/` artifacts |
| `~/.utilyze-pilot0-worker-venv/` | Worker Python and installed dependencies |

Worktrees hold `input/`, `work/`, `tests/`, `result.json`, `events.jsonl`,
`stderr.log`, `receipt.json`, and the original `verdict.json` under the run directory.
An accepted task remains on its run branch; it is not automatically merged into
main. Preserve state and worktrees for later verification; never commit private
state or `secret.key`. A source clone alone does not reproduce another machine's
queue, truth, or worktrees. Its committed HTML/Markdown can still be viewed offline.

## Configuration and limits

Set environment variables in the terminal that runs Pilot:

| Variable | Default | Purpose |
| --- | --- | --- |
| `PILOT_STATE_DIR` | `<home>/.utilyze-pilot0` | Private state; must be outside repo |
| `PILOT_WORKTREE_ROOT` | `~/.utilyze-pilot0-worktrees` | Attempt worktrees; outside repo |
| `PILOT_WORKER_VENV` | `~/.utilyze-pilot0-worker-venv` | Worker environment; outside repo and state |
| `PILOT_CODEX_CMD` | `["codex"]` | JSON argument array; fake walkthrough replaces it |
| `PILOT_MODEL` | `gpt-5.6-luna` | Explicit worker model |
| `PILOT_REASONING_EFFORT` | `medium` | Explicit reasoning effort |
| `PILOT_MAX_ATTEMPTS` | `2` | Only `1` or `2` allowed |
| `PILOT_RESUME_ENABLED` | `0` | Keep off for live runs |
| `PILOT_TIMEOUT_S` | `1200` | Worker timeout in seconds |
| `PILOT_VERIFY_TIMEOUT_S` | `300` | Worker-test timeout in seconds |

Current limits:

- One task type: `logistic_fit`, estimating `K`, `r`, `t0` and standard errors from
  generated noisy data. No arbitrary user task interface.
- One host, at most two workers. Process supervision supports macOS/Linux; Windows
  raises an "unsupported platform" error. Only the macOS laptop configuration has
  live qualification evidence.
- **Fresh-clone verifier isolation is laptop-local and currently macOS-only**
  (`sandbox-exec` required). Linux fresh-clone verification fails closed. This is
  not VM/container isolation or a remote verification service; regular verification
  executes worker tests locally.
- No interactive GUI, server, multi-VM scheduler, Codex SDK integration, or qualified
  live resume.
- Do not loosen tolerance or scope checks to make a failed run pass.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `uv` or `git` not found | Install the missing prerequisite, reopen terminal, check its version |
| Clone says repository not found | Confirm GitHub access to this private repo |
| Missing worker Python/packages | Run `uv run pilot setup-worker-env` before `run` |
| Invalid `PILOT_CODEX_CMD` | Use a JSON array; copy the fake walkthrough's generator |
| Model not supported for this account | Use `/model` to find an available ID and set `PILOT_MODEL` explicitly |
| Seed already used | Inspect `status --json`, use a new seed and the printed task ID |
| `no admitted tasks` | Submit an authorized task; inspect `status` for admission reasons |
| `completed` but not accepted | Run `verify` and inspect the check reasons |
| Fresh verification unsupported/no baseline | Use macOS native isolation; run ordinary verification first |
| Slot retained after interruption | Inspect `status --runs` and recovery error; do not clear unknown ownership manually |
| Report empty on a new machine | View the committed snapshot or use the original preserved private state |

## Development and further reading

```sh
uv sync
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

Tests use fake Codex, never paid model calls. A fake ACCEPTED result is not live
qualification. Changes to the verifier/checker require review before another live
campaign. Commit generated qualification reports only from real runs.

- [Design spec](docs/superpowers/specs/2026-12-12-pilot0-design.md): full architecture
  and acceptance contracts.
- [Reporting and fresh-verification reference](docs/reference/pilot-reporting.md):
  versioned baselines, audit coverage, privacy, and export semantics.
- [Q1](https://github.com/stevemensah333-rgb/utilyze/blob/c30117d/reports/q1.md), [Q2](https://github.com/stevemensah333-rgb/utilyze/blob/c30117d/reports/q2.md), [Q3](https://github.com/stevemensah333-rgb/utilyze/blob/c30117d/reports/q3.md), [Q4](https://github.com/stevemensah333-rgb/utilyze/blob/c30117d/reports/q4.md):
  historical campaigns in Git, including earlier failures. All four had passing
  campaigns before the user cleared the older records on 2026-12-13. This does not
  qualify the current reduced queue or another model/host/account.
- [Qualification summary](reports/qualification.md) and
  [dashboard HTML](reports/dashboard.html): committed real-state snapshots.
- [First-time-user walkthrough](docs/reference/onboarding-walkthrough.md): gaps
  found in the original README and evidence for the safe walkthrough above.


## Development checks

Use `uv run pytest -m "not slow"` for the fast loop. The `slow` marker covers
end-to-end and fresh-clone tests. `uv run pytest -q` still runs the full suite,
including slow tests. Check style with `uv run ruff check .` and
`uv run ruff format --check .`.

Reproduce the fake-worker evidence baseline with
`uv run python scripts/golden.py /tmp/golden.json`, then compare it with
`diff -u tests/golden/baseline.json /tmp/golden.json`.

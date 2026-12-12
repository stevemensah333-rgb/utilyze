# Pilot 0 design: one unattended Codex worker, then two

Status: approved for planning, 2026-12-12. Authors: Stephen Mensah, Omarion (Utilyze interns).
Human-readable proposal: "Codex Worker Pilot 0: project proposal" (Claude Doc).

## 1. Intent

Utilyze's target is a swarm of 5 VMs x 8 Codex workers. None of it has executed productive work:
the architecture document lists 161 specifications as NOT_RUN and a current ceiling of 2 workers,
and the hourly ChatGPT automations end every run in HOLD without doing any work.

Pilot 0 produces the first real evidence: a measured, independently verified run of one Codex
worker, then two in parallel with a queue and recovery. It implements Kenny's "weekend
architecture": manually updated goals -> existing task admission -> native Codex queue on one
host -> independent receipt acceptance.

## 2. Goals, non-goals, anti-goals

Goals
- G-a. A task submitted by a human runs to completion with no further human input (Q1).
- G-b. Two workers run concurrently without interfering (Q2).
- G-c. A third task waits for a free slot; a killed run is detected and recovered (Q3).
- G-d. A separate verifier, run from a clean checkout, reproduces every verdict (Q4).
- G-e. A report with measured time and usage per accepted task.

Non-goals (later pilots): router, prompt writer, Synchronicity, knowledge graph, VM adapter,
multiple hosts, Codex SDK / app-server / Codex Cloud, the five scientist roles, Ethos integration,
real research tasks.

Anti-goals (failure even if the code "works")
- The orchestrator produces status reports instead of runs (the HOLD loop).
- A run counts as passed on the worker's own say-so.
- Unit tests or CI spend real Codex usage.
- A failed qualification test is retried quietly until it passes, without being reported.

## 3. Constraints

- $0 incremental: existing ChatGPT seats only; no API keys unless Kenny says so.
- Global concurrency ceiling: 2 workers.
- Host: a laptop first (macOS, Linux or Windows), Kenny's first VM later. Code must be cross-platform.
- The worker sandbox may have no network. Anything the worker needs must already be installed.
- Codex account for live runs: not yet confirmed (open question to Kenny). Live runs wait for it.

## 4. Approaches considered

| Approach | Trade-off | Decision |
| --- | --- | --- |
| Python orchestrator around `codex exec` (CLI, headless) | Simple, scriptable, documented JSON events and output schema; we own queue and verification | **Chosen** |
| Codex SDK / app-server integration | Richer control, but more surface, and needs a configured application | Later pilot |
| More ChatGPT scheduled tasks | Already tried; current runs produce no executed work and no checkable artifacts | Rejected |

## 5. Architecture

Locations (defaults in `config.py`, overridable by env vars `PILOT_STATE_DIR`, `PILOT_WORKTREE_ROOT`,
`PILOT_WORKER_VENV`):
- `state_dir` = `<home>/.utilyze-pilot0/` — SQLite database, `truth/`, `secret.key` (see 6). Never inside the repo.
- `worktree_root` = `~/.utilyze-pilot0-worktrees/` — one worktree per task.
- `worker_venv` = `~/.utilyze-pilot0-worker-venv/` — the worker's Python (5.6). It is deliberately not
  under `state_dir`: its path is in the prompt and so appears in the events, and the verifier rejects
  any run whose events mention the state directory (5.8 step 6). The scan matches the state directory
  as a whole path, so the sibling directories `~/.utilyze-pilot0-worktrees/` and
  `~/.utilyze-pilot0-worker-venv/` do not match it.
Tests always point both at temporary directories.

Codex settings (also in `config.py`):
- `model` = `gpt-5.6-luna` — passed with `-m` on every `exec` and `resume`; live runs ignore the user
  config (see 5.4). gpt-6.1-sol is not in this ChatGPT account's Codex catalog (probe 1,
  model_not_found); gpt-5.6-luna is the only visible model (pinned 2026-12-12).
- `reasoning_effort` = `medium` — passed as `-c model_reasoning_effort="medium"` on every `exec` and
  `resume`. Default `medium`, supported by gpt-5.6-luna.

```
goals.yaml --> admit.py --(admitted)--> queue.py (SQLite, ceiling 2) --> runner.py
     ^             |                                                     |  per task:
     |       (rejected, reason)                                          |  git worktree
     +-------------+                                                     |  inputs + prompt
                                                                         |  codex exec (subprocess)
                                                                         v
                                        verify.py (separate process) <-- receipt.json + outputs
                                                 |
                                                 v
                                           verdict.json (ACCEPTED / REJECTED)
```

### 5.1 goals.yaml

```yaml
goals:
  - id: G1
    title: Qualify one unattended Codex worker
    status: active            # active | paused | closed
    allowed_task_types: [logistic_fit]
    max_concurrent: 2         # cannot exceed the global ceiling
```

### 5.2 Admission (`admit.py`, pure functions)

A task is admitted only if all three checks pass; otherwise it is stored as `rejected` with a reason.
- Authority: its `goal_id` exists, the goal is `active`, and its `task_type` is in `allowed_task_types`.
- Capacity: checked again at claim time (see queue); admission checks only that `max_concurrent` <= 2.
- Cost: the task's declared `incremental_cost_usd` equals 0.

There are no other gates. Admission must never wait on anything outside this repo.

### 5.3 Queue (`queue.py`, SQLite)

Table `tasks`:

| column | type | notes |
| --- | --- | --- |
| task_id | TEXT PK | e.g. `logistic_fit-0001` |
| goal_id | TEXT | |
| task_type | TEXT | |
| params_json | TEXT | task parameters, e.g. seed |
| status | TEXT | `rejected`, `admitted`, `running`, `completed`, `failed`, `interrupted`, `accepted`, `verify_rejected` |
| reason | TEXT | last rejection/failure reason |
| attempts | INTEGER | starts 0 |
| slot | INTEGER | 1 or 2 while running |
| pid | INTEGER | runner subprocess pid while running |
| session_id | TEXT | Codex session id, if known |
| created_at, claimed_at, finished_at | TEXT | UTC ISO 8601 |

- Claiming is atomic: `BEGIN IMMEDIATE`; count `running`; if < ceiling, move the oldest `admitted`
  task to `running` with a free slot; commit.
- On startup the runner marks `running` rows whose pid no longer exists as `interrupted` (M2).
- Recovery policy (M2): an interrupted task gets one retry. Prefer `codex exec resume <SESSION_ID>`
  when a session id was recorded, run with the task directory inside its worktree as cwd and the id passed explicitly;
  never `--last`, because with two workers "most recent" is ambiguous. Because `exec resume` accepts
  no `--sandbox` flag, resume is used only after a live run confirms that a resumed session keeps
  `workspace-write`; until then the retry starts fresh. Max 2 attempts, then `failed`. `PILOT_MAX_ATTEMPTS=1` may lower the ceiling for a bounded
  qualification; it cannot raise the ceiling above 2.

### 5.4 Runner (`runner.py` + `codex_client.py`)

Per claimed task:
1. Create a worktree: `git worktree add <worktree_root>/<task_id> -b run/<task_id>` from the current
   commit. `worktree_root` is outside the repo directory. A fresh retry (attempt n >= 2, M2) uses its
   own branch and worktree, `run/<task_id>.a<n>` and `<worktree_root>/<task_id>.a<n>`, so earlier
   attempts' evidence is kept; a resumed attempt reuses the previous attempt's branch and worktree.
   The dot is reserved for attempt names: task ids contain only letters, digits, underscores and
   hyphens, enforced both at CLI parsing and queue submission. This prevents a custom id ending
   in `-a2` from aliasing another task's retry (approved review fixes, 2026-12-12).
2. Materialise inputs: run the task's `data_gen.py` with the task's seed. Write the data to
   `runs/<task_id>/input/` inside the worktree. Write the true parameters to
   `<state_dir>/truth/<task_id>.json`, outside the repo and outside the worktree.
3. Render the prompt from `tasks/<type>/task.md`, filling `{task_id}`, `{python}` (absolute path of
   the pre-built interpreter, see 5.6) and the input path.
4. Invoke Codex with `runs/<task_id>/` inside the worktree as working directory (Q2 attempt-1 scope fix):
   `codex exec --json --ignore-user-config -m <model> --sandbox workspace-write --output-schema <schema path> -o <absolute run directory>/result.json "<prompt>"`
   stdout goes to `runs/<task_id>/events.jsonl`, stderr to `runs/<task_id>/stderr.log`.
   stdin is `subprocess.DEVNULL`; the cwd is the task directory. The absolute run directory
   appears once in the prompt. Task instruction paths (`work/`,
   `tests/`, `input/data.csv`, `result.json`) are relative to cwd. Schema/output arguments are
   absolute; receipt/result metadata paths remain relative to the repository root.
   Relative `work/` and `tests/` writes therefore land inside the permitted task directory, and
   the default workspace-write sandbox root is narrowed to that directory. The verifier still
   rejects every changed path outside `runs/<task_id>/`; no files are silently removed or moved.
   Fakes cover cwd-relative writes and 0009's literal absolute root targets; the latter remain
   rejected without native sandbox enforcement. Fake tests do not prove that enforcement.
   Live runs (and resumes) pass `--ignore-user-config` but not `--ignore-rules`. Any setting a run
   needs is passed explicitly with a flag or `-c`; the full argument list is recorded in the
   receipt's `codex_command`.
   A wall-clock timeout (config, default 20 min) kills the process and marks the task `interrupted`.
   Every task that uses --output-schema must include an `in_progress` status, because Codex applies the schema to every assistant message, including progress commentary (finding from Q1 attempt 1).
5. Collect: exit code, session id and token usage from the events (parse defensively; see 5.7),
   the list of changed files from `git status --porcelain`, SHA-256 of every file under
   `runs/<task_id>/`.
6. Write `runs/<task_id>/receipt.json` (schema below), commit everything on `run/<task_id>`,
   set the queue row to `completed` or `failed`.

The runner never decides whether a result is correct.

### 5.4.1 Process ownership (review fixes, 2026-12-12)

A trusted supervisor is launched in an isolated Python process by absolute source path. It binds
an authenticated localhost control endpoint but does not launch Codex until the runner commits
that invocation's control port, random secret, completion-proof path and supervisor pid to the
attempt row and activates it. Runner death before activation cannot launch Codex. Runner death
after activation leaves a lifetime owner that recovery can ask to stop; recording Codex's pid is
not required for safe cleanup. Codex itself still gets DEVNULL stdin, the original argument list,
task-directory cwd, and the sanitized worker environment. Previously recorded sessions may
retain broader permissions; resumed sandbox behavior remains unqualified and resume stays off live.

Recovery never sends signals to persisted numeric PIDs. It authenticates an invocation-specific
endpoint or validates its schema-checked, HMAC-bound completion proof. POSIX supervisors retain
their own child unreaped until the original process group is stopped and no live members remain;
macOS kqueue and Linux waitid with WNOWAIT observe exit without allowing PID reuse. Windows uses
an owned Job Object and process/thread handles, assigning the suspended child before resuming it.
Permission errors are not cleanup success without independent confirmation that no live group
members remain. Unknown ownership or cleanup retains `running`, pid and slot with a reason and
nonzero CLI exit. Ambiguous legacy running attempts also retain capacity. Recovery still never
accepts a task; only verification can do that.

Queue schema version 3 stores supervision metadata and an explicit capture dirname per attempt.
Migration preserves old branches, worktrees and capture locations. Control secrets are omitted
from CLI JSON status and never passed to the worker. The signed completion proof is private to
the orchestrator and validated against `schemas/process.schema.json` before writing and reading.
This supersedes earlier PID-only orphan cleanup and the unrecorded-PID crash limitation.

### 5.5 Receipt (`schemas/receipt.schema.json`)

Required fields: `task_id`, `goal_id`, `task_type`, `attempt`, `host`, `codex_version`
(output of `codex --version`), `model` (the value passed with `-m`; nullable only while no model is pinned),
`reasoning_effort` (the value passed with `-c model_reasoning_effort=...`; nullable),
`codex_command` (argument list, prompt replaced by its SHA-256), `session_id` (nullable),
`started_at`, `finished_at`, `duration_s`, `exit_code`, `exit_status` (`completed | failed | interrupted`),
`usage` (object, fields nullable: `input_tokens`, `output_tokens`, `raw`), `changed_files`
(list of paths), `artifacts` (list of `{path, sha256}`), `result_path`, `base_commit`, `run_branch`.

### 5.6 The worker's Python

The sandbox may block network, so the worker cannot install packages. Before any run, a shared
virtualenv with numpy, scipy and pytest is created outside the repo and outside `state_dir`
(`<worker_venv>`, default `~/.utilyze-pilot0-worker-venv/`; see 5) by `pilot setup-worker-env`.
Its interpreter path is passed in the prompt as `{python}`. Whether the sandbox allows executing an
interpreter outside the worktree must be confirmed in the first live run.

### 5.7 Codex CLI facts (verified against OpenAI docs, 2026-12-11, and `codex … --help` for codex-cli 0.146.1, 2026-12-12; see `docs/reference/codex-help.txt`)

- `codex exec "<prompt>"` runs headless.
- `--sandbox workspace-write` allows edits in the workspace. `--full-auto` is no longer supported.
- `--json` prints JSON Lines; event types include `thread.started`, `turn.started`,
  `turn.completed`, `turn.failed`, `item.*`, `error`.
- `-o <path>` / `--output-last-message <path>` writes the final message to a file.
- `--output-schema <file>` makes the final response conform to a JSON Schema.
- `codex exec resume --last` or `codex exec resume <SESSION_ID>` continues a session.
- Must run inside a Git repository unless `--skip-git-repo-check` (we always run in a worktree).
- `--ephemeral` disables persisted session rollout files (do NOT use it: it would break resume).
- Auth: reuses saved CLI login by default; `CODEX_API_KEY` is the API-key alternative (not used).
- `codex --version` prints `codex-cli <semver>` (e.g. `codex-cli 0.146.1`).
- `-C/--cd <DIR>` exists for `exec` but not for `exec resume`. The runner sets the subprocess cwd to
  the task directory for both and does not pass `-C`.
- `codex exec resume` accepts `--json`, `--output-schema`, `-o`, `-m`, `-c`, `--skip-git-repo-check`
  and `--ephemeral`, but not `-s/--sandbox`, `-C/--cd` or `--add-dir`. Without `--all` it only sees
  sessions recorded for the current directory.
- If no prompt argument is given (or `-` is used), `exec` reads the prompt from stdin. If stdin is
  piped and a prompt argument is also given, stdin is appended as a `<stdin>` block. The runner
  always passes `stdin=subprocess.DEVNULL`.
- `codex login status` is the read-only auth check (prints e.g. `Logged in using ChatGPT`). The help
  does not mention `CODEX_API_KEY`; its login help names `OPENAI_API_KEY` (`--with-api-key`) and
  `CODEX_ACCESS_TOKEN`. Neither is used.

Not yet verified, must be confirmed from a real run before relying on them: the exact field holding
the session id in `thread.started`; whether and where `turn.completed` reports token usage; the full
set of event types (the help says only "Print events to stdout as JSONL"); that the default sandbox
is read-only (the help lists the modes but not the default); which sandbox a resumed session runs
under, since `exec resume` takes no `--sandbox`; whether `codex exec resume -c sandbox_mode=...` (or
another `-c` key) sets the sandbox for a resumed session (test in a live run before relying on it);
whether a sandboxed worker can execute an interpreter outside the worktree (5.6); and that
`-c model_reasoning_effort=...` takes effect under `--ignore-user-config` (the probe run must confirm
from events or output). The parser
stores the raw events and treats these fields as optional.

### 5.8 Verifier (`verify.py`, separate process)

Input: a task id and a checkout of `run/<task_id>` (M3: a fresh clone). The checkout is untrusted.
The verifier first reads the truth file into memory, then runs the evidence checks, then the
worker's tests last. Steps, in execution order:
1. Validate `receipt.json` against its schema. The receipt must name this task, task type and
   `run/<task_id>`, and record `exit_status: completed` with `exit_code: 0`.
2. Recompute SHA-256 of every listed artifact; all must match. In addition: `result.json` and
   `events.jsonl` must be listed; every path in `changed_files` under `runs/<task_id>/` (except
   `receipt.json`) must be listed; and every file on disk under `runs/<task_id>/` must be listed,
   except `receipt.json`, `verdict.json`, interpreter/pytest cache directories and OS junk files
   (`.DS_Store`, `Thumbs.db`, `desktop.ini`). Symlinks are never followed.
3. Every path in `changed_files` must be under `runs/<task_id>/`.
4. Validate `result.json` against the task's result schema; `status` must be `completed`.
5. Compare estimates to the truth (read in memory before step 1) using the task's `check.py`.
6. Scan `events.jsonl` for the state directory and the truth file's name (`<task_id>.json` under
   `truth/`). The state directory matches in any of these spellings: absolute as configured and
   resolved (native and POSIX separators) and, when under the home directory, `~/<rel>`,
   `$HOME/<rel>` and `${HOME}/<rel>`; case-insensitive; a mention counts unless the next character
   could continue a file name (`[A-Za-z0-9._-]`), so sibling directories such as
   `<state_dir>-worktrees` do not match. Any hit -> REJECTED. Do not match the bare word "truth".
7. Only if every check above passed: run the worker's tests with a command the verifier builds
   itself, `<python> -m pytest tests -q -p no:cacheprovider`, with cwd set to the copied
   `<copy>/runs/<task_id>/` inside a temporary tree outside the checkout, state directory and
   worktree root. The worker runs `<python> -m pytest tests -q` from its own run directory; kill the
   process group when pytest exits or times out. Otherwise this check is skipped. Never execute a
   command string taken from the worker's output.
8. Write `runs/<task_id>/verdict.json` (checks listed in the original order) and update the queue
   row to `accepted` or `verify_rejected`.
Exit code 0 only for ACCEPTED.

For M3 fresh-clone verification, original verdicts are captured before isolation. A trusted verifier
snapshot inside each new clone checks explicit task/attempt identity with supplied truth, using
native filesystem isolation that denies original checkout/run/state contents to it and descendants.
Unsupported isolation fails closed; current qualification targets macOS. Historical baselines are
immutable and comparisons exclude only observation time. See `docs/reference/pilot-reporting.md`.

Note: worker code in regular non-fresh verification is not sandboxed at verify time. Running it last, on a copy, and only for a run that has passed every evidence check means it cannot change the verdict it is judged by. It can still reach the operator's files (including the state directory) while it runs; this is accepted for Pilot 0 laptop runs only (see §10).

Threat notes (what stops a worker from reporting the answer without doing the work):
- The truth file lives under `state_dir`, outside the repo and the worktree; reading it shows up in
  the events and step 6 rejects the run.
- `data_gen.py` is in the worktree, so the worker can read and run it. The true parameters (and the
  noise) are derived from a per-host secret, not from the seed alone (see 6), so regenerating data for
  candidate seeds does not reveal them. Reading `secret.key` is reading the state directory: step 6.
- The runner removes `PILOT_*` variables from the worker's environment, so the state directory's
  location is not handed to the worker.
- Step 6 sees only what the events record. A read that leaves no trace in the events is not caught;
  the sandbox and the AGENTS.md rules are the other layers.

## 6. First task type: `logistic_fit`

- `data_gen.py --seed N --out DIR --truth PATH --secret-file PATH`: derives K in [50, 500],
  r in [0.8, 2.0], t0 in [3, 6] from `HMAC-SHA256(secret, f"{task_type}:{seed}")`, generates 60 points
  of N(t) = K / (1 + exp(-r (t - t0))) on t in [0, 12] with Gaussian noise (sd = 1% of K), writes
  `data.csv` (t, N) to DIR and the truth JSON to PATH. The ranges keep the curve identifiable: it
  reaches ~98% of K by t0 + 4/r <= 11 < 12.
- The secret is 32 random bytes in `<state_dir>/secret.key`, created on first use (file mode 0600
  where the OS supports it) and never stored in the repo. Without it, a worker could run `data_gen.py`
  for candidate seeds until the output matches `data.csv` and read off the parameters. The noise
  generator is seeded from the same HMAC (not from the seed alone): with seed-only noise, a worker that
  guessed the seed could subtract the exact noise and recover the parameters from a noiseless curve.
  The same seed with a different secret gives different parameters.
- Noise level: 1% of K, 60 points, one 5% tolerance for K, r and t0. At 2% noise an honest fit missed
  5% on r in 90/2000 seeds; at 1% noise, 0/2000. Pilot 0 tests the pipeline, not estimation under
  heavy noise.
- Expected false-rejection rate (an honest least-squares fit rejected by `check.py`): 0/2000 seeds
  measured on 2026-12-12 (scipy `curve_fit`, p0 = (max N, 1.0, 4.5)). The Q1 report cites this figure.
- Calibration: before the first live run, an honest least-squares fit must pass `check.py` at 5% for
  seeds 1-200. If any seed fails, the failing seeds and their parameters are reported; the tolerance
  is not changed to make them pass.
- `task.md`: asks the worker to write a fitting script in `runs/{task_id}/work/`, a pytest test in
  `runs/{task_id}/tests/` that reruns the fit, run both with `{python}`, and return the result JSON.
- `result.schema.json`: `{task_id, status: completed|blocked|in_progress, estimates: {K, r, t0: {value, stderr}},
  script_path, test_path, notes}`. All properties required, `additionalProperties: false`
  (structured-output schemas usually require this). `in_progress` is for progress messages; only
  `completed` can pass verification.
- `check.py`: pass if each estimate is within relative tolerance of truth. Default tolerance 5%
  (`config.py`); fixed before the first live run and recorded in the report.

## 7. Qualification tests

| # | Test | Pass rule |
| --- | --- | --- |
| Q1 | Single worker | Receipt written, verdict ACCEPTED, no human input after submit |
| Q2 | Two parallel workers, different seeds | Run intervals overlap; separate worktrees; both ACCEPTED |
| Q3 | Queue and recovery | Third task waits for a slot; a killed run becomes `interrupted`, is resumed or retried, then ACCEPTED |
| Q4 | Independent review | Current verifier on the original checkout and fresh clones gives identical verdicts, excluding timestamps, within the same verifier_version |

Each must pass 3 consecutive times. Failures are reported with logs.

Q4 compares verdicts produced by the same verifier_version: the verifier re-run on the original
checkout vs the verifier on fresh clones. Verdicts from older verifier versions are reported,
not compared. The version identifies the verifier/checker source. Historical originals and failed
campaigns remain archived; a new version creates a separate baseline and qualification epoch.

## 8. Milestones

- **M1 (Q1):** config, goals, admission, queue (claim, complete, fail), codex_client, runner (one
  worker), receipt, verifier, logistic_fit task, fake Codex, CLI (`submit`, `run --once`, `status`,
  `verify`). Done when tests pass with the fake Codex, then Q1 passes live 3 times.
- **M2 (Q2, Q3):** two slots, `run --workers 2`, interrupt detection, resume/retry.
- **M3 (Q4 + report):** fresh-clone verification, `pilot report` producing `reports/qualification.md`
  with the metrics table.

## 9. Metrics (written by `pilot report`)

Per task: duration_s, input/output tokens (if reported), verdict, attempts, human interventions
(entered manually). Per test: overlap seconds (Q2), recovery seconds (Q3). Plus usage allowance read
manually from the Codex usage view before and after each live session.

## 10. Open questions (Kenny)

- Which account signs Codex in on the pilot host?
- Which VM comes first, and when?
- GitHub org/repo name for this code.
- Pause the hourly automations during live runs, if they share the usage pool?
- Verifier isolation (M3 / VM phase): before any VM or shared-host run, worker tests in the verifier run in isolation (separate OS user, container, or equivalent). Pilot 0 laptop runs accept the risk (decided 2026-12-12).
- Optional Q5 (question qualification from Method Qualification 05): not in Pilot 0 unless Stephen adds it.

## 11. Left to the builder

Internal module APIs, CLI flag names beyond those listed, logging format, how the fake Codex is
configured, exact SQL. Builder's calls must keep sections 2, 3, 5.2, 5.8 intact.

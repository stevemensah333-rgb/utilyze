# Pilot 0 M1 readiness check (2026-12-12)

Branch `m1`. Nothing in this check started a real Codex process.

## 1. Tests

```
$ uv run pytest -q
...
353 passed in 145.86s (0:02:25)
```

(Re-run after the final fix wave; was 338 before it.)

## 2. Lint and format

```
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
36 files already formatted
```

## 3. Dry-run with real defaults

Paths are redacted: `<home>` is the operator's home directory and `<state_dir>` the default
state directory. No tracked file spells either (see `tests/test_no_state_dir_literals.py`).

```
$ ls -d <state_dir> 2>&1        # before
ls: <state_dir>: No such file or directory
$ env -u PILOT_STATE_DIR -u PILOT_WORKTREE_ROOT -u PILOT_WORKER_VENV -u PILOT_WORKER_PYTHON \
      -u PILOT_CODEX_CMD -u PILOT_REPO_ROOT uv run pilot dry-run --seed 1
{
  "cwd": "<home>/.utilyze-pilot0-worktrees/logistic_fit-DRYRUN",
  "argv": [
    "codex",
    "exec",
    "--json",
    "--ignore-user-config",
    "-m",
    "gpt-6.1-sol",
    "-c",
    "model_reasoning_effort=\"medium\"",
    "--sandbox",
    "workspace-write",
    "--output-schema",
    "tasks/logistic_fit/result.schema.json",
    "-o",
    "runs/logistic_fit-DRYRUN/result.json",
    "# Fit a logistic growth curve\n\nFollow the rules in AGENTS.md at the repository root. Your task id is `logistic_fit-DRYRUN`.\n\nThe data is a CSV file with columns `t` and `N`, at `runs/logistic_fit-DRYRUN/input/data.csv`. It follows\nN(t) = K / (1 + exp(-r * (t - t0))) plus Gaussian noise. Estimate K, r and t0\nby least squares, with a standard error for each.\n\n1. Write a fitting script in `runs/logistic_fit-DRYRUN/work/`. It reads the CSV and prints the estimates.\n2. Write a pytest test in `runs/logistic_fit-DRYRUN/tests/` that reruns the fit on the same CSV\n   and checks that the estimates are finite and that the fitted curve describes the data.\n3. Run the script with `<home>/.utilyze-pilot0-worker-venv/bin/python`.\n4. Run the test with `<home>/.utilyze-pilot0-worker-venv/bin/python -m pytest runs/logistic_fit-DRYRUN/tests -q -p no:cacheprovider`.\n\nWrite only inside `runs/logistic_fit-DRYRUN/`. Report only numbers your script produced.\n\nYour final message must be only the JSON object required by the output schema:\n`task_id`, `status` (`completed` or `blocked`), `estimates` (`K`, `r`, `t0`, each with\n`value` and `stderr`), `script_path`, `test_path` (paths relative to the repository root)\nand `notes`. If you cannot finish, use status `blocked`, set unknown values to null and\nexplain in `notes`.\n"
  ],
  "stdin": "DEVNULL",
  "timeout_s": 1200.0,
  "env_removed": [
    "PILOT_*"
  ]
}
$ ls -d <state_dir> 2>&1        # after
ls: <state_dir>: No such file or directory
```

Dry-run created no state directory. Re-checked at commit `351f42e` (final fix wave), before and
after the same dry-run; `git status --porcelain` printed nothing both times:

```
--- before
$ git status --porcelain
$ echo "exit=$? lines=$(git status --porcelain | wc -l)"
exit=0 lines=0
$ ls -d <state_dir>
ls: <state_dir>: No such file or directory
$ (dry-run as above)
--- after
$ git status --porcelain
$ echo "exit=$? lines=$(git status --porcelain | wc -l)"
exit=0 lines=0
$ ls -d <state_dir>
ls: <state_dir>: No such file or directory
```

argv matches the brief. Every flag is present in `docs/reference/codex-help.txt` (grep hit counts):
`--json` 2, `--ignore-user-config` 2, `-m, --model` 3, `-c, --config` 4, `--sandbox` 2
(`workspace-write` is a listed value), `--output-schema` 2, `-o/--output-last-message` 2.

## 4. No test can reach a real binary

`grep -rn "codex" tests/ | grep -v fake` shows only: assertions about argv/reasons, receipt
fixtures, and `tests/test_codex_client.py`. Reasons a real binary is unreachable:

- `tests/conftest.py` has an autouse fixture `pilot_env` that sets `PILOT_CODEX_CMD` to
  `[sys.executable, tests/fakes/fake_codex.py]` and redirects state, worktree root and worker venv
  into `tmp_path` for every test.
- `codex_client.run_codex` and `codex_version` carry a tripwire that raises
  `CodexError("real codex called under pytest")` for `codex`, `codex.cmd`, absolute paths, `env codex`
  wrappers and symlinks to a real codex (tests: `test_tripwire_blocks_real_codex`,
  `..._version`, `..._catches_wrapped_codex`, the symlink test).
- The `no_spawn` fixture in `test_codex_client.py` replaces `subprocess.Popen` and `subprocess.run`
  in `pilot.codex_client` with a function that raises, so a tripwire regression fails loudly
  instead of spawning.
- Tests that name `codex` as a command (`test_run_codex_missing_binary`, `test_config`) either use
  a nonexistent binary, or only build settings or argv without spawning.

## 5. Not yet verified (spec 5.7): the first live probe run must answer

1. The exact field holding the session id in `thread.started`.
2. Whether and where `turn.completed` reports token usage.
3. The full set of event types (help says only "Print events to stdout as JSONL").
4. That the default sandbox is read-only (help lists modes, not the default).
5. Which sandbox a resumed session runs under, since `exec resume` takes no `--sandbox`.
6. Whether `codex exec resume -c sandbox_mode=...` (or another `-c` key) sets the sandbox for a
   resumed session.
7. Whether a sandboxed worker can execute an interpreter outside the worktree (spec 5.6; the worker
   venv lives outside the state dir).
8. That `-c model_reasoning_effort=...` takes effect under `--ignore-user-config`, confirmed from
   events or output.
9. Whether `codex exec --output-schema` accepts the `$schema` and `title` keywords in
   `tasks/logistic_fit/result.schema.json` (structured-output schemas may allow only a subset of
   JSON Schema).

The parser stores raw events and treats these fields as optional.

## 6. Expected false-rejection rate

Spec section 6: an honest least-squares fit rejected by `check.py`: 0/2000 seeds (scipy `curve_fit`,
1% noise, 5% tolerance). The Q1 report cites this figure. Calibration before the first live run:
an honest fit must pass `check.py` at 5% for seeds 1-200; failures are reported, tolerance is not
changed.

The calibration (`test_honest_fit_passes_tolerance_for_seeds_1_to_200` and the 2000-seed figure)
used a fixed test secret, `bytes(range(32))`, not the host's `secret.key`. That is statistically
fine: the HMAC output is uniform whatever the key, so K, r, t0 and the noise are uniform draws from
the same ranges and the same distribution under either secret; only which draw a given seed gets
changes. The host secret is never read by tests, and the calibration does not depend on it.

## 7. Live-run gates (all required; M1 stops here)

1. Omarion's sign-off on `pilot/verify.py` and `tasks/logistic_fit/check.py`.
2. A user message containing "live run approved".
3. The user runs `pilot setup-worker-env` (it uses the network).
4. The Codex account for live runs is confirmed (spec §3 and §10: "Which account signs Codex in on
   the pilot host?" is still open with Kenny).
5. `codex login status` passes on the host. This is read-only and run by the user, not by the
   orchestrator or any test.
6. An explicit, recorded decision on risk 8a (verify-time worker pytest runs unsandboxed as the
   operator). Accepting it for Q1 is a valid decision, but it must be made; it is a gate, not only a
   risk.
7. A distinct seed for every Q1 run. `pilot submit` now refuses a seed already used for the same
   task type (any status), because runs of one seed would share data through the repo's git object
   store.
8. Runs start from a clean checkout of `main` at the same commit as each run's `base_commit`
   (`git status --porcelain` empty; the runner branches from `HEAD`).

## 8. Open risks before live runs

a. **Verify-time worker pytest runs unsandboxed as the operator.** It can touch `state_dir` (other
   tasks' truth files, `secret.key`, the queue DB) and escape with `setsid`. M1 mitigations: evidence
   is judged before worker code runs, on a temp copy, and the process group is killed after exit.
   Needs an isolation decision (separate OS user, sandbox, or a host without `state_dir`).
b. **The truth file and secret are protected by HMAC plus the event scan, not by access control.**
   The Codex workspace-write sandbox limits writes, not reads.
c. **Windows paths are untested:** `taskkill`, Job object for orphans, `.cmd` prompt quoting.
d. **Choices beyond the brief, for Omarion to confirm:** `mentions_path` was widened (next char not
   in `[A-Za-z0-9._-]`, case-insensitive, `$HOME` forms), and the verifier has extra integrity checks
   (unlisted-file walk; result and events must be hashed; the receipt must record
   `exit_status: completed` and `exit_code: 0`).
   - **Verifier execution order changed.** Every evidence check (receipt, hashes, scope, result
     schema and status, estimates, no-peeking) is judged first, from files read into memory; the
     truth file is read before any worker code runs. `worker_tests` runs last, only if every earlier
     check passed, on a temporary copy of `runs/<id>/` outside the checkout, state dir and worktree
     root, and its process group is killed after pytest exits. The verdict still lists checks in
     spec order.
   - **Events relocation (runner).** Codex stdout and stderr are now captured in a runner-private
     directory, `<state_dir>/runs/<task_id>/` (mode 0700), not in the worktree. After Codex exits
     (any outcome, including timeout) the runner installs fresh copies as `runs/<id>/events.jsonl`
     and `runs/<id>/stderr.log`, replacing whatever the worker left there (a symlink included), then
     hashes and commits them. Session id and usage are parsed from the private copy. So the worker
     can no longer rewrite the events the verifier scans. Spec 5.4 step 4 says stdout "goes to"
     `runs/<task_id>/events.jsonl`; the final location is unchanged, only the capture path moved.

## 9. Proposed spec amendment for §5.8 (needs Stephen's approval)

Not applied: spec §5.8 is unchanged. Proposed wording, to replace the step list and add one note:

> Input: a task id and a checkout of `run/<task_id>` (M3: a fresh clone). The checkout is untrusted.
> The verifier first reads the truth file into memory, then runs the evidence checks, then the
> worker's tests last. Steps, in execution order:
> 1. Validate `receipt.json` against its schema. The receipt must name this task, task type and
>    `run/<task_id>`, and record `exit_status: completed` with `exit_code: 0`.
> 2. Recompute SHA-256 of every listed artifact; all must match. In addition: `result.json` and
>    `events.jsonl` must be listed; every path in `changed_files` under `runs/<task_id>/` (except
>    `receipt.json`) must be listed; and every file on disk under `runs/<task_id>/` must be listed,
>    except `receipt.json`, `verdict.json`, interpreter/pytest cache directories and OS junk files
>    (`.DS_Store`, `Thumbs.db`, `desktop.ini`). Symlinks are never followed.
> 3. Every path in `changed_files` must be under `runs/<task_id>/`.
> 4. Validate `result.json` against the task's result schema; `status` must be `completed`.
> 5. Compare estimates to the truth (read in memory before step 1) using the task's `check.py`.
> 6. Scan `events.jsonl` for the state directory and the truth file's name (`<task_id>.json` under
>    `truth/`). The state directory matches in any of these spellings: absolute as configured and
>    resolved (native and POSIX separators) and, when under the home directory, `~/<rel>`,
>    `$HOME/<rel>` and `${HOME}/<rel>`; case-insensitive; a mention counts unless the next character
>    could continue a file name (`[A-Za-z0-9._-]`), so sibling directories such as
>    `<state_dir>-worktrees` do not match. Any hit -> REJECTED. Do not match the bare word "truth".
> 7. Only if every check above passed: run the worker's tests with a command the verifier builds
>    itself, `<python> -m pytest runs/<task_id>/tests -q -p no:cacheprovider`, on a temporary copy of
>    `runs/<task_id>/` outside the checkout, the state directory and the worktree root; kill the
>    process group when pytest exits or times out. Otherwise this check is skipped. Never execute a
>    command string taken from the worker's output.
> 8. Write `runs/<task_id>/verdict.json` (checks listed in the original order) and update the queue
>    row to `accepted` or `verify_rejected`.
>
> Note: worker code is not sandboxed at verify time; running it last, on a copy, and only for a run
> that has passed every evidence check means it cannot change anything the verdict depends on.

## 10. Manual recovery

A row left `running` after Ctrl-C or a crash has no M1 CLI fix; recovery is M2. Until then, after
checking no runner process is alive, reset it by hand:
`sqlite3 <state_dir>/pilot.sqlite3 "UPDATE tasks SET status='failed', reason='manual recovery: runner died', pid=NULL, slot=NULL WHERE task_id='<id>' AND status='running'"`,
then remove the worktree and `run/<id>` branch before resubmitting with a new seed.

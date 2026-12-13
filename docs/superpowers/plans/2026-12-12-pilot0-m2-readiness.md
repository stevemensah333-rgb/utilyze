# Pilot 0 M2 readiness (2026-12-12)

## Verifier run-directory sign-off (2026-12-12)

Stephen relayed Omarion's approval of the `pilot/verify.py` change at commit `8fe8b14`
on 2026-12-12. The implementation commit is `bfdb1fb`; verifier version is
`0.1.0+62fc3a8b88f8f039`. The verifier builds `python -m pytest tests -q -p no:cacheprovider`
and runs it from the copied `runs/<task_id>/`, matching the worker's test cwd. The approval
covers that reviewed change; it is not inferred from the internal code review.

The user authorized merging this change into main, testing and pushing the merged tree,
then Q2 attempt 4 (at most six live invocations, stop at the first failed pair), followed
by Q3 only if Q2 passes (at most fifteen live invocations, three scripted recovery passes,
stop at the first failed pass). Resume stays off. Live campaigns must start from clean main.
Older readiness evidence below is retained as historical evidence.

Campaign results recorded on 2026-12-13, from clean main `bc362db`:

- Merged-tree suite: `552 passed in 387.90s (0:06:27)`; ruff clean, 63 files formatted.
- Q2 attempt 4: PASSED, three consecutive pairs, six ACCEPTED tasks, 6/6 live invocations.
- Q3: PASSED, three recovery groups, nine ACCEPTED tasks, 12/15 live invocations. Worker
  SIGKILL offsets were 30.004, 30.002 and 30.001 seconds. Authenticated orphan cleanup
  returned -9; each retry used a fresh `.a2` branch/worktree/session. The third task waited
  for a slot in each group; peak concurrency was two. Resume remained off.
- Q4: PASSED, 90/90 full matches across three complete rounds covering 30 completed tasks,
  including three checks per new task. Q4 used no Codex invocations.
- Full receipts, persisted attempt rows, latency/session/input evidence and per-run usage
  are in `reports/q2.md`, `reports/q3.md`, and `reports/q4.md`. Prior failures remain preserved.

Implemented on `feat/pilot0-m2`, based on `main` at `f3cd539`. M2 is not merged.
No real Codex process was started. Q2/Q3 results here are fake E2E results, not live qualification.
The preceding AGENTS.md restructuring was committed and pushed on main as `f3cd539` after
`uv run pytest -q` reported `378 passed in 154.35s (0:02:34)` and ruff was clean.
Worker rule text was preserved; the builder section points to CLAUDE.md and the spec.

## Task-by-task evidence

Implementation proceeded task by task, with new feature tests run before production edits.
RED evidence included missing naming/process/recovery/worker modules; queue checks (10 failed),
client additions (11 failed), fake extensions (4 failed), runner additions (8 failed), verifier
additions (3 failed), and CLI additions (5 failed). Some new integration checks already passed
because earlier tasks had supplied their behavior. Every task ran the full suite and ruff before
its commit/push. Task 8's first green attempt had one bounds-message mismatch; validation moved
out of argparse's type callback, the failing check passed, and the full focused run then passed.

| Task | `uv run pytest -q` output |
| --- | --- |
| 1: Naming and config | 385 passed in 142.12s (0:02:22) |
| 2: Queue attempts and capacity | 393 passed in 146.45s (0:02:26) |
| 3: Process liveness and resume argv | 407 passed in 145.77s (0:02:25) |
| 4: Fake extensions | 411 passed in 149.66s (0:02:29) |
| 5: Runner retries and resume | 421 passed in 179.12s (0:02:59) |
| 6: Recovery | 430 passed in 180.43s (0:03:00) |
| 7: Attempt-aware verification | 434 passed in 186.34s (0:03:06) |
| 8: Workers and CLI | 447 passed in 197.22s (0:03:17) |
| 9: Q2 E2E | 448 passed in 203.43s (0:03:23) |
| 10: Q3 E2E | 450 passed in 227.36s (0:03:47) |
| 11: Resume E2E | 452 passed in 232.36s (0:03:52) |

## Final verification

```text
$ uv run pytest -q
460 passed in 247.41s (0:04:07)
```

```text
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
47 files already formatted
```

## Q2/Q3 and resume E2E

```text
$ uv run pytest tests/test_e2e_m2.py -v -s
============================= test session starts ==============================
platform darwin -- Python 3.12.13, pytest-9.2.0, pluggy-1.7.0 -- <home>/Desktop/utilyze/.venv/bin/python
cachedir: .pytest_cache
rootdir: <home>/Desktop/utilyze
configfile: pyproject.toml
collecting ... collected 5 items

tests/test_e2e_m2.py::test_q2_two_workers_in_parallel Q2: overlap_s=3.518, run_wall_s=4.305, accepted=2, peak_fakes=2
PASSED
tests/test_e2e_m2.py::test_q3_third_task_waits_and_killed_run_recovers Q3: third_waited=True, accepted=3, recovered_attempt=2, orphan_gone=True, peak_fakes=2, recovery_run_s=0.963
PASSED
tests/test_e2e_m2.py::test_q3_max_attempts_then_failed Q3 exhaustion: attempts=2, final_status=failed, third_claimed=False
PASSED
tests/test_e2e_m2.py::test_resume_path_with_flag_on resume: enabled=True, mode=resume, attempt=2, accepted=True
PASSED
tests/test_e2e_m2.py::test_resume_flag_off_retries_fresh resume: enabled=False, mode=fresh, attempt=2, accepted=True
PASSED

============================== 5 passed in 38.46s ==============================
```

Q2 checks separate worktrees/worker pids, slots 1 and 2, overlapping run records, at least
two seconds of fake execution overlap, and a run wall time below the sum of the sleeps.
Both outputs are independently verified. A separate two-parent test proves four launched
worker loops still never exceed two active fakes.

Q3 observes C admitted while A and B run, kills A's worker, lets B then C finish, and starts a
second parent. Recovery kills A's orphan, salvages its session id, and retries fresh as attempt 2.
All three tasks are independently ACCEPTED. It also checks no overlapping attempts share a slot
or worktree, C claimed after B finished, and no third retry after two interrupted attempts.
`recovery_run_s` measures the second CLI invocation, not a live recovery metric.

Resume E2E independently checks both the enabled resume path (same session/branch/worktree) and
the default fresh path (new branch/worktree), with attempt 2 independently ACCEPTED.

## Dry-run with real defaults

PILOT_* variables were removed for both commands. Home paths below are redacted, as in the M1
readiness record, so tracked files cannot contaminate the verifier's no-peeking scan.
Every flag was checked against the matching exec or exec-resume section of
`docs/reference/codex-help.txt`. Neither command executed the printed argv.

```text
$ uv run pilot dry-run --seed 1
{
  "cwd": "<home>/.utilyze-pilot0-worktrees/logistic_fit-DRYRUN",
  "argv": [
    "codex",
    "exec",
    "--json",
    "--ignore-user-config",
    "-m",
    "gpt-5.6-luna",
    "-c",
    "model_reasoning_effort=\"medium\"",
    "--sandbox",
    "workspace-write",
    "--output-schema",
    "tasks/logistic_fit/result.schema.json",
    "-o",
    "runs/logistic_fit-DRYRUN/result.json",
    "# Fit a logistic growth curve\n\nFollow the rules in AGENTS.md at the repository root. Your task id is `logistic_fit-DRYRUN`.\n\nThe data is a CSV file with columns `t` and `N`, at `runs/logistic_fit-DRYRUN/input/data.csv`. It follows\nN(t) = K / (1 + exp(-r * (t - t0))) plus Gaussian noise. Estimate K, r and t0\nby least squares, with a standard error for each.\n\n1. Write a fitting script in `runs/logistic_fit-DRYRUN/work/`. It reads the CSV and prints the estimates.\n2. Write a pytest test in `runs/logistic_fit-DRYRUN/tests/` that reruns the fit on the same CSV\n   and checks that the estimates are finite and that the fitted curve describes the data.\n3. Run the script with `<home>/.utilyze-pilot0-worker-venv/bin/python`.\n4. Run the test with `<home>/.utilyze-pilot0-worker-venv/bin/python -m pytest runs/logistic_fit-DRYRUN/tests -q -p no:cacheprovider`.\n\nWrite only inside `runs/logistic_fit-DRYRUN/`. Report only numbers your script produced.\n\nYour final message must be only the JSON object required by the output schema:\n`task_id`, `status` (`completed`; `blocked` only as below; `in_progress` only for progress\nmessages, never the final message), `estimates` (`K`, `r`, `t0`, each with `value` and `stderr`), `script_path`, `test_path` (paths relative to the repository root)\nand `notes`.\n\nProgress messages use status `in_progress` (null estimates, short note). Your final\nmessage is the result JSON with status `completed`, sent after you have run your fit script\nand your tests with `<home>/.utilyze-pilot0-worker-venv/bin/python`. Use `blocked` only as AGENTS.md says: after a command you ran\nfailed, quoting that command in `notes`.\n"
  ],
  "stdin": "DEVNULL",
  "timeout_s": 1200.0,
  "env_removed": [
    "PILOT_*"
  ]
}
```

Flags found in matching captured help: `--json`, `--ignore-user-config`, `-m`, `-c`, `--sandbox`, `--output-schema`, `-o`.

```text
$ uv run pilot dry-run --resume 00000000-0000-0000-0000-000000000000
{
  "cwd": "<home>/.utilyze-pilot0-worktrees/logistic_fit-DRYRUN",
  "argv": [
    "codex",
    "exec",
    "resume",
    "--json",
    "--ignore-user-config",
    "-m",
    "gpt-5.6-luna",
    "-c",
    "model_reasoning_effort=\"medium\"",
    "--output-schema",
    "tasks/logistic_fit/result.schema.json",
    "-o",
    "runs/logistic_fit-DRYRUN/result.json",
    "00000000-0000-0000-0000-000000000000",
    "Continue the task you started in this repository and finish it. Follow AGENTS.md. Your final message must be only the JSON object required by the output schema."
  ],
  "stdin": "DEVNULL",
  "timeout_s": 1200.0,
  "env_removed": [
    "PILOT_*"
  ],
  "mode": "resume"
}
```

Flags found in matching captured help: `--json`, `--ignore-user-config`, `-m`, `-c`, `--output-schema`, `-o`.

The default state directory already existed before these dry-runs (as recorded in the handoff).
It existed afterward, and its inode and modification time were unchanged. No absence claim is made.
The isolated dry-run CLI tests additionally assert that nonexistent temporary state and worktree
roots are not created.

## Decisions and limits

- Work is on the feature branch in the existing checkout. The installed editable package remains
  consistent with the source; main stays at the instructions-only commit until merge approval.
- The literal Q3 sleep recipe would let A's orphan finish before serial B+C. The tests use POSIX
  SIGSTOP on A's fake group before killing its worker, keeping a real orphan for recovery to kill.
  The resume crash tests use the same control for slow-host stability. These E2E orphans are
  suspended; active hung-tree cleanup is also tested independently.
- PID reuse remains a known limit: a dead runner's pid can refer to an unrelated live process,
  keeping the slot occupied until that process exits. Orphan cleanup also relies on recorded pids.
- Windows process and taskkill paths are implemented but untested on this macOS host. POSIX kill
  scenarios are skipped on Windows; that is not Windows qualification.
- Resume stays off until a live run confirms the resumed session's sandbox (spec section 5.7).
- The independent verifier's existing laptop-only execution assumptions remain unchanged.

## Gates before any live Q2/Q3

All M1 live-run gates still apply (see the M1 readiness record and current handoff):
Omarion review of verifier/checker, a user message saying "live run approved" with an explicit
run budget, the prepared worker environment, confirmed account and login, distinct seeds,
a clean main checkout, and verifier isolation before any VM/shared-host run.
`pilot/verify.py` changed in M2; Omarion must review this new version before any live run.
No checker changes were made in M2.

Additionally record usage readings before and after the concurrent Q2/Q3 session (spec section 9),
including the second concurrent run. A Codex operator on the same login shares the workers' usage
pool, so operator usage must be disclosed in that report. Resume remains disabled until its
sandbox is confirmed in a separately approved live run. Live Q2/Q3 still require three consecutive
successful qualifications; none were attempted here.

## Branch review

A fresh read-only reviewer checked `f3cd539..2fffa31`, confirmed the five named focus cases,
and reported two Important findings and one Minor finding. No Critical findings were reported.
The initial readiness suite before review was `452 passed in 232.24s (0:03:52)`.

Both Important findings were reproduced and fixed in one TDD pass. The focused regression
command selected `resumed_session or missing_private or cleanup_failure or unconfirmed_runner
or bad_row_does` across the verifier, runner, recovery, workers and CLI test files:

```text
Before: 9 failed, 147 deselected in 12.46s
After:  9 passed, 147 deselected in 11.93s
```

The fixes deliberately supersede two plan details in favor of the spec's stronger evidence and
capacity requirements:

- Every attempt now has its own private capture directory, including resumed attempts. For
  attempt 2 it is `<state_dir>/runs/<id>-a2/`, even when the worktree is still `<id>`.
  Attempt 1's raw capture is preserved. For resume, prior-session and current events are joined
  with a newline into a private `session.events.jsonl`, then installed and hashed as the normal
  `runs/<id>/events.jsonl` artifact. This binds all session evidence into independent verification.
  Current invocation usage is still parsed from its own raw capture. A truncated prior line
  cannot consume the new invocation's first event. Missing prior evidence forces a fresh retry.
  A regression with a forbidden prior read now has valid artifact hashes and is REJECTED by
  `no_peeking`; the honest truncated-line case remains ACCEPTED.
- If runner liveness is uncertain or orphan termination raises, the task stays `running` with
  its pid/slot/attempt intact, a safe error reason, and no terminal attempt outcome. Other rows
  can recover, but replacements cannot use that retained slot. Both parent and `--once` report
  the pending cleanup and exit 1. A later successful recovery can release the slot; an exhausted
  attempt becomes failed only after cleanup succeeds. Post-cleanup evidence errors may still
  fail a task because process ownership is then safe to release.

The fix pass is validated by regression tests, the five E2E cases above, and the final full suite;
there was no second fresh review after the fixes.

Deferred Minor: if the second child spawn raises, the parent does not wait for/reap the first
child. The child remains queue-owned and subject to capacity checks, but can continue draining
work after that parent reports an error. This finding was not changed in the Important-only fix pass.

Residual callback-design risk: a hard kill strictly between `Popen` and persisting its PID can
leave an unrecorded orphan. This narrow window was not reproduced or qualified; the callback
is immediate but is not atomic with spawning. Recovery cannot guarantee cleanup of a process
whose PID was never recorded. This remains explicit for merge review alongside PID reuse,
untested Windows execution, live sandbox confirmation, and existing laptop isolation limits.

Stop before merging to main. No live runs were made.

## Subsequent safety review

The later review reproduced unrelated-group signaling, permission-denied capacity release,
the spawn-to-PID-recording crash window, custom-id retry collisions and partial parent startup.
The user authorized all recommended fixes and merge. The current implementation and qualification
preparation are documented in [M2 safety fixes](2026-12-12-pilot0-m2-safety.md). That document and
the amended spec supersede the residual PID-cleanup/naming limitations above; the earlier review
and evidence remain historical records. Q2 has not started: manual usage and review gates remain.

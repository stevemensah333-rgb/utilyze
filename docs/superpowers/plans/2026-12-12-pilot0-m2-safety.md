# M2 safety review fixes and Q2 preparation (2026-12-12)

The user authorized the five review fixes and merge, followed by Q2 only: at most six real
invocations, three consecutive passes with two new tasks in parallel, resume disabled. No real
Codex invocation has been started during this safety build. Live Q2 must wait for manual usage
readings for both workspaces and the existing pre-live review gate.

## Changes from ab86c89

1. **Instance-bound cleanup.** Recovery no longer signals a saved numeric PID/PGID. A trusted,
   isolated supervisor exposes an authenticated localhost endpoint and schema-validated signed
   completion proof. Only that owner signals its own unreaped POSIX child/group or Windows Job
   handle. An unknown endpoint, wrong instance, malformed proof, or unconfirmed cleanup retains
   the reservation. Reused numeric IDs do not authorize a signal.
2. **Permission failure.** A failed group kill is not success while live members remain. Cleanup
   only finishes after verifying no live members; otherwise the owner stays available for retry
   and the task retains its slot. Recovery never marks a task accepted.
3. **Launch handshake.** Ownership commits before the runner sends activation. Runner death
   before activation closes stdin without executing Codex. After activation, the supervisor
   survives runner death, records Codex's pid independently and can stop it even if the runner
   died before saving that pid. A signed completion survives normal supervisor exit. The
   supervisor has a separate process group from the runner and ignores worker-directory Python
   dependencies through isolated mode. No new CLI flags are passed to Codex.
4. **Injective names.** Retry names use `.aN` instead of `-aN`, while first-attempt names stay
   unchanged. Dots are forbidden in task ids at both CLI and queue boundaries. Custom task
   `sample-a2` can coexist with task `sample`, attempt 2, without branch or capture collisions.
   Schema-3 migration preserves existing capture locations and branch/worktree metadata.
5. **Partial startup.** A later worker-spawn error waits for workers already started before
   propagating the error. It does not abandon background work.

The process owner is deterministic containment around the existing CLI, not an agent. Stdlib
process/socket/crypto primitives plus the existing jsonschema dependency are used. There are no
new packages, API keys, paid services, shell command strings, or external control listeners.
Codex receives the same workspace-write sandbox, DEVNULL stdin, model/effort/schema arguments,
and sanitized environment as Q1/M2. Control secrets are not printed by `status --runs --json`.

## Evidence

Tests were run RED before fixes for naming/namespace validation, partial startup, launch ownership
callbacks, legacy ambiguity, monitor failures, dependency poisoning, generic-launch tripwire,
foreground-signal isolation, status-secret exposure and bounded retry configuration.

```text
$ uv run pytest tests/test_codex_client.py tests/test_queue.py tests/test_runner.py tests/test_recovery.py tests/test_workers.py tests/test_cli.py -q
174 passed in 77.57s (0:01:17)
$ uv run pytest tests/test_supervision.py tests/test_naming.py tests/test_queue.py tests/test_recovery.py tests/test_workers.py tests/test_config.py -q
137 passed in 15.39s
$ uv run pytest tests/test_e2e_m2.py -v -s
5 passed in 38.61s
```

That fake E2E run measured Q2 overlap 3.511 seconds and run wall time 4.380 seconds, with two
ACCEPTED tasks and peak two fakes. Q3 observed the waiting task, killed the orphan, retried as
attempt 2, and verified three ACCEPTED tasks, with peak two fakes. Resume on and off also passed.
Additional integration checks reproduce a hard worker death before Codex PID persistence and
confirm authenticated recovery stops the actual fake; custom-id retry/resume checks preserve the
other task's private evidence. All numbers above came from commands in this build.

```text
$ uv run pytest -q
501 passed in 279.63s (0:04:39)
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
49 files already formatted
```

A fresh independent review of candidate tree `56303a1a79bcf63bb08376acf5ba7aa3e2e3f139`
found no actionable P0-P2 or merge-blocking finding. Its independent targeted verification ran
21 tests in 4.41 seconds. Source/schema/tests matched that reviewed tree. This is a code review,
not a live authorization or Omarion's required verifier sign-off. Linux waitid and Windows native
execution were inspected but not run on this macOS host.

## Boundaries

- Windows Job/process-handle code is implemented but untested on this macOS host; no Windows live
  qualification is claimed. Unsupported containment fails before execution or retains ownership.
- The operator's trusted state is not an OS isolation boundary against malicious same-user code.
  Existing laptop-only verifier execution assumptions remain. VM/shared-host runs still require
  verifier isolation.
- Worker PID reuse may delay recovery by conservatively keeping a slot occupied. It does not
  authorize killing an unrelated process. Missing ownership for a legacy running row requires
  explicit cleanup confirmation; migration does not invent ownership proofs.
- If the supervisor itself dies before producing a valid cleanup proof, recovery retains the
  slot rather than guessing from a numeric PID. No automatic unsafe fallback is used.
- Resume remains off until a separately approved live run confirms its sandbox. No live Q3 or
  resume validation is approved by this Q2 budget.

## Q2 procedure after merge and manual usage gate

1. Record Business and Personal usage, both short-window and weekly values, with UTC time. Confirm
   Omarion's review of the changed verifier/checker, or an explicit user waiver of that gate.
2. Check clean main, CLI login/version, prepared worker interpreter, and an empty claimable/running
   queue. Inspect task metadata only; do not search truth files. Select unused seeds from actual
   queue history. Keep API-key environment overrides absent.
3. Set `PILOT_RESUME_ENABLED=0` and `PILOT_MAX_ATTEMPTS=1`. The latter bounds each qualification
   task to a single invocation; the normal recovery ceiling remains 2 outside qualification.
   Submit two tasks, then run `pilot run --workers 2` and verify both. Do not submit the next
   pair until the current pass has been assessed.
4. Require both ACCEPTED, overlapping intervals, distinct slots/worktrees/worker pids/Codex pids.
   Export the actual attempts-table rows. Also calculate overlap from receipt timestamps, and
   record wall duration alongside the receipt's monotonic duration to expose laptop-sleep gaps.
   Stop at the first failed pass; no probes or quiet retries. Maximum six real invocations.
5. Write `reports/q2.md` in Q1's format: result, setup/budget, per-run tokens/durations/verdicts,
   attempts evidence, overlap calculations, failures/interventions, manual usage before/after,
   and changes since Q1 including the AGENTS split at f3cd539. Disclose operator usage on the same
   login. Redact default-state and home paths consistently with existing reports.
6. Commit/push the report, stop, and ask the user to record usage for both workspaces again.

# M3 verification, reporting and dashboard implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task, tests first.

**Goal:** Fresh-clone verdict reproduction, qualification metrics and one offline read-only dashboard.

**Architecture:** A fresh-verification wrapper clones the local repository without sharing its object store, pins the selected attempt's branch commit and invokes the independent verifier without changing task status. A shared read-only snapshot gathers queue/attempts, safe receipt/verdict reads, Q1–Q4 records and manual reports. Markdown and escaped static HTML render that snapshot.

**Tech Stack:** Python 3.12 standard library, SQLite, existing jsonschema/pytest/ruff; no packages, servers or model runs.

**Spec:** docs/superpowers/specs/2026-12-12-pilot0-design.md §§5.8, 7–9 and user's M3/dashboard request.

## Global constraints

- Zero real Codex invocations; tests use tests/fakes/fake_codex.py.
- Verifier scope/check rules unchanged; no runner/client imports into verifier.
- Global concurrency ceiling 2. Resume remains off live.
- Branch only: commit and push; never merge to main in this task.
- All generated paths beneath any user's home are redacted; control secrets never enter output.
- Dashboard is one HTML file, inline CSS only, no JS/buttons/forms/CDN/network.

## Review focus

- Missing/malformed/symlinked worker artifacts: show missing evidence and warnings, never execute/follow them.
- Retries/resume/legacy rows: do not attach a later receipt/verdict to an earlier attempt.
- HTML injection and arbitrary home paths (Unix/Windows): escape all evidence and redact throughout.
- Fresh clone mismatch/dirty original: preserve original verdict/task state; pin committed evidence and fail visibly.
- Qualification status: latest explicit manual result or recorded Q4 sequence; never promote fake overlap into live Q2 success.

### Task 1: Fresh-clone verification

Files: pilot/fresh_verify.py; pilot/verify.py optional record=False; pilot/cli.py; tests/test_fresh_verify.py.
Interfaces: verify_fresh(settings, conn, task_id) returns result containing original/fresh verdict, match, commit, elapsed time. SQLite fresh_verifications stores audit rows. CLI verify --fresh-clone conflicts with --checkout.
- [ ] RED: fake accepted/rejected originals reproduce from independent clone; originals remain unchanged; missing original and drift/missing branch fail.
- [ ] Implement local no-hardlink/no-alternate clone, detached commit checkout, disabled hooks, bounded subprocesses/temp cleanup. Compare every verdict field except verified_at. Record matches/mismatches, never overwrite task status.
- [ ] GREEN: targeted tests and CLI exit/output checks; commit.

### Task 2: Read-only snapshot and qualification report

Files: pilot/reporting.py; pilot/cli.py; tests/test_reporting.py.
Interfaces: collect_snapshot(settings) returns task/attempt rows, qualification summaries, warnings and source reports. write_report(settings, ...) writes reports/qualification.md.
- [ ] RED: read-only absent/legacy/current DB; attempt-specific receipts; malformed/symlink artifacts; latest Q1/Q2 and three consecutive Q4 matches; duration/token/overlap/retry metrics; home redaction.
- [ ] Implement bounded no-follow reads, read-only consistent SQLite snapshot, explicit statuses/missing measurements. Include human-intervention annotations and usage notes passed manually to report command, plus original manual report evidence.
- [ ] GREEN: report CLI/default output tests; commit.

### Task 3: Static HTML dashboard

Files: pilot/dashboard.py; pilot/cli.py; tests/test_dashboard.py.
Interfaces: write_dashboard(settings) writes reports/dashboard.html from shared snapshot.
- [ ] RED: fake accepted/rejected/failed/interrupted tasks; summaries/table/detail panels; payload escaping and all home redaction; no active/network elements; unchanged input DB/evidence.
- [ ] Implement semantic HTML with summary cards, horizontally scrollable task table and visible per-task detail sections. Inline CSS only, no external resources or script.
- [ ] GREEN: render snapshot and CLI tests; generate actual local dashboard and qualification report without running/verifying live workers.

### Task 4: Review and delivery

- [ ] Independent requesting-code-review, address findings with regressions.
- [ ] Full pytest and ruff check/format; record output and HTML path; inspect generated artifact.
- [ ] Commit generated report/dashboard (redacted), push feat/pilot0-m3-dashboard; do not merge. Keep Q2 attempt 2 paused.

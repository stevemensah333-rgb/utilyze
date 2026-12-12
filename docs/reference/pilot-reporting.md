# Saved-evidence verification and reporting

These commands do not invoke Codex. Development and E2E tests use fake Codex only.

## Fresh clone (Q4)

```text
pilot verify TASK_ID
pilot verify TASK_ID --fresh-clone
```

The first command creates the original verdict. The second requires an already accepted or
verify-rejected task. It clones the local repository into a temporary directory, without hardlinks
or alternates, pins the latest attempt's run-branch commit, and checks that checkout using the
trusted installed verifier. Worker-provided verifier code is never imported. Git hooks and global
Git configuration are disabled for cloning/checkout. No remote/network clone is performed.

All verdict fields except `verified_at` must match, and the saved original receipt must match
the committed clone receipt. A changed receipt cannot reuse an earlier proof. Neither the original verdict file nor the task
status is overwritten; the clone is removed. An append-only `fresh_verifications` audit table in
the queue database records task/attempt/commit, original/fresh verdicts, elapsed time, match and
error. A mismatch exits 1. A matching ACCEPTED verdict exits 0; a matching REJECTED verdict still
exits 1, preserving `verify`'s acceptance exit convention, while printing `fresh-clone MATCH`.
Missing original evidence/clone failures exit 2. `--checkout` and `--fresh-clone` are exclusive.
Q4 displays PASSED only after three complete consecutive rounds covering every current accepted
or verify-rejected task. Records bind task, attempt, branch, commit and a fingerprint of the current
receipt and semantic verdict. Repeating one task cannot cover other verdicts; changing evidence
invalidates old coverage. Older audit rows without fingerprints do not qualify. A matching rejection
is successful reproduction, not an accepted worker run. No live Q4 claim is made by the fake development tests.

## Qualification report

```text
pilot report
pilot report --human-interventions logistic_fit-0009=0 --usage-note "Business 47% remaining"
```

Writes `reports/qualification.md`. The SQLite connection is read-only and never migrates or
creates a queue. Attempt-specific receipts and verdicts supply model, duration (both receipt
monotonic and wall span), tokens and verdicts. Legacy rows are explicitly labelled; missing or
invalid evidence is unknown, not zero. Resume rows do not borrow a later attempt's receipt.

Q1–Q3 outcomes come from the latest explicit bold `Result: Qn PASSED/NOT PASSED/FAILED` in
`reports/q1.md` through `q4.md`, outside fenced code. Appendix/probe reports are displayed
but cannot override those outcomes; generated qualification output is excluded to avoid recursion.
Q4 uses the recorded clone audit, not manual status claims. Claim overlap and receipt execution overlap are separate.
Recovery-to-retry delay is shown when available; kill-to-detection latency is not invented.

Human-intervention counts are manual task totals, repeated on each attempt row for that task.
Supply these annotations and usage notes again when regenerating; they do not modify the queue.
The original manual reports are included for provenance. Allowance changes include operator usage
on the same login; receipt tokens describe worker runs only.

## Offline dashboard

```text
pilot dashboard
```

Writes `reports/dashboard.html`: one UTF-8 HTML file with inline CSS and internal task links.
Open it directly from disk. No server, scripts, forms, buttons, external fonts, images, CDN or
network requests. A restrictive content-security policy provides an additional guard.

The summary uses current task counts; accepted rate means accepted / all tasks, including queued
or failed tasks. Table rows show every recorded attempt (or legacy task metadata); the latest row
uses current task state and earlier rows use execution outcomes. Detail sections show saved
verdict reasons/checks, receipt fields and changed files. This is historical evidence, not a new
verification. Rendering never executes worker tests or repairs artifacts.

Worker artifacts are size-capped, schema-checked and read without following symlinks. Evidence is
HTML-escaped, and home prefixes (current home, common Unix/Windows homes and home shorthand) are
redacted throughout both outputs. Control tokens are not selected. Output files are replaced
atomically; an existing output symlink is replaced, not followed. A symlinked reports directory
is refused. The only output writes are the requested generated report files.

## Isolation review amendment

Fresh verification now requires a pre-captured immutable baseline and trusted runtime. Ordinary
`pilot verify TASK_ID` prepares the runtime before checking and captures its saved output afterward.
Historical existing verdicts may be imported by the operator using `capture_original`; this capture
phase reads saved original metadata but executes no worker. A fresh phase never reopens that run.
A dirty original cannot replace an archived baseline. `--fresh-clone --attempt N` selects history;
`--attempt` without `--fresh-clone` is rejected. Explicit `--checkout` does not archive another path.

Verifier versions include a SHA-256 source identity for `pilot/verify.py` and the task's `check.py`.
Original baselines are immutable within each version; earlier versions remain archived. After a
source update, re-run ordinary verification on every completed original before starting Q4.
Fresh commands intentionally use the prepared state snapshot without reading the operator's
source checkout. They print its version and a snapshot warning: a MATCH alone does not establish
that the preparation is up to date. Reporting excludes audit versions different from the current
verifier source, so historical snapshot replays cannot qualify a new code version. A missing
baseline for the prepared version fails before cloning; different versions are never compared.

The native-isolated verifier runs from a fingerprinted trusted snapshot inside each clone. It uses
explicit task/attempt identity and supplied truth; it does not query the original queue or load
schemas/checkers from the worker branch. Original checkout/run/state contents are denied by the
macOS policy, including for descendant pytest processes. Runtime libraries and directory metadata
remain readable as required. Unsupported native isolation fails closed. No Linux/Windows isolation
qualification is claimed. Regular non-fresh verification keeps its existing laptop behavior.

Worker pytest runs with cwd set to the copied `runs/<task_id>/`, matching the worker's cwd.
The verifier builds `<python> -m pytest tests -q -p no:cacheprovider` itself; it never executes
worker-provided command strings. Only run files are copied, so dependencies on sibling checkout
modules are not supplied. Native fresh-clone isolation still denies the original files.

Exports scrub the actual key's raw/text, JSON/repr, hex and padded/unpadded base64/base64url forms
in memory, without logging key material. Non-missing key-read failures fail closed. This protects
supported representations, not arbitrary novel obfuscation. Anchored POSIX no-follow reads prevent
parent-directory symlink redirection; unsupported secure readers fail closed.

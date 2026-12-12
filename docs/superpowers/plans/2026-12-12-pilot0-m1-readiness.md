# Pilot 0 M1 readiness check (2026-12-12)

Branch `m1`. Nothing in this check started a real Codex process.

## 1. Tests

```
$ uv run pytest -q
...
338 passed in 139.60s (0:02:19)
```

## 2. Lint and format

```
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
35 files already formatted
```

## 3. Dry-run with real defaults

```
$ ls -d ~/.utilyze-pilot0 2>&1        # before
ls: /Users/stephennyarkomensah/.utilyze-pilot0: No such file or directory
$ env -u PILOT_STATE_DIR -u PILOT_WORKTREE_ROOT -u PILOT_WORKER_VENV -u PILOT_WORKER_PYTHON \
      -u PILOT_CODEX_CMD -u PILOT_REPO_ROOT uv run pilot dry-run --seed 1
{
  "cwd": "/Users/stephennyarkomensah/.utilyze-pilot0-worktrees/logistic_fit-DRYRUN",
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
    "# Fit a logistic growth curve\n\nFollow the rules in AGENTS.md at the repository root. Your task id is `logistic_fit-DRYRUN`.\n\nThe data is a CSV file with columns `t` and `N`, at `runs/logistic_fit-DRYRUN/input/data.csv`. It follows\nN(t) = K / (1 + exp(-r * (t - t0))) plus Gaussian noise. Estimate K, r and t0\nby least squares, with a standard error for each.\n\n1. Write a fitting script in `runs/logistic_fit-DRYRUN/work/`. It reads the CSV and prints the estimates.\n2. Write a pytest test in `runs/logistic_fit-DRYRUN/tests/` that reruns the fit on the same CSV\n   and checks that the estimates are finite and that the fitted curve describes the data.\n3. Run the script with `/Users/stephennyarkomensah/.utilyze-pilot0-worker-venv/bin/python`.\n4. Run the test with `/Users/stephennyarkomensah/.utilyze-pilot0-worker-venv/bin/python -m pytest runs/logistic_fit-DRYRUN/tests -q -p no:cacheprovider`.\n\nWrite only inside `runs/logistic_fit-DRYRUN/`. Report only numbers your script produced.\n\nYour final message must be only the JSON object required by the output schema:\n`task_id`, `status` (`completed` or `blocked`), `estimates` (`K`, `r`, `t0`, each with\n`value` and `stderr`), `script_path`, `test_path` (paths relative to the repository root)\nand `notes`. If you cannot finish, use status `blocked`, set unknown values to null and\nexplain in `notes`.\n"
  ],
  "stdin": "DEVNULL",
  "timeout_s": 1200.0,
  "env_removed": [
    "PILOT_*"
  ]
}
$ ls -d ~/.utilyze-pilot0 2>&1        # after
ls: /Users/stephennyarkomensah/.utilyze-pilot0: No such file or directory
```

Dry-run created no state directory. `git status` in the worktree stayed clean.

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

The parser stores raw events and treats these fields as optional.

## 6. Expected false-rejection rate

Spec section 6: an honest least-squares fit rejected by `check.py`: 0/2000 seeds (scipy `curve_fit`,
1% noise, 5% tolerance). The Q1 report cites this figure. Calibration before the first live run:
an honest fit must pass `check.py` at 5% for seeds 1-200; failures are reported, tolerance is not
changed.

## 7. Live-run gates (all required; M1 stops here)

1. Omarion's sign-off on `pilot/verify.py` and `tasks/logistic_fit/check.py`.
2. A user message containing "live run approved".
3. The user runs `pilot setup-worker-env` (it uses the network).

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
   (unlisted-file walk; result and events must be hashed).

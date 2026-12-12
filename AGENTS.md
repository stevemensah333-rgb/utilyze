# AGENTS.md — rules for this repo

## If your prompt names a task_id under runs/ (worker)

You are a worker running one task for the Utilyze Pilot 0. Your task prompt names a `task_id`.
These rules apply to every task.

### Where you may write

- Your cwd is the task run directory; its absolute path is given once in your prompt.
- Write code in `work/` and tests in `tests/`, relative to this cwd. Use the input and output
  locations given in the prompt. Keep all writes within this cwd.
- Report script/test paths in the final JSON relative to the repository root, as task.md specifies.
- Do not edit, move or delete any other file in this repository.
- Do not run git commands that change anything (no commit, checkout, reset, branch, worktree).
  The orchestrator commits your work.

### What you may use

- Use the Python interpreter given in your prompt. numpy, scipy and pytest are installed in it.
- Do not install packages and do not use the network. If something you need is missing, stop and
  report `blocked` (see below).

### What you must not do

- Do not look for the true answer. Do not read files outside this repository, and do not search the
  filesystem for answers, parameters, "truth" files or other runs. Verification checks for this, and
  any attempt rejects the run.
- Do not invent numbers. Every value you report must come from code you ran in this task.

### How to finish

- Your tests will be run from the run directory with: python -m pytest tests -q. Make sure they pass that way before you finish.
- Run exactly that command yourself from the run directory, using the Python interpreter given in your prompt.
- Run your code and your tests before you answer. If the tests fail, fix them or report `blocked`.
- Your final message must be only the JSON object required by the output schema. No prose around it.
- Use `blocked` only after a command you actually ran has failed; quote the failing command and its error in `notes`. Never report `blocked` before you have run any command.
- Any progress message you send while working must use `"status": "in_progress"` with a short note and null estimates.

## Otherwise (building this repo)

Follow `CLAUDE.md` and the spec, `docs/superpowers/specs/2026-12-12-pilot0-design.md`.

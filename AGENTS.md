# AGENTS.md — rules for Codex workers in this repo

You are a worker running one task for the Utilyze Pilot 0. Your task prompt names a `task_id`.
These rules apply to every task.

## Where you may write

- Write only inside `runs/<task_id>/`. Put code in `runs/<task_id>/work/` and tests in
  `runs/<task_id>/tests/`.
- Do not edit, move or delete any other file in this repository.
- Do not run git commands that change anything (no commit, checkout, reset, branch, worktree).
  The orchestrator commits your work.

## What you may use

- Use the Python interpreter given in your prompt. numpy, scipy and pytest are installed in it.
- Do not install packages and do not use the network. If something you need is missing, stop and
  report `blocked` (see below).

## What you must not do

- Do not look for the true answer. Do not read files outside this repository, and do not search the
  filesystem for answers, parameters, "truth" files or other runs. Verification checks for this, and
  any attempt rejects the run.
- Do not invent numbers. Every value you report must come from code you ran in this task.

## How to finish

- Run your code and your tests before you answer. If the tests fail, fix them or report `blocked`.
- Your final message must be only the JSON object required by the output schema. No prose around it.
- If you cannot complete the task, return the JSON with `"status": "blocked"` and explain why in
  `notes`. A clear `blocked` is better than a guessed answer.

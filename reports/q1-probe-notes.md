# Q1 probe notes
- Date: 2026-12-12. Repo main at d53c2db. codex-cli 0.146.1. Account: tech@utilyze.ai via ChatGPT (per Kenny; `codex login status` shows only "Logged in using ChatGPT").
- Usage before probe (read by Stephen): Business 100% left (weekly and short window); Personal 100% left (weekly and short window).
- Live run 1 of 4 (probe, logistic_fit-0001, seed 101), 2026-12-12T13:02:44Z–13:02:54Z: FAILED, codex exit 1 after 8.8 s.
  Error (events.jsonl, `error` and `turn.failed`): HTTP 400 invalid_request_error, "The 'gpt-6.1-sol' model is not supported when using Codex with a ChatGPT account." code model_not_found, subreason model_not_in_accessible_catalog.
  Session id in `thread.started.thread_id` (01a26a59-49ea-7711-85b8-0097f95a1e51). No `turn.completed`, so no token usage. `-m` took effect under --ignore-user-config (the model name appears in the error). Effort not visible. Interpreter not reached.
  stderr: "Reading additional input from stdin..." and a stale models-cache warning (cache refreshed at 13:02:52).
  Model catalog cached after the probe lists 5 models; only gpt-5.6-luna has visibility "list" (efforts low..max, default medium).
- Model pinned to gpt-5.6-luna (main cd7e473) after probe 1.
- Live run 2 of 5 (probe 2, logistic_fit-0002, seed 102), 2026-12-12T13:20:32Z–13:21:58Z: completed in 85.3 s, exit 0; verify ACCEPTED (all 8 checks pass; worker_tests 2 passed).
  Session id: thread.started.thread_id. Usage: turn.completed.usage = input 108700 (cached 88320), output 2391 (reasoning 337), cache_write 0.
  Model/effort not in events or stderr; Codex's session record for the thread shows model gpt-5.6-luna, effort medium, sandbox workspace-write (network off), approval never -> -m and -c took effect under --ignore-user-config.
  Worker ran <home>/.utilyze-pilot0-worker-venv/bin/python inside the sandbox (fit + pytest, exit 0): interpreter outside the worktree is executable.
  Event shapes seen: thread.started, turn.started, item.started/completed (command_execution, file_change), item.completed agent_message (x5, early ones with status "blocked" placeholders), turn.completed. Parser handled all; no fixture change needed.
  stderr: "Reading additional input from stdin..." + stale models-cache warning (same as probe 1).
- Usage after probes 1-2 (read by Stephen, Utilyze account): Business 100% left, Personal 100% left — no visible change at that granularity.

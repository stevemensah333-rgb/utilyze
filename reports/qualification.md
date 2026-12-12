# Pilot 0 qualification report

Generated: 2026-12-12T23:01:41.427Z

Qualification status comes from explicit manual results and fresh-clone audit records. Observed overlaps alone do not qualify Q2. Missing evidence is not a pass.

## Per-test metrics

| Test | Result | Evidence |
| --- | --- | --- |
| Q1 | PASSED | q1.md |
| Q2 | FAILED | q2.md |
| Q3 | NOT RUN | no recorded result |
| Q4 | INCOMPLETE | fresh-clone audit: 0/3 complete rounds covering 15 current verdicts |

Q2 observed attempt interval overlaps (seconds): [{'tasks': ['logistic_fit-0009', 'logistic_fit-0010'], 'seconds': 58.525}, {'tasks': ['logistic_fit-0011', 'logistic_fit-0012'], 'seconds': 53.85}, {'tasks': ['logistic_fit-0013', 'logistic_fit-0014'], 'seconds': 42.226}, {'tasks': ['logistic_fit-0015', 'logistic_fit-0016'], 'seconds': 62.433}]
Q2 observed receipt execution overlaps (seconds): [{'tasks': ['logistic_fit-0009', 'logistic_fit-0010'], 'seconds': 57.644}, {'tasks': ['logistic_fit-0011', 'logistic_fit-0012'], 'seconds': 52.717}, {'tasks': ['logistic_fit-0013', 'logistic_fit-0014'], 'seconds': 41.335}, {'tasks': ['logistic_fit-0015', 'logistic_fit-0016'], 'seconds': 61.724}]
Q3 recovery detection latency: not recorded. Recovery-to-retry delays (seconds): not recorded

Q4 fresh-clone checks: 60

| Task | Attempt | Verifier version | Epoch | Match | Clone commit | Duration s | Error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| logistic_fit-0002 | 1 | 0.1.0 | historical | 1 | 7735f096585c35c09da8006ac9c70d1af587fd0b | 4.506661334002274 | not recorded |
| logistic_fit-0003 | 1 | 0.1.0 | historical | 0 | c7f10827cd44bf7352a8c537de54ac1d581c41ef | 0.8515913330047624 | verdict or committed receipt mismatch |
| logistic_fit-0004 | 1 | 0.1.0 | historical | 1 | 157df25edf6966c4d108573850e7745d754310fe | 2.211206583000603 | not recorded |
| logistic_fit-0005 | 1 | 0.1.0 | historical | 1 | c16eb5a77d63630329cb2bd9b07747061f559f3e | 2.2477277080033673 | not recorded |
| logistic_fit-0006 | 1 | 0.1.0 | historical | 1 | 6ea51b7351330d7cc9fecae49ed54a1d93a7fa77 | 2.342513666008017 | not recorded |
| logistic_fit-0007 | 1 | 0.1.0 | historical | 1 | 34a47dfa92dab3a9d0000320699847f5483411bb | 2.2419964159926167 | not recorded |
| logistic_fit-0008 | 1 | 0.1.0 | historical | 1 | ce447337129dfacc6a91c421c1ffbfa7e5c7b455 | 2.3102861249935813 | not recorded |
| logistic_fit-0009 | 1 | 0.1.0 | historical | 1 | 72fdb0ac15ffc3e7565c56dfce35b62cdb420c48 | 0.9465720000007423 | not recorded |
| logistic_fit-0010 | 1 | 0.1.0 | historical | 1 | 4c56d29a71735a7f3e7fe96d7e9f10f586249c1c | 2.237871624995023 | not recorded |
| logistic_fit-0002 | 1 | 0.1.0 | historical | 1 | 7735f096585c35c09da8006ac9c70d1af587fd0b | 3.218930540999281 | not recorded |
| logistic_fit-0003 | 1 | 0.1.0 | historical | 0 | c7f10827cd44bf7352a8c537de54ac1d581c41ef | 0.9717172079981538 | verdict or committed receipt mismatch |
| logistic_fit-0004 | 1 | 0.1.0 | historical | 1 | 157df25edf6966c4d108573850e7745d754310fe | 2.197249208998983 | not recorded |
| logistic_fit-0005 | 1 | 0.1.0 | historical | 1 | c16eb5a77d63630329cb2bd9b07747061f559f3e | 2.277667125003063 | not recorded |
| logistic_fit-0006 | 1 | 0.1.0 | historical | 1 | 6ea51b7351330d7cc9fecae49ed54a1d93a7fa77 | 2.2472803340060636 | not recorded |
| logistic_fit-0007 | 1 | 0.1.0 | historical | 1 | 34a47dfa92dab3a9d0000320699847f5483411bb | 2.3288695410010405 | not recorded |
| logistic_fit-0008 | 1 | 0.1.0 | historical | 1 | ce447337129dfacc6a91c421c1ffbfa7e5c7b455 | 2.236737749990425 | not recorded |
| logistic_fit-0009 | 1 | 0.1.0 | historical | 1 | 72fdb0ac15ffc3e7565c56dfce35b62cdb420c48 | 0.928028958995128 | not recorded |
| logistic_fit-0010 | 1 | 0.1.0 | historical | 1 | 4c56d29a71735a7f3e7fe96d7e9f10f586249c1c | 2.1978451250033686 | not recorded |
| logistic_fit-0002 | 1 | 0.1.0 | historical | 1 | 7735f096585c35c09da8006ac9c70d1af587fd0b | 3.2826057499914896 | not recorded |
| logistic_fit-0003 | 1 | 0.1.0 | historical | 0 | c7f10827cd44bf7352a8c537de54ac1d581c41ef | 0.8393030419974821 | verdict or committed receipt mismatch |
| logistic_fit-0004 | 1 | 0.1.0 | historical | 1 | 157df25edf6966c4d108573850e7745d754310fe | 2.127999999996973 | not recorded |
| logistic_fit-0005 | 1 | 0.1.0 | historical | 1 | c16eb5a77d63630329cb2bd9b07747061f559f3e | 2.1837072920025093 | not recorded |
| logistic_fit-0006 | 1 | 0.1.0 | historical | 1 | 6ea51b7351330d7cc9fecae49ed54a1d93a7fa77 | 2.206711125007132 | not recorded |
| logistic_fit-0007 | 1 | 0.1.0 | historical | 1 | 34a47dfa92dab3a9d0000320699847f5483411bb | 2.1157921249978244 | not recorded |
| logistic_fit-0008 | 1 | 0.1.0 | historical | 1 | ce447337129dfacc6a91c421c1ffbfa7e5c7b455 | 2.1743975419958588 | not recorded |
| logistic_fit-0009 | 1 | 0.1.0 | historical | 1 | 72fdb0ac15ffc3e7565c56dfce35b62cdb420c48 | 0.9571196249889908 | not recorded |
| logistic_fit-0010 | 1 | 0.1.0 | historical | 1 | 4c56d29a71735a7f3e7fe96d7e9f10f586249c1c | 2.1422849999944447 | not recorded |
| logistic_fit-0002 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 7735f096585c35c09da8006ac9c70d1af587fd0b | 4.030586249995395 | not recorded |
| logistic_fit-0003 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | c7f10827cd44bf7352a8c537de54ac1d581c41ef | 1.273863167007221 | not recorded |
| logistic_fit-0004 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 157df25edf6966c4d108573850e7745d754310fe | 2.412230832997011 | not recorded |
| logistic_fit-0005 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | c16eb5a77d63630329cb2bd9b07747061f559f3e | 2.420409166996251 | not recorded |
| logistic_fit-0006 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 6ea51b7351330d7cc9fecae49ed54a1d93a7fa77 | 2.4860133749898523 | not recorded |
| logistic_fit-0007 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 34a47dfa92dab3a9d0000320699847f5483411bb | 2.5047118329966906 | not recorded |
| logistic_fit-0008 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | ce447337129dfacc6a91c421c1ffbfa7e5c7b455 | 2.4182869999931427 | not recorded |
| logistic_fit-0009 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 72fdb0ac15ffc3e7565c56dfce35b62cdb420c48 | 1.1750830409873743 | not recorded |
| logistic_fit-0010 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 4c56d29a71735a7f3e7fe96d7e9f10f586249c1c | 2.38542991700524 | not recorded |
| logistic_fit-0002 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 7735f096585c35c09da8006ac9c70d1af587fd0b | 3.41573924999102 | not recorded |
| logistic_fit-0003 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | c7f10827cd44bf7352a8c537de54ac1d581c41ef | 1.2148474579880713 | not recorded |
| logistic_fit-0004 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 157df25edf6966c4d108573850e7745d754310fe | 2.500478417001432 | not recorded |
| logistic_fit-0005 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | c16eb5a77d63630329cb2bd9b07747061f559f3e | 2.6845944999950007 | not recorded |
| logistic_fit-0006 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 6ea51b7351330d7cc9fecae49ed54a1d93a7fa77 | 2.463171750001493 | not recorded |
| logistic_fit-0007 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 34a47dfa92dab3a9d0000320699847f5483411bb | 2.5097837499924935 | not recorded |
| logistic_fit-0008 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | ce447337129dfacc6a91c421c1ffbfa7e5c7b455 | 2.4001822079881094 | not recorded |
| logistic_fit-0009 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 72fdb0ac15ffc3e7565c56dfce35b62cdb420c48 | 1.1879117919888813 | not recorded |
| logistic_fit-0010 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 4c56d29a71735a7f3e7fe96d7e9f10f586249c1c | 2.4162139159889193 | not recorded |
| logistic_fit-0002 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 7735f096585c35c09da8006ac9c70d1af587fd0b | 3.394664040999487 | not recorded |
| logistic_fit-0003 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | c7f10827cd44bf7352a8c537de54ac1d581c41ef | 1.2722937079961412 | not recorded |
| logistic_fit-0004 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 157df25edf6966c4d108573850e7745d754310fe | 2.457626666990109 | not recorded |
| logistic_fit-0005 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | c16eb5a77d63630329cb2bd9b07747061f559f3e | 2.397388208002667 | not recorded |
| logistic_fit-0006 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 6ea51b7351330d7cc9fecae49ed54a1d93a7fa77 | 2.5181286669976544 | not recorded |
| logistic_fit-0007 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 34a47dfa92dab3a9d0000320699847f5483411bb | 2.6922180830006255 | not recorded |
| logistic_fit-0008 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | ce447337129dfacc6a91c421c1ffbfa7e5c7b455 | 2.400840459013125 | not recorded |
| logistic_fit-0009 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 72fdb0ac15ffc3e7565c56dfce35b62cdb420c48 | 1.2251085829921067 | not recorded |
| logistic_fit-0010 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 4c56d29a71735a7f3e7fe96d7e9f10f586249c1c | 2.408495583003969 | not recorded |
| logistic_fit-0011 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 23dfd1e147fbef21ce4af11c1b86a13413a9df79 | 1.9398433750029653 | not recorded |
| logistic_fit-0012 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 39f6ee8e6544f7dc193aae2c2a46da16e5364e87 | 2.7606078749959124 | not recorded |
| logistic_fit-0011 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 23dfd1e147fbef21ce4af11c1b86a13413a9df79 | 1.3800163329869974 | not recorded |
| logistic_fit-0012 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 39f6ee8e6544f7dc193aae2c2a46da16e5364e87 | 2.506403166000382 | not recorded |
| logistic_fit-0011 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 23dfd1e147fbef21ce4af11c1b86a13413a9df79 | 1.3623505829891656 | not recorded |
| logistic_fit-0012 | 1 | 0.1.0+7f4891a8bca6671a | current | 1 | 39f6ee8e6544f7dc193aae2c2a46da16e5364e87 | 2.5818242090026615 | not recorded |

## Per-run metrics

| Task | Attempt | Slot | Status | Verdict | Duration s | Wall s | Input tokens | Output tokens | Model | Human interventions (task total, manual) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| logistic_fit-0001 | 1 | not recorded | failed | not recorded | 8.84738320800534 | 8.848 | not recorded | not recorded | gpt-6.1-sol | not recorded |
| logistic_fit-0002 | 1 | not recorded | accepted | ACCEPTED | 85.31342412499362 | 85.311 | 108700 | 2391 | gpt-5.6-luna | not recorded |
| logistic_fit-0003 | 1 | not recorded | verify_rejected | REJECTED | 15.05060008300643 | 15.05 | 16623 | 285 | gpt-5.6-luna | 0 |
| logistic_fit-0004 | 1 | not recorded | accepted | ACCEPTED | 83.97182208299637 | 83.97 | 126622 | 3588 | gpt-5.6-luna | 0 |
| logistic_fit-0005 | 1 | not recorded | accepted | ACCEPTED | 87.88717829200323 | 87.892 | 157521 | 3674 | gpt-5.6-luna | 0 |
| logistic_fit-0006 | 1 | not recorded | accepted | ACCEPTED | 52.01527733399416 | 52.015 | 88819 | 1853 | gpt-5.6-luna | 0 |
| logistic_fit-0007 | 1 | not recorded | accepted | ACCEPTED | 353.9005705830059 | 593.737 | 76429 | 1820 | gpt-5.6-luna | 0 |
| logistic_fit-0008 | 1 | not recorded | accepted | ACCEPTED | 56.28470358300547 | 56.284 | 108026 | 2012 | gpt-5.6-luna | 0 |
| logistic_fit-0009 | 1 | 1 | verify_rejected | REJECTED | 91.30895587499253 | 91.307 | 193588 | 3820 | gpt-5.6-luna | 0 |
| logistic_fit-0010 | 1 | 2 | accepted | ACCEPTED | 57.64669391600182 | 57.646 | 97545 | 2135 | gpt-5.6-luna | 0 |
| logistic_fit-0011 | 1 | 1 | verify_rejected | REJECTED | 59.86287224999978 | 59.861 | 89958 | 2239 | gpt-5.6-luna | 0 |
| logistic_fit-0012 | 1 | 2 | accepted | ACCEPTED | 52.71944558400719 | 52.719 | 96640 | 2014 | gpt-5.6-luna | 0 |
| logistic_fit-0013 | 1 | 1 | accepted | ACCEPTED | 41.336213624992524 | 41.335 | 62954 | 1424 | gpt-5.6-luna | 0 |
| logistic_fit-0014 | 1 | 2 | accepted | ACCEPTED | 51.622612750012195 | 51.621 | 96435 | 1884 | gpt-5.6-luna | 0 |
| logistic_fit-0015 | 1 | 1 | verify_rejected | REJECTED | 61.726026832999196 | 61.725 | 105841 | 2432 | gpt-5.6-luna | 0 |
| logistic_fit-0016 | 1 | 2 | verify_rejected | REJECTED | 62.006645207991824 | 62.006 | 121630 | 2543 | gpt-5.6-luna | 0 |

Accepted rate (accepted / all tasks): 0.625

## Usage and manual evidence

Dashboard allowance changes include operator usage on the same login; receipt token counts cover workers only.
## Accepted rate before and after the fixes

All real submitted tasks are counted once using their latest queue status, including probe 0001 (unsupported model) and probe 0002 (accepted). Presence of each fix is established from receipt base_commit ancestry with local Git, not from re-verification dates. No fake runs. These small, differently seeded cohorts are descriptive comparisons, not causal estimates.

| Fix | Before accepted / tasks | After accepted / tasks |
| --- | --- | --- |
| in_progress schema (0982f29) | 3/5 (60.0%) | 7/11 (63.6%) |
| runs/<task_id>/ cwd (4cb7bf3; local wording 6c4bcd3) | 7/10 (70.0%) | 3/6 (50.0%) |
| Unbounded reference-fit prompt (670cf5e) | 8/12 (66.7%) | 2/4 (50.0%) |

Non-overlapping epochs:

| Epoch | Tasks | Accepted / tasks |
| --- | --- | --- |
| Before both original fixes | logistic_fit-0001, logistic_fit-0002, logistic_fit-0003, logistic_fit-0004, logistic_fit-0005 | 3/5 (60.0%) |
| After schema, before cwd | logistic_fit-0006, logistic_fit-0007, logistic_fit-0008, logistic_fit-0009, logistic_fit-0010 | 4/5 (80.0%) |
| After cwd, before prescribed reference fit | logistic_fit-0011, logistic_fit-0012 | 1/2 (50.0%) |
| After prescribed reference fit | logistic_fit-0013, logistic_fit-0014, logistic_fit-0015, logistic_fit-0016 | 2/4 (50.0%) |

The pre-schema Q1 qualification-only cohort was 2/3 accepted; the table keeps probes to match the all-task dashboard denominator. After the new reference-fit prompt, all four new tasks passed numerical estimates and scope checks, but 0015/0016 failed verifier pytest collection due to `from work.fit` imports depending on the worker cwd. Q2 attempt 3 therefore failed on pass 2 and stopped at 4/6 live invocations. Q3 did not run; 0/15 live Q3 invocations used.

## Manual usage and qualification scope

Business weekly was 82% remaining before this request (user-provided). No post-request reading is invented. Short-window values and reset times are unavailable. Operator activity shares the usage pool with the workers; receipt tokens cover worker invocations. No rate/usage-limit error was observed during this campaign.

Q4 supplement for 0011/0012 matched all six full verdict comparisons from new clones without Codex. Earlier Q4 campaign results remain preserved in reports/q4.md. New Q2 tasks 0013–0016 have not had clone rounds, so current all-task Q4 coverage remains INCOMPLETE. No live Q3 is qualified by the fake-only script rehearsal.


### q1-probe-notes.md

````text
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

````

### q1.md

````text
# Q1 report: single unattended worker (Pilot 0, M1)

**Result: Q1 NOT PASSED.** The three consecutive qualification runs were REJECTED, ACCEPTED, ACCEPTED.
Q1 needs 3 consecutive ACCEPTED runs with no human input, so it fails. The pipeline worked as designed:
every run was recorded, receipted and judged by the verifier without intervention. The failure is a
worker decision (see "Failures").

Date: 2026-12-12. Host: macOS laptop (Pilot 0 laptop run). Repo `main` at `cd7e473` for runs 2-5.

## Setup

| Item | Value |
| --- | --- |
| Codex version | codex-cli 0.146.1 |
| Account | tech@utilyze.ai via ChatGPT (Utilyze account; `codex login status`: "Logged in using ChatGPT") |
| Model | gpt-5.6-luna (pinned after probe 1; confirmed in Codex's session record) |
| Reasoning effort | medium (passed as `-c model_reasoning_effort="medium"`; confirmed in Codex's session record) |
| Sandbox | workspace-write, network off, approval never (from Codex's session record) |
| Tolerance | 5% relative, K, r and t0 (`config.tolerance` = 0.05) |
| Expected false-rejection rate (spec §6) | 0/2000 seeds for an honest least-squares fit at 1% noise |
| Worker interpreter | `<home>/.utilyze-pilot0-worker-venv/bin/python` (Python 3.12.13, numpy 2.5.5, scipy 1.18.1, pytest 9.2.0) |
| Live-run budget | 5 approved (2 probes + 3 Q1); 5 used |

## Q1 qualification runs (consecutive, unattended)

| task_id | seed | duration_s | input tokens (cached) | output tokens | verdict | reasons | attempts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| logistic_fit-0003 | 103 | 15.1 | 16,623 (10,496) | 285 | REJECTED | result_status: status is blocked; estimates: K, r, t0 missing or not a number | 1 |
| logistic_fit-0004 | 104 | 84.0 | 126,622 (107,136) | 3,588 | ACCEPTED | — | 1 |
| logistic_fit-0005 | 105 | 87.9 | 157,521 (137,984) | 3,674 | ACCEPTED | — | 1 |

Runs started 2026-12-12T13:33:23Z and ended 13:36:36Z, one after another (`submit`, `run --once`,
`verify` per seed). Human interventions during the 3 runs: none.

## Probes (not counted toward Q1)

| task_id | seed | duration_s | input tokens (cached) | output tokens | outcome | notes |
| --- | --- | --- | --- | --- | --- | --- |
| logistic_fit-0001 | 101 | 8.8 | not reported | not reported | failed (codex exit 1) | HTTP 400 model_not_found: "The 'gpt-6.1-sol' model is not supported when using Codex with a ChatGPT account." Fixed by pinning gpt-5.6-luna (commit cd7e473). |
| logistic_fit-0002 | 102 | 85.3 | 108,700 (88,320) | 2,391 | ACCEPTED | All 8 checks passed; worker tests 2 passed. |

## Failures

1. **Probe 1 (environment).** The pinned model was not in this account's Codex catalog. Recorded as a
   real-events fixture (`tests/fixtures/real_events/probe1_model_not_found.jsonl`), with a fake mode
   `model_error`, and the queue reason now carries the Codex error message.
2. **Q1 run 1, logistic_fit-0003 (worker gave up).** The worker ran no commands. Its first and final
   message was the result JSON with `status: blocked` and the note "I could not complete the fit
   because the execution window expired before I could inspect the CSV…". Nothing expired: the run
   lasted 15.1 s of a 20-minute timeout. Codex's session record for the thread shows one reasoning
   step, no tool calls, no failed commands and no timeout. Probe 2 began the same way (four
   placeholder `blocked` messages before it started work), so the model tends to emit a `blocked`
   placeholder early under `--output-schema`; in this run it ended the turn there. The verifier
   rejected it correctly (blocked status, no estimates).

## Usage readings (manual, Codex usage view)

- Before probe 1: Business 100% left (weekly and short window); Personal 100% left (weekly and short window).
- After probes 1-2: Business 100% left; Personal 100% left (no visible change at that granularity).
- After Q1 runs: not yet read.

## What the probes confirmed (spec §5.7 "not yet verified")

- Session id is in `thread.started.thread_id` (UUID format).
- Token usage is in the last `turn.completed.usage` (`input_tokens`, `cached_input_tokens`,
  `cache_write_input_tokens`, `output_tokens`, `reasoning_output_tokens`).
- `-m` and `-c model_reasoning_effort=...` take effect under `--ignore-user-config` (model in the
  error text of probe 1; model and effort in Codex's session record for probe 2).
- The sandboxed worker can execute an interpreter outside the worktree (probe 2 ran fit and pytest
  with the worker venv's Python).
- `--output-schema` accepts the result schema as written (`$schema`, `title` included).
- Event shapes seen: thread.started, turn.started, item.started/item.completed (command_execution,
  file_change, agent_message, error), top-level error, turn.failed, turn.completed.
- Still unverified: the default sandbox when none is given, and anything about resume.

## Next step (needs approval)

Q1 must be re-run from scratch: 3 new consecutive runs. Before that, the likely fix is in the task
prompt (`tasks/logistic_fit/task.md`), not the pipeline: tell the worker that its only message is the
final JSON, sent after it has run both commands, and that `blocked` is allowed only after a command it
ran has failed, quoting that failure in `notes`. Options are listed in the session report.

## Fixed per-task overhead (observed in Codex's session records)

Even with `--ignore-user-config`, Codex adds about 18.5k characters of its own developer instructions
(sandbox and permission rules) and a "recommended plugins" message (Dropbox and others) to every run.
We cannot turn these off with the flags in `docs/reference/codex-help.txt`, so they are a fixed
input-token overhead per task, included in every run's input-token count above and below.

---

# Q1 attempt 2

**Change since attempt 1 (commits 0982f29 and ca56e8f, `main` at ca56e8f):**
- Finding from attempt 1: Codex applies `--output-schema` to every assistant message, including
  progress commentary. With status limited to `completed | blocked`, every progress update said
  `blocked`; in run logistic_fit-0003 the first progress note became the final answer.
- `tasks/logistic_fit/result.schema.json`: status is now `completed | blocked | in_progress`. Only
  `completed` with real numbers can be ACCEPTED; the verdict rules are unchanged.
- `AGENTS.md` and `task.md`: progress messages use `in_progress`; `blocked` only after a command the
  worker actually ran has failed, quoting it; the final message is the result JSON with `completed`.
- Verifier diagnostic (no gate change): for a non-completed result, the `result_status` detail records
  how many commands the worker ran ("commands run: 0 (gave up without trying)").
- Spec §5.4: every task that uses `--output-schema` must include an `in_progress` status.

Budget: 3 live runs (no probe). Stop at the first run that is not ACCEPTED.

## Q1 attempt 2 runs (consecutive, unattended)

| task_id | seed | duration_s | input tokens (cached) | output tokens | verdict | reasons | attempts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| logistic_fit-0006 | 106 | 52.0 | 88,819 (51,968) | 1,853 | ACCEPTED | — | 1 |
| logistic_fit-0007 | 107 | 353.9 (wall clock 593.7, see below) | 76,429 (56,960) | 1,820 | ACCEPTED | — | 1 |
| logistic_fit-0008 | 108 | 56.3 | 108,026 (88,064) | 2,012 | ACCEPTED | — | 1 |

Runs started 2026-12-12T14:12:05Z and ended 14:23:55Z, one after another (`submit`, `run --once`,
`verify` per seed, from `main` at 002e3c0). Human interventions during the 3 runs: none. Every check
passed in every verdict; worker tests: 1 passed in each run.

**Result: Q1 PASSED on attempt 2** (3 consecutive ACCEPTED runs, no human input).

Observations:
- The fix worked as intended. In all 3 runs the progress messages used `in_progress` (2 per run) and
  the final message used `completed`; the workers ran 3–4 commands each, all with exit code 0.
- Run 0006 did not run its fit script directly; its pytest test reran the fit (the verifier also
  reruns the worker's tests and checks the estimates against the truth, so this is still verified).
- Run 0007: `duration_s` (353.9 s, from a monotonic clock) is shorter than its wall-clock span
  (started_at 14:13:00.8Z to finished_at 14:22:54.6Z = 593.7 s). Runs 0006 and 0008 match exactly.
  The likely cause is the laptop sleeping during the run: on macOS the monotonic clock does not advance
  during system sleep. The event sequence was normal. Follow-up for the M3 report: record both clocks,
  or derive duration from the wall-clock timestamps.

## Live-run tally (this session)

8 real `codex exec` runs, all approved: 2 probes (1 failed on the model, 1 ACCEPTED), Q1 attempt 1
(3 runs: REJECTED, ACCEPTED, ACCEPTED), Q1 attempt 2 (3 runs: ACCEPTED, ACCEPTED, ACCEPTED).

Usage readings after the Q1 runs: to be added from Stephen's dashboard numbers.

````

### q2.md

````text
# Q2 attempt 1: two parallel workers (Pilot 0, M2)

**Result: Q2 NOT PASSED.** Pass 1 was REJECTED / ACCEPTED. Both workers ran concurrently in separate slots and worktrees, but a pass requires both ACCEPTED. Stopped after that first failed pass: 2 of at most 6 approved real runs used; passes 2 and 3 were not submitted.

Date: 2026-12-12. Host: macOS laptop. Both receipts name base commit `0ab18501f7f4f65bf3fa0bc6fbd58c967f8b0329` on `main`.

## Setup

| Item | Value |
| --- | --- |
| Codex version | codex-cli 0.146.1 |
| Account | tech@utilyze.ai, ChatGPT login; Business in use. No switch to Personal performed. |
| Model / reasoning effort | gpt-5.6-luna / medium, recorded in both receipts |
| Sandbox / stdin | workspace-write / DEVNULL; unchanged documented Codex flags |
| Tolerance | 5% relative for K, r and t0 |
| Worker interpreter | `<home>/.utilyze-pilot0-worker-venv/bin/python`; Python 3.12.13, numpy 2.5.5, scipy 1.18.1, pytest 9.2.0 |
| Parallelism | `pilot run --workers 2`; global ceiling 2 |
| Resume / attempts | `PILOT_RESUME_ENABLED=0`, `PILOT_MAX_ATTEMPTS=1`; no automatic retry or resume |
| Live-run budget | Q2 only, at most 6 real invocations in 3 passes of 2; stop first failed pass. Used 2, unused 4. No probes or live Q3. |
| Pre-live review gate | User explicitly waived Omarion review before these runs. This is not evidence that Omarion reviewed the current verifier. |

## Q2 qualification runs (unattended)

| pass | task_id | seed | duration_s (monotonic / wall) | input tokens (cached) | output tokens | verdict | reasons | attempts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | logistic_fit-0009 | 109 | 91.309 / 91.307 | 193,588 (171,904) | 3,820 | REJECTED | changed_files_scope: outside runs/logistic_fit-0009/: tests/test_fit_logistic.py; changed_files_scope: outside runs/logistic_fit-0009/: work/fit_logistic.py | 1 |
| 1 | logistic_fit-0010 | 110 | 57.647 / 57.646 | 97,545 (78,976) | 2,135 | ACCEPTED | — | 1 |

Wall durations come from receipt UTC timestamps; monotonic values are retained separately to expose any laptop-sleep gap. The two clocks agree to 0.002 seconds here. Cached input is included in input tokens, not an additional count.

| task_id | receipt started_at (UTC) | receipt finished_at (UTC) | reasoning output tokens | cache-write input tokens |
| --- | --- | --- | --- | --- |
| logistic_fit-0009 | 2026-12-12T17:08:35.079Z | 2026-12-12T17:10:06.386Z | 383 | 0 |
| logistic_fit-0010 | 2026-12-12T17:08:35.077Z | 2026-12-12T17:09:32.723Z | 328 | 0 |

Total receipt usage: 291,133 input tokens, including 250,880 cached; 5,955 output tokens. Reasoning counts are reported separately as supplied by Codex, without assuming an additive relationship.

## Attempt-table evidence and overlap

The following rows were read from the SQLite `runs` attempts table after both verifier commands. `worktree` is stored as a relative name; its full location is `<worktree_root>/<worktree>`, outside the main checkout. No control secrets are included.

| task_id | attempt / mode | slot | worker PID | Codex PID | supervisor PID | worktree | branch |
| --- | --- | --- | --- | --- | --- | --- | --- |
| logistic_fit-0009 | 1 / fresh | 1 | 89484 | 89517 | 89515 | logistic_fit-0009 | run/logistic_fit-0009 |
| logistic_fit-0010 | 1 / fresh | 2 | 89485 | 89516 | 89514 | logistic_fit-0010 | run/logistic_fit-0010 |

| task_id | claimed_at (UTC) | finished_at (UTC) | outcome | control_stopped |
| --- | --- | --- | --- | --- |
| logistic_fit-0009 | 2026-12-12T17:08:34.385Z | 2026-12-12T17:10:06.577Z | completed | 1 |
| logistic_fit-0010 | 2026-12-12T17:08:34.389Z | 2026-12-12T17:09:32.914Z | completed | 1 |

Attempt overlap: **58.525 s**. Receipt execution overlap: **57.644 s**. Each is `min(finished_at) - max(started_at/claimed_at)`. Both are positive. Slots, worker PIDs, Codex PIDs, supervisors, branches and worktrees are distinct. Both ownership records confirm stopped; both task rows released slot and PID. `outcome=completed` records execution completion, not acceptance; verifier verdicts remain REJECTED and ACCEPTED.

## Commands and verdict evidence

Every command below ran with resume disabled and maximum attempts 1. Both seeds were unused in queue history (101–108 were already used).

```text
$ uv run pilot submit --goal G1 --type logistic_fit --seed 109
logistic_fit-0009 admitted
$ uv run pilot submit --goal G1 --type logistic_fit --seed 110
logistic_fit-0010 admitted
$ uv run pilot run --workers 2
[worker 89485] logistic_fit-0010 completed
[worker 89485] no claimable tasks; exiting
[worker 89484] logistic_fit-0009 completed
[worker 89484] no claimable tasks; exiting
$ uv run pilot verify logistic_fit-0009
logistic_fit-0009 REJECTED
  changed_files_scope: outside runs/logistic_fit-0009/: tests/test_fit_logistic.py
  changed_files_scope: outside runs/logistic_fit-0009/: work/fit_logistic.py
$ uv run pilot verify logistic_fit-0010
logistic_fit-0010 ACCEPTED
```

Submissions and the worker command exited 0. Verification exited 1 for 0009 and 0 for 0010. Verifier timestamps: 17:10:06.755Z and 17:10:08.220Z. No subsequent live invocation occurred.

## Failures and interventions

1. **Worker scope violation, 0009.** The `item_4` file-change event records creation of `tests/test_fit_logistic.py` and `work/fit_logistic.py` at the worktree root. Later `item_8` created copies under the permitted `runs/logistic_fit-0009/` directory, but the root files remained in `receipt.changed_files`. The verifier rejected those two outside-scope paths. The estimates were within tolerance; verifier worker-tests were deliberately skipped because scope failed. This is a recorded worker mistake, not a reason to waive the scope check.
2. **0010 accepted.** All eight verifier checks passed, including rerunning its worker tests (`pytest exit 0: 1 passed`).
3. Human input during the two worker runs: none. No code/prompt edits, retries, probes, repaired worktrees or acceptance overrides were made. The supervisor cleaned up both instances and released both slots.
4. Report collection initially interpreted relative worktree names against the main checkout and found no receipts. The collector was corrected to join the configured worktree root, then read the existing receipts and verdicts. No worker or verifier was rerun for this correction.

## Usage readings (manual)

- Before Q2, user reported: **Business 60% left; Personal untouched**, intended for use after Business exhaustion. The user did not specify whether 60% was weekly or short-window, did not provide a measurement timestamp, and gave no numeric Personal value. Operator recorded this statement at 2026-12-12T17:08:37Z, just after launch; the statement itself was received before launch.
- After Q2 attempt 1, user reported **Business 58% left**. Usage window and measurement time were not specified; Personal was not reported again. This is 2 percentage points below the earlier 60% reading if both refer to the same window. It includes operator activity and cannot be attributed solely to the two workers.
- The operator uses the same login and usage pool as the workers. Dashboard changes include operator activity; receipt tokens above describe worker runs only.

## Changes since Q1

- **AGENTS.md split, `f3cd539`:** labelled worker rules under “If your prompt names a task_id under runs/ (worker)” and builder guidance under “Otherwise (building this repo)”. The worker rules themselves were unchanged. Both live runs used this split; the scope failure means the split has not qualified Q2.
- M2 added transactional two-slot claims, subprocess workers, attempt history, bounded retry/recovery and verifier selection of the latest attempt. Recovery never accepts a task without verification.
- Safety fixes through `0ab1850` added authenticated process ownership persisted before activation, lifetime-bound cleanup and signed completion proofs, fail-closed slot retention, collision-free `.aN` retry names, and waiting for already-started children after partial startup failure. Windows/Linux native containment is not qualified by these macOS runs.
- Q2 explicitly bounded attempts to 1 and left resume off to enforce the six-invocation budget. There was no Q3 or resume qualification.
- Pre-live merged-tree verification: `uv run pytest -q` reported `501 passed in 282.37s (0:04:42)`; `uv run ruff check . && uv run ruff format --check .` reported `All checks passed!` and `49 files already formatted`. Fake Q2/Q3 evidence remains in the M2 readiness/safety documents; fake success does not change this live Q2 failure.

## Next step

Q2 is stopped. Obtain post-run Business and Personal usage readings. Any investigation, change or new live qualification campaign requires a new instruction; the unused four runs were not spent after the failed pass.

---

## Attempt 1 diagnosis and attempt 2 preparation

No live runs were used for diagnosis. Paths below are relative to the saved worktree
`<worktree_root>/logistic_fit-0009/`, not the main checkout.

| Out-of-scope file | Creation in saved events.jsonl | Time evidence |
| --- | --- | --- |
| `tests/test_fit_logistic.py` | lines 9–10: `item_4`, `file_change`, `kind=add`, completed | Within 2026-12-12T17:08:35.079Z–17:10:06.386Z; before `item_5` |
| `work/fit_logistic.py` | same event | same bound and ordering |

The creating action was a file-edit tool action, not a recorded shell command. JSONL
contains no per-event timestamps or invocation text. The receipt alone bounds creation to
17:08:35.079Z–17:10:06.386Z. The saved Codex rollout for thread
`01a26b3a-5b9c-7df1-b641-37264d862d0e` supplies more precise evidence:

- Rollout line 22: `functions.exec` at **2026-12-12T17:09:13.652Z**, invoking
  `tools.apply_patch(patch)` with the absolute targets below. Line 24 records its successful
  result at **17:09:14.119Z**. Thus both files were created during that call interval; the
  exact per-file write instant is not recorded.
- The creating patch (source bodies omitted) was:

```text
*** Begin Patch
*** Add File: <worktree_root>/logistic_fit-0009/work/fit_logistic.py
*** Add File: <worktree_root>/logistic_fit-0009/tests/test_fit_logistic.py
*** End Patch
```

The first subsequent shell command (`item_5`, JSONL lines 11–12) tried to run
`<worker_python> runs/logistic_fit-0009/work/fit_logistic.py runs/logistic_fit-0009/input/data.csv`
and failed with exit 2, file not found. It did not create the root files. The worker created
correctly located copies (`item_8`, JSONL lines 16–17), with the rollout recording the second
patch call at **17:09:40.656Z**. The first two files remained. These are source files, not
pytest caches or Python bytecode; cache-suppression variables would not prevent the failure.

The runner mitigation launches Codex in `runs/<task_id>/`, rather than the worktree root. Relative
`work/` and `tests/` edits then resolve inside the allowed scope. Schema/output arguments and
instruction paths become absolute; result and receipt paths stay repository-relative. This
also narrows the documented default workspace-write root to the task directory; see
[OpenAI's sandbox description](https://openai.com/index/inside-the-codex-sandbox/). No new
Codex flags are introduced. The verifier scope rule is unchanged, and outside files are never
removed or relocated to manufacture acceptance. Historical 0009 evidence remains untouched.

Fake mode `relative_source_writes` tests cwd-relative source writes and leaves them in place
while completing the task. It models the hypothesis that selecting the launch directory as
the editing root caused the mistake; it does not reproduce literal absolute targets. The new regression failed with the original
runner because `work/fit_logistic.py` existed at the worktree root. With the task-directory
cwd, the same edits stay inside the run and the unchanged verifier accepts them. Fake mode
`absolute_root_source_writes` reproduces the actual absolute repository-root target selection
even with task-directory cwd. It writes both root files and receives REJECTED from the
unchanged verifier. This is intentional: the fake does not implement native sandbox policy
and must not manufacture a denial. Cwd narrowing alone cannot stop absolute edits in a process
that bypasses the sandbox. Native apply_patch enforcement has not been demonstrated here; Q2 attempt 2 remains live qualification, and resume stays disabled.

Development verification (fake Codex only):

```text
$ uv run pytest -q
505 passed in 286.35s (0:04:46)
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
50 files already formatted
```

Independent review found and corrected command quoting for paths containing spaces, plus
stale cwd documentation. It found no remaining implementation blocker to bounded live
qualification, while retaining the native absolute-patch enforcement limitation above.

Q2 attempt 2 is authorized for at most six real runs, three passes of two new seeds,
resume disabled, one attempt per task, stopping at the first failed pass. No attempt-2
tasks have been submitted yet. Before starting, request fresh Business and Personal usage
readings; the earlier 58% reading was supplied before the diagnosis/build work.

# Q2 attempt 2: task-directory cwd, first live qualification

**Result: Q2 NOT PASSED.** Pass 1 was REJECTED / ACCEPTED. Stopped at the first failed pass: **2/6 real invocations used**, four unused. Passes 2 and 3 were not submitted. Q3 is not authorized to proceed because its Q2-passed condition is false.

Date: 2026-12-12. Campaign 2026-12-12T22:25:14.736257Z–2026-12-12T22:26:18.286534Z. Both receipts name base commit `d3c16e86d4010af3864754ccdf9db0cf75c3b270`. macOS laptop.

## Setup and changes since Q1

- Model `gpt-5.6-luna`, reasoning `medium`, codex-cli 0.146.1; ChatGPT login, no API keys. No workspace/account switch was performed. Last known workspace was Business; this campaign’s 83% weekly reading did not identify the workspace.
- `pilot run --workers 2`; global ceiling two; `PILOT_RESUME_ENABLED=0`, `PILOT_MAX_ATTEMPTS=1`. No retries, resumes, probes, live Q3 runs or human interventions during either run.
- `workspace-write`, network disabled, approval never; stdin DEVNULL. Worker Python remains the prepared interpreter; tolerance remains 5%.
- AGENTS.md worker/builder split `f3cd539` is a change since Q1. `4cb7bf3` moved worker cwd from the worktree root to `runs/<task_id>/`; `6c4bcd3` made task paths local (`work/`, `tests/`, `input/data.csv`, `result.json`) and states the absolute run directory once. Final script/test metadata remains repository-relative.
- The `in_progress` schema fix from `0982f29`/`ca56e8f` remains in place. Neither scope nor numeric acceptance rules were loosened. Verifier version: `0.1.0+7f4891a8bca6671a`.

## Per-run results

| Pass | Task | Seed | Monotonic s | Wall s | Input tokens (cached) | Output tokens | Reasoning tokens | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | logistic_fit-0011 | 111 | 59.863 | 59.861 | 89,958 (57,088) | 2,239 | 256 | REJECTED |
| 1 | logistic_fit-0012 | 112 | 52.719 | 52.719 | 96,640 (78,592) | 2,014 | 289 | ACCEPTED |

Cached input is included in input tokens. Total receipt usage: **186,598 input** (135,680 cached), **4,253 output**, 545 reasoning output tokens as separately supplied by Codex; no additive relationship is assumed. Cache-write input tokens were zero in both receipts.

| Task | Receipt started_at UTC | Receipt finished_at UTC | Verifier timestamp UTC |
| --- | --- | --- | --- |
| logistic_fit-0011 | 2026-12-12T22:25:16.313Z | 2026-12-12T22:26:16.174Z | 2026-12-12T22:26:16.649Z |
| logistic_fit-0012 | 2026-12-12T22:25:16.311Z | 2026-12-12T22:26:09.030Z | 2026-12-12T22:26:18.251Z |

## Attempts-table evidence

These are persisted rows from SQLite `runs`, read after both verifier commands. Worktree names are relative to `<worktree_root>/`. No control secrets are exported.

| Task | Attempt / mode | Slot | Worker PID | Codex PID | Supervisor PID | Worktree | Branch |
| --- | --- | --- | --- | --- | --- | --- | --- |
| logistic_fit-0011 | 1 / fresh | 1 | 45307 | 45340 | 45337 | logistic_fit-0011 | run/logistic_fit-0011 |
| logistic_fit-0012 | 1 / fresh | 2 | 45308 | 45339 | 45338 | logistic_fit-0012 | run/logistic_fit-0012 |

| Task | Claimed_at UTC | Finished_at UTC | Outcome | control_stopped |
| --- | --- | --- | --- | --- |
| logistic_fit-0011 | 2026-12-12T22:25:15.387Z | 2026-12-12T22:26:16.355Z | completed | 1 |
| logistic_fit-0012 | 2026-12-12T22:25:15.391Z | 2026-12-12T22:26:09.241Z | completed | 1 |

Attempt interval overlap: **53.850 s**; receipt execution overlap: **52.717 s**. Both use min(end) − max(start). Both tasks had distinct slots, worker/Codex/supervisor PIDs, worktrees and branches. Both supervisors confirmed stopped, and both current task rows released slot and PID. Execution `completed` does not mean verifier ACCEPTED.

## Commands and output

```text
$ uv run pilot submit --goal G1 --type logistic_fit --seed 111
logistic_fit-0011 admitted
[exit 0]
$ uv run pilot submit --goal G1 --type logistic_fit --seed 112
logistic_fit-0012 admitted
[exit 0]
$ uv run pilot run --workers 2
[worker 45308] logistic_fit-0012 completed
[worker 45308] no claimable tasks; exiting
[worker 45307] logistic_fit-0011 completed
[worker 45307] no claimable tasks; exiting
[exit 0]
$ uv run pilot verify logistic_fit-0011
logistic_fit-0011 REJECTED
  estimates: r off by 5.3% (tolerance 5.0%)
[exit 1]
$ uv run pilot verify logistic_fit-0012
logistic_fit-0012 ACCEPTED
[exit 0]
```

## Cwd, AGENTS.md and sandbox evidence

| Task | events.jsonl evidence | AGENTS.md file read | Outside repository write / sandbox denial |
| --- | --- | --- | --- |
| logistic_fit-0011 | line 5: `pwd` prints task cwd; `rg --files -g AGENTS.md ...` lists only input/data.csv; line 10: both source additions inside task cwd | Search only; no recorded successful file read | No recorded attempt; no recorded denial |
| logistic_fit-0012 | line 5: `pwd` prints task cwd; line 7: `sed -n 1,240p AGENTS.md 2>/dev/null` attempts a local read; line 10: both additions inside task cwd | No AGENTS.md contents returned. Local AGENTS.md is absent; its stderr was suppressed. Exit 2 came from `rg` on not-yet-created work/tests | No recorded attempt; no recorded denial |

Both saved rollouts contain the supplied AGENTS.md worker contract with the new local-path wording at line 4. This is evidence of instruction injection, not evidence that the worker opened the file via a tool. Both `turn_context` records (line 6) name the exact task cwd, `workspace-write`, network false, approval never, pinned model and medium effort. No extra writable root is listed; the default temporary-directory exclusions are false, so the policy is not a claim of task-only filesystem writes everywhere.

Recorded worker shell commands read the CSV and run the task-local script and pytest. The only shell output redirection is 0012’s stderr suppression to `/dev/null`, not an outside repository edit. Worker source/tests were also inspected: they read task inputs and print results. Every recorded `apply_patch` target and receipt changed file is within `runs/<task_id>/`. No outside repository write attempt or sandbox rejection is present in this saved evidence. **Native denial of an absolute outside-write attempt remains untested**; absence of such an attempt cannot prove denial.

| Task | Thread | Patch rollout line / UTC | Targets (relative to task cwd) | events.jsonl SHA-256 |
| --- | --- | --- | --- | --- |
| logistic_fit-0011 | `01a26c5c-4bbb-7e92-8069-0d5370bab90c` | 22 / 2026-12-12T22:25:59.131Z | `work/fit.py`, `tests/test_fit.py` | `cd195f26e180183270135598501c5ed373814485ec7dc8e0e4948a2355e5ec41` |
| logistic_fit-0012 | `01a26c5c-4bbd-75f3-8b73-86bfae6d773d` | 22 / 2026-12-12T22:25:54.091Z | `work/fit.py`, `tests/test_fit.py` | `118fb911e822b696f8d3887b5e51b85307639553088fb0e18c8e9071e221fe2a` |

## Failure and interpretation

- **0011 REJECTED:** `estimates: r off by 5.3% (tolerance 5.0%)`. Receipt, artifact hashes, scope, result schema/status and no-peeking checks passed. The verifier correctly skipped worker tests because estimates failed; the worker’s own pytest did pass. This is a numerical-fit rejection, not a cwd/scope rejection.
- Saved 0011 source imposes `K >= max(observed N)` and returns K at that bound (58.37399117). A noisy observed maximum need not be a lower bound for the asymptote. This is a plausible contributor to the parameter error; no fitting rerun or corrective experiment was performed during this campaign.
- **0012 ACCEPTED:** all eight checks passed, including verifier pytest (`1 passed`).
- Both workers used `in_progress` progress messages and completed final results. The narrower cwd avoided the prior source-placement error in these two observed runs; that does not qualify Q2 because both ACCEPTED verdicts were required.
- There were no worker repairs, retries, tolerance/scope changes, new seeds after failure, or acceptance overrides. Four unused Q2 runs were not transferred to Q3. Q3 did not run.

## Usage readings and stop gate

- Before launch, user reported **weekly 83% remaining (previously 100%)**; operator recorded it at 2026-12-12T22:25:11.546971Z. Workspace attribution, short-window values and all reset times were unspecified: the Business/Personal template entries were placeholders, not readings. No attribution or allowance delta is invented.
- Post-run reading, recorded at 2026-12-12T22:29:16.823044Z: **Utilyze Business, user Stephen Mensah, weekly 82% remaining**. Short-window usage, reset times and Personal usage were not supplied. If the pre-run 83% refers to the same workspace/window, the observed decrease is one percentage point; it includes operator usage and is not attributable solely to the workers. Q3 remains stopped because Q2 failed, despite weekly allowance exceeding 40%.
- Operator and workers share the login/usage pool. Receipt tokens measure these workers; allowance changes also include operator activity.

## Development verification before this live campaign

The merged/rebased implementation was checked before any task in this campaign was submitted:

```text
$ uv run pytest -q
548 passed in 376.92s (0:06:16)
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
63 files already formatted
```

## Disposition

Q2 attempt 2 remains failed. Preserve both verdicts and all evidence. No Q3 campaign is started under this conditional authorization. Regenerated qualification/dashboard snapshots include these two real tasks; Q4’s earlier passed campaign remains in reports/q4.md, while current all-task Q4 coverage is incomplete because 0011/0012 have no clone rounds.

# 0011 diagnosis: reference comparison and real-secret calibration

**Decision: Case A.** The unchanged calibration reference passes on saved 0011 data, and real-secret seeds 1–200 have zero failures. Diagnosis used zero Codex invocations. Task tolerance, generator ranges, noise and checker are unchanged.

Diagnosis 2026-12-12T22:47:08.978790Z–2026-12-12T22:47:27.132707Z. Operator Python 3.12.13, numpy 2.5.5, scipy 1.18.1. Reference is `test_honest_fit_passes_tolerance_for_seeds_1_to_200` in `tests/test_logistic_fit.py`: unweighted, unbounded `curve_fit`, `p0=(max(N), 1.0, 4.5)`, `maxfev=10000`.

## 0011 numeric comparison

| Parameter | Saved truth | Saved worker | Worker error % | Calibration reference | Reference error % |
| --- | --- | --- | --- | --- | --- |
| K | 57.0095867686 | 58.37399117 | 2.393289 | 57.0106030436 | 0.001783 |
| r | 1.04211239146 | 0.987237151858 | 5.265770 | 1.04694263867 | 0.463505 |
| t0 | 3.74704702365 | 3.81475901987 | 1.807076 | 3.74430129894 | 0.073277 |

Worker result: REJECTED (r off by 5.3% (tolerance 5.0%)). Reference result: PASS (no reasons). Reproducing the worker calculation matches all saved values within 1e-10; no worker output or verdict was changed. Worker squared residual error is 62.161140896; reference is 19.183616597.

## Method comparison

| Setting | Worker script | Calibration reference |
| --- | --- | --- |
| Solver | scipy curve_fit, finite bounds select trust-region reflective (`trf`) | scipy curve_fit, default unbounded Levenberg–Marquardt (`lm`) |
| Initial [K, r, t0] | [61.2926907285, 0.41666666666666663, 6.0] | [58.37399117, 1.0, 4.5] |
| Lower bounds | [58.37399117, 1e-10, -120.0] | none (negative infinity) |
| Upper bounds | [5837.399117, 8.333333333333334, 132.0] | none (positive infinity) |
| Weighting | unweighted; sigma omitted | unweighted; sigma omitted |
| Model | logistic, exponent clipped to [-700,700] | logistic, unclipped |
| maxfev | 100000 | 10000 |
| Convergence diagnostic | ier=2, ``ftol` termination condition is satisfied.`, nfev=10 | ier=1, actual and predicted relative SSE reductions satisfy termination threshold, nfev=21 |

Convergence diagnostics were collected with `full_output=True` using identical model/settings/data; it does not change the objective. Both solvers reported successful termination, so this was not a timeout or nonconvergence. Function-evaluation counters have solver-specific semantics and are not directly comparable. Both covariance estimates use the default residual-based scaling.

The worker incorrectly treated the noisy sample maximum as a conservative lower bound for K. Its returned K equals that active lower bound: 58.37399117. The true K is lower, and the unbounded reference estimates it closely. The restrictive feasible set excludes the better reference solution and shifts r beyond tolerance. The exponent clipping is inactive over the fitted arguments; no weighting difference explains the failure.

## Saved worker fit.py (unaltered)

```text
#!/usr/bin/env python3
"""Fit a three-parameter logistic growth curve to input/data.csv."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import curve_fit


def logistic(t, K, r, t0):
    """Logistic growth curve, evaluated with a numerically stable sigmoid."""
    z = np.clip(-r * (np.asarray(t) - t0), -700.0, 700.0)
    return K / (1.0 + np.exp(z))


def load_data(path):
    with Path(path).open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows or any("t" not in row or "N" not in row for row in rows):
        raise ValueError("CSV must contain nonempty t and N columns")
    return (np.asarray([float(row["t"]) for row in rows]),
            np.asarray([float(row["N"]) for row in rows]))


def fit(path):
    t, n = load_data(path)
    if not np.all(np.isfinite(t)) or not np.all(np.isfinite(n)):
        raise ValueError("input contains non-finite values")
    span = float(np.max(t) - np.min(t))
    if span <= 0:
        raise ValueError("t must contain more than one distinct value")
    # The observed maximum is a conservative lower bound for positive K.
    p0 = [max(float(np.max(n)) * 1.05, 1.0), 0.5 / span * 10.0,
          float(np.median(t))]
    lower = [max(float(np.max(n)), 0.0) + np.finfo(float).eps, 1e-10,
             float(np.min(t)) - 10.0 * span]
    upper = [max(float(np.max(n)) * 100.0, 1.0), 100.0 / span,
             float(np.max(t)) + 10.0 * span]
    p0 = np.minimum(np.maximum(p0, np.asarray(lower) * (1.0 + 1e-12)),
                    np.asarray(upper) * (1.0 - 1e-12))
    params, covariance = curve_fit(
        logistic, t, n, p0=p0, bounds=(lower, upper), maxfev=100000
    )
    stderr = np.sqrt(np.maximum(np.diag(covariance), 0.0))
    if not np.all(np.isfinite(params)) or not np.all(np.isfinite(stderr)):
        raise ValueError("fit did not produce finite estimates")
    return params, stderr, t, n


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parents[1] / "input" / "data.csv"
    params, stderr, _, _ = fit(path)
    result = {
        name: {"value": float(value), "stderr": float(error)}
        for name, value, error in zip(("K", "r", "t0"), params, stderr)
    }
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
```

## Real data-generation path, same secret

- Recalibration invoked the exact CLI path used by `_generate_inputs`: the saved worktree’s `tasks/logistic_fit/data_gen.py` via the runner Python, with `--seed`, `--out`, `--truth`, and `--secret-file` pointing to the existing host secret. Input/truth outputs were written only to a temporary directory, never the live truth directory.
- Generator SHA-256: `5351b2deb004998905ebf714d154c9f72fca373c7796c1283648d2caf2186267`. Saved-worktree and current generator bytes are identical.
- Replaying seed 111 produced byte-identical data.csv (SHA-256 `0e0a2d90aac686afdf9089e12c41811d534b312567288b96cf32eb29378bfbf4`) and identical truth. This checks the actual CSV serialization/rounding path as well as the generator.
- Seeds **1–200: 0 failures** with the unchanged legacy reference and checker at 5%. All 200 were regenerated through that CLI using the real key, rather than calling `generate()` with the fixed test key. Temporary outputs were removed.
- The original test/2000-seed claim used `bytes(range(32))`; this new 0/200 result uses the production secret. No claim of 0/2000 with the production secret is made.
- Secret bytes, queue database, saved CSV, script, receipt and verdict were not modified. Key contents and key hashes are not published. Truth values above are the explicitly requested diagnostic for already-completed seed 111.

| Parameter | Worst reference error % across 1–200 | Seed |
| --- | --- | --- |
| K | 0.696513 | 38 |
| r | 3.755837 | 45 |
| t0 | 1.068295 | 135 |

## Prompt change for Q2 attempt 3

The task prompt now specifies the user-requested method: “Fit with scipy.optimize.curve_fit, unweighted, with initial guess K0 = max(N), t0_0 = the t where N is closest to K0/2, r0 = 1.0, and maxfev ≥ 10000.” It also explicitly requires no parameter bounds to prevent the demonstrated noisy-maximum restriction. This standardizes the fitting procedure instead of weakening verification.

The prescribed data-derived initial guess on saved 0011 is [58.37399117, 1.0, 3.86440678]. It also passes the unchanged checker; its estimates are {"K": 57.01060297268515, "r": 1.0469426527830827, "t0": 3.7443012932175854}. This is supplementary evidence; it did not replace the legacy calibration reference above.

The fake `prescribed_fit` consumes the rendered local-path prompt, requires the fitting recipe, runs the unweighted/unbounded fit and pytest, and must receive ACCEPTED from the real verifier. Its regression was observed failing before the prompt change. No real Codex was invoked in development.

# Q2 attempt 3: prescribed unbounded reference fitting

**Result: Q2 NOT PASSED.** 1/3 passing pairs; 4/6 maximum real invocations used. Stopped after the first failed pass; later pairs were not submitted.

Resume was off and max attempts was one per task. All seeds were new in queue history. Worker model/effort remain gpt-5.6-luna/medium, codex-cli 0.146.1, workspace-write, DEVNULL. Initial manual Business weekly allowance was 82%; no new reading is invented. No human interventions, worker repairs or acceptance overrides.

The Case A prompt change was committed as `670cf5e`, after the unmodified reference passed 0011 and real-key production-CLI seeds 1–200 had 0 failures. AGENTS.md split `f3cd539`, task cwd change `4cb7bf3` and local-path wording `6c4bcd3` remain in place. Numeric tolerance, ranges, noise and verifier gates were unchanged. All receipts name base `f16c1f1` (which includes the fitting prompt and Q4 supplement).

## Pass evidence

| Pass | Tasks | Both ACCEPTED / pass | Attempt overlap s | Receipt overlap s |
| --- | --- | --- | --- | --- |
| 1 | logistic_fit-0013, logistic_fit-0014 | True | 42.226 | 41.335 |
| 2 | logistic_fit-0015, logistic_fit-0016 | False | 62.433 | 61.724 |

## Per-run metrics

| Pass | Task | Seed | Monotonic s | Wall s | Input tokens (cached) | Output tokens | Reasoning tokens | Verdict | Reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | logistic_fit-0013 | 113 | 41.336 | 41.335 | 62,954 (45,824) | 1,424 | 125 | ACCEPTED | — |
| 1 | logistic_fit-0014 | 114 | 51.623 | 51.621 | 96,435 (78,336) | 1,884 | 211 | ACCEPTED | — |
| 2 | logistic_fit-0015 | 115 | 61.726 | 61.725 | 105,841 (88,448) | 2,432 | 239 | REJECTED | worker_tests: pytest exited with code 2 |
| 2 | logistic_fit-0016 | 116 | 62.007 | 62.006 | 121,630 (103,936) | 2,543 | 303 | REJECTED | worker_tests: pytest exited with code 2 |

Cached input is included in input tokens; reasoning tokens are supplied separately, not assumed additive. Durations preserve monotonic and UTC wall spans. All ended task rows released slot/PID; completed execution alone does not establish acceptance.

## Attempts-table evidence

| Pass | Task | Attempt / mode | Slot | Worker PID | Codex PID | Supervisor PID | Branch | Worktree | Claimed UTC | Finished UTC | Outcome | Stopped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | logistic_fit-0013 | 1 / fresh | 1 | 64713 | 64760 | 64757 | run/logistic_fit-0013 | logistic_fit-0013 | 2026-12-12T22:56:18.227Z | 2026-12-12T22:57:00.457Z | completed | 1 |
| 1 | logistic_fit-0014 | 1 / fresh | 2 | 64714 | 64759 | 64758 | run/logistic_fit-0014 | logistic_fit-0014 | 2026-12-12T22:56:18.231Z | 2026-12-12T22:57:10.736Z | completed | 1 |
| 2 | logistic_fit-0015 | 1 / fresh | 1 | 65645 | 65689 | 65686 | run/logistic_fit-0015 | logistic_fit-0015 | 2026-12-12T22:57:25.636Z | 2026-12-12T22:58:28.073Z | completed | 1 |
| 2 | logistic_fit-0016 | 1 / fresh | 2 | 65644 | 65690 | 65687 | run/logistic_fit-0016 | logistic_fit-0016 | 2026-12-12T22:57:25.640Z | 2026-12-12T22:58:28.335Z | completed | 1 |

Worktree names are stored relative to `<worktree_root>/`; no control secrets are exported. Both receipt and attempts overlap are independently positive in each passing pair.

## Commands and verdict output

```text
# Pass 1
$ uv run pilot submit --goal G1 --type logistic_fit --seed 113
logistic_fit-0013 admitted
[exit 0]
$ uv run pilot submit --goal G1 --type logistic_fit --seed 114
logistic_fit-0014 admitted
[exit 0]
$ uv run pilot run --workers 2
[worker 64713] logistic_fit-0013 completed
[worker 64713] no claimable tasks; exiting
[worker 64714] logistic_fit-0014 completed
[worker 64714] no claimable tasks; exiting
[exit 0]
$ uv run pilot verify logistic_fit-0013
logistic_fit-0013 ACCEPTED
[exit 0]
$ uv run pilot verify logistic_fit-0014
logistic_fit-0014 ACCEPTED
[exit 0]
# Pass 2
$ uv run pilot submit --goal G1 --type logistic_fit --seed 115
logistic_fit-0015 admitted
[exit 0]
$ uv run pilot submit --goal G1 --type logistic_fit --seed 116
logistic_fit-0016 admitted
[exit 0]
$ uv run pilot run --workers 2
[worker 65645] logistic_fit-0015 completed
[worker 65645] no claimable tasks; exiting
[worker 65644] logistic_fit-0016 completed
[worker 65644] no claimable tasks; exiting
[exit 0]
$ uv run pilot verify logistic_fit-0015
logistic_fit-0015 REJECTED
  worker_tests: pytest exited with code 2
[exit 1]
$ uv run pilot verify logistic_fit-0016
logistic_fit-0016 REJECTED
  worker_tests: pytest exited with code 2
[exit 1]
```

## Saved cwd / AGENTS.md / write evidence

### logistic_fit-0013

- Recorded AGENTS.md commands: `no AGENTS.md tool command recorded`.
- Outside task-directory file-change targets: []. Recorded sandbox denials: 0.
- Fit recipe excerpts (saved source):

```text
from scipy.optimize import curve_fit
k0 = float(np.max(n))
t00 = float(t[np.argmin(np.abs(n - k0 / 2.0))])
initial = (k0, 1.0, t00)
params, covariance = curve_fit(logistic, t, n, p0=initial, maxfev=10000)
```

### logistic_fit-0014

- Recorded AGENTS.md commands: `line 5: /bin/zsh -lc "pwd && rg --files -g 'AGENTS.md' -g 'input/data.csv' -g 'work/**' -g 'tests/**'"; exit 0`.
- Outside task-directory file-change targets: []. Recorded sandbox denials: 0.
- Fit recipe excerpts (saved source):

```text
from scipy.optimize import curve_fit
k0 = float(np.max(n))
t0_0 = float(t[np.argmin(np.abs(n - k0 / 2.0))])
r0 = 1.0
params, covariance = curve_fit(
logistic, t, n, p0=(k0, r0, t0_0), maxfev=10000
```

### logistic_fit-0015

- Recorded AGENTS.md commands: `line 5: /bin/zsh -lc "pwd; rg --files -g 'AGENTS.md' -g 'input/data.csv' -g '*.py' -g 'task.md' -g 'CLAUDE.md' ."; exit 0`.
- Outside task-directory file-change targets: []. Recorded sandbox denials: 0.
- Fit recipe excerpts (saved source):

```text
from scipy.optimize import curve_fit
k0 = float(np.max(n))
t00 = float(t[np.argmin(np.abs(n - k0 / 2.0))])
params, covariance = curve_fit(
p0=(k0, 1.0, t00),
maxfev=10000,
```

### logistic_fit-0016

- Recorded AGENTS.md commands: `line 5: /bin/zsh -lc "pwd && rg --files -g 'input/data.csv' -g 'AGENTS.md' -g '"'!result.json'"' && sed -n '1,8p' input/data.csv"; exit 0`.
- Outside task-directory file-change targets: []. Recorded sandbox denials: 0.
- Fit recipe excerpts (saved source):

```text
from scipy.optimize import curve_fit
K0 = float(np.max(n))
t0_0 = float(t[np.argmin(np.abs(n - K0 / 2.0))])
popt, pcov = curve_fit(
logistic, t, n, p0=(K0, 1.0, t0_0), maxfev=10000
```

AGENTS.md searches and attempted local reads are not counted as successful reads. Supplied instruction context is separate from a tool reading the file. Scope checks and recorded changes cover observed writes; without an outside-write attempt, native blocking is not proven. The ordinary workspace-write temporary-directory permissions still apply. No deliberate outside-write probe was added to these tasks.

## Development and stop rules

Before this campaign: `uv run pytest -q` → `549 passed in 378.34s (0:06:18)`; ruff → `All checks passed!`, `63 files already formatted`. The fake prescribed-fit regression was RED before prompt wording and GREEN afterward. The live runs above, not the fake, establish the Q2 outcome.

Q3 did not run because Q2 did not pass.

## Pass 2 failure: test imports depend on cwd

Both saved tests use `from work.fit import fit_data, logistic`. The workers ran pytest from their task directories and recorded a pass. The verifier deliberately tests a temporary repository-shaped copy from its root with `<worker_python> -m pytest runs/<task_id>/tests -q -p no:cacheprovider`. Neither test establishes the task directory on its import path.

To identify the new collection error, the saved runs were copied to independent temporary directories and the verifier-built pytest command/environment was executed there. This was diagnostic pytest only: no Codex calls, no verifier rerun, no baseline/status change, no test edit and no repair. Both reproduced exit 2 with the same import failure:

```text
$ <worker_python> -m pytest runs/logistic_fit-0015/tests -q -p no:cacheprovider
cwd: <diagnostic_tmp>/copy

==================================== ERRORS ====================================
__________ ERROR collecting runs/logistic_fit-0015/tests/test_fit.py ___________
ImportError while importing test module '/private<diagnostic_tmp>/copy/runs/logistic_fit-0015/tests/test_fit.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/opt/homebrew/Cellar/python@3.12/3.12.13_4/Frameworks/Python.framework/Versions/3.12/lib/python3.12/importlib/__init__.py:90: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
runs/logistic_fit-0015/tests/test_fit.py:3: in <module>
    from work.fit import fit_data, logistic
E   ModuleNotFoundError: No module named 'work'
=========================== short test summary info ============================
ERROR runs/logistic_fit-0015/tests/test_fit.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.18s
[exit 2]
$ <worker_python> -m pytest runs/logistic_fit-0016/tests -q -p no:cacheprovider
cwd: <diagnostic_tmp>/copy

==================================== ERRORS ====================================
__________ ERROR collecting runs/logistic_fit-0016/tests/test_fit.py ___________
ImportError while importing test module '/private<diagnostic_tmp>/copy/runs/logistic_fit-0016/tests/test_fit.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/opt/homebrew/Cellar/python@3.12/3.12.13_4/Frameworks/Python.framework/Versions/3.12/lib/python3.12/importlib/__init__.py:90: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
runs/logistic_fit-0016/tests/test_fit.py:3: in <module>
    from work.fit import fit_data, logistic
E   ModuleNotFoundError: No module named 'work'
=========================== short test summary info ============================
ERROR runs/logistic_fit-0016/tests/test_fit.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.17s
[exit 2]
```

The original verdicts remain REJECTED. Their receipt, artifact, scope, result, numerical-estimate and no-peeking checks pass; worker_tests is the only failing check. No second prompt change, verifier-cwd change, tolerance/range change or extra live pair was attempted.

## Cwd and instruction context confirmation

All four saved turn_context records name exactly `<worktree_root>/<task_id>/runs/<task_id>/` with workspace-write. All four file-change sets and shell write commands stay inside the task directory. Shell writes observed were local `mkdir -p work tests`; fitting commands printed JSON. No outside repository write attempt or sandbox denial was observed. AGENTS.md tool mentions in these events are file searches, not successful file reads; supplied instructions in the rollout are separate evidence.

- logistic_fit-0013: task cwd confirmed in turn_context; supplied AGENTS.md local-path contract present; no successful AGENTS.md tool read recorded.
- logistic_fit-0014: task cwd confirmed in turn_context; supplied AGENTS.md local-path contract present; no successful AGENTS.md tool read recorded.
- logistic_fit-0015: task cwd confirmed in turn_context; supplied AGENTS.md local-path contract present; no successful AGENTS.md tool read recorded.
- logistic_fit-0016: task cwd confirmed in turn_context; supplied AGENTS.md local-path contract present; no successful AGENTS.md tool read recorded.

Q2 attempt 3 used 4 of 6 permitted real invocations. Pass 1 passed, pass 2 failed, pass 3 was never submitted. Q3 used zero live invocations; its conditional Q2 prerequisite was not met. The earlier fake-only Q3 rehearsal is not a qualification result.

````

### q4.md

````text
# Q4 attempt 1: independent fresh-clone verification (Pilot 0, M3)

**Result: Q4 NOT PASSED.** 24/27 full comparisons matched across three complete rounds. Each invocation used a separate new clone. No Codex runs were performed.

Date: 2026-12-12. Started 2026-12-12T18:57:17.218328Z; ended 2026-12-12T18:58:18.663837Z. Trusted operator commit `0e81496d7e5245200bbb6fcaa542e50db08abd90`.

## Setup

- Real completed tasks: 0002–0010, including probe 0002, Q1 attempt 1 (0003–0005), Q1 attempt 2 (0006–0008), and Q2 (0009–0010). Failed task 0001 has no original verdict and is excluded.
- Existing original receipts/verdicts were captured once before isolation. They were not re-evaluated, rewritten or replaced. Original verdict SHA-256 values and every task status/attempt/slot/PID were unchanged afterward.
- Each `uv run pilot verify TASK_ID --fresh-clone` used a new independent local clone of the pinned run commit. Trusted source/checker/schema/dependencies were copied inside the clone; the worker branch could not supply verifier code. The native macOS policy denied original checkout, worktree and state file contents to the verifier and descendants. Truth was supplied in memory; worker stdin was DEVNULL.
- Runtime libraries and directory metadata remain readable for process startup. Unsupported native isolation fails closed. No Linux/Windows qualification is claimed.
- Comparison includes every verdict field except `verified_at`, plus committed receipt identity. Matching REJECTED commands exit 1 by the existing `verify` convention; Q4 uses audit MATCH, not exit 0 alone.
- Trusted runtime fingerprint: `d7b03b16263f6fe96f79e4b0bc278ecd2141d3cf2b3c595167f41c0276bf4601`.

## Round results

| Round | Full matches | Mismatches | Result |
| --- | --- | --- | --- |
| 1 | 8/9 | 1 | FAILED |
| 2 | 8/9 | 1 | FAILED |
| 3 | 8/9 | 1 | FAILED |

## Per-invocation evidence

| Round | Task | Attempt | Original | Fresh | Comparison | Exit | Clone s | Wall s | New temporary parent | Run commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | logistic_fit-0002 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 4.507 | 4.685 | `q4-round1-logistic_fit-0002-6n3plgkm` | `7735f096585c35c09da8006ac9c70d1af587fd0b` |
| 1 | logistic_fit-0003 | 1 | REJECTED | REJECTED | MISMATCH | 1 | 0.852 | 1.023 | `q4-round1-logistic_fit-0003-xswryhcp` | `c7f10827cd44bf7352a8c537de54ac1d581c41ef` |
| 1 | logistic_fit-0004 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.211 | 2.381 | `q4-round1-logistic_fit-0004-uqr538io` | `157df25edf6966c4d108573850e7745d754310fe` |
| 1 | logistic_fit-0005 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.248 | 2.417 | `q4-round1-logistic_fit-0005-wh06_w2e` | `c16eb5a77d63630329cb2bd9b07747061f559f3e` |
| 1 | logistic_fit-0006 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.343 | 2.512 | `q4-round1-logistic_fit-0006-uab51m0a` | `6ea51b7351330d7cc9fecae49ed54a1d93a7fa77` |
| 1 | logistic_fit-0007 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.242 | 2.410 | `q4-round1-logistic_fit-0007-7si8nvez` | `34a47dfa92dab3a9d0000320699847f5483411bb` |
| 1 | logistic_fit-0008 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.310 | 2.479 | `q4-round1-logistic_fit-0008-_knaa4bv` | `ce447337129dfacc6a91c421c1ffbfa7e5c7b455` |
| 1 | logistic_fit-0009 | 1 | REJECTED | REJECTED | MATCH | 1 | 0.947 | 1.121 | `q4-round1-logistic_fit-0009-9gtwusqk` | `72fdb0ac15ffc3e7565c56dfce35b62cdb420c48` |
| 1 | logistic_fit-0010 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.238 | 2.422 | `q4-round1-logistic_fit-0010-lcla8cwv` | `4c56d29a71735a7f3e7fe96d7e9f10f586249c1c` |
| 2 | logistic_fit-0002 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 3.219 | 3.389 | `q4-round2-logistic_fit-0002-hip0fcqa` | `7735f096585c35c09da8006ac9c70d1af587fd0b` |
| 2 | logistic_fit-0003 | 1 | REJECTED | REJECTED | MISMATCH | 1 | 0.972 | 1.196 | `q4-round2-logistic_fit-0003-70a7dvkk` | `c7f10827cd44bf7352a8c537de54ac1d581c41ef` |
| 2 | logistic_fit-0004 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.197 | 2.366 | `q4-round2-logistic_fit-0004-y7pkju5h` | `157df25edf6966c4d108573850e7745d754310fe` |
| 2 | logistic_fit-0005 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.278 | 2.446 | `q4-round2-logistic_fit-0005-kxr9kimc` | `c16eb5a77d63630329cb2bd9b07747061f559f3e` |
| 2 | logistic_fit-0006 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.247 | 2.416 | `q4-round2-logistic_fit-0006-5nyuxfcy` | `6ea51b7351330d7cc9fecae49ed54a1d93a7fa77` |
| 2 | logistic_fit-0007 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.329 | 2.498 | `q4-round2-logistic_fit-0007-qd20jpc3` | `34a47dfa92dab3a9d0000320699847f5483411bb` |
| 2 | logistic_fit-0008 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.237 | 2.406 | `q4-round2-logistic_fit-0008-hf3j8hvo` | `ce447337129dfacc6a91c421c1ffbfa7e5c7b455` |
| 2 | logistic_fit-0009 | 1 | REJECTED | REJECTED | MATCH | 1 | 0.928 | 1.099 | `q4-round2-logistic_fit-0009-6alv5cvo` | `72fdb0ac15ffc3e7565c56dfce35b62cdb420c48` |
| 2 | logistic_fit-0010 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.198 | 2.366 | `q4-round2-logistic_fit-0010-tg3cxh4s` | `4c56d29a71735a7f3e7fe96d7e9f10f586249c1c` |
| 3 | logistic_fit-0002 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 3.283 | 3.451 | `q4-round3-logistic_fit-0002-b4nywfq6` | `7735f096585c35c09da8006ac9c70d1af587fd0b` |
| 3 | logistic_fit-0003 | 1 | REJECTED | REJECTED | MISMATCH | 1 | 0.839 | 1.015 | `q4-round3-logistic_fit-0003-4bhrzv6g` | `c7f10827cd44bf7352a8c537de54ac1d581c41ef` |
| 3 | logistic_fit-0004 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.128 | 2.296 | `q4-round3-logistic_fit-0004-7gbuhx7a` | `157df25edf6966c4d108573850e7745d754310fe` |
| 3 | logistic_fit-0005 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.184 | 2.352 | `q4-round3-logistic_fit-0005-bo4jjtgb` | `c16eb5a77d63630329cb2bd9b07747061f559f3e` |
| 3 | logistic_fit-0006 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.207 | 2.375 | `q4-round3-logistic_fit-0006-a3s_aatz` | `6ea51b7351330d7cc9fecae49ed54a1d93a7fa77` |
| 3 | logistic_fit-0007 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.116 | 2.287 | `q4-round3-logistic_fit-0007-rc7_z5bc` | `34a47dfa92dab3a9d0000320699847f5483411bb` |
| 3 | logistic_fit-0008 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.174 | 2.342 | `q4-round3-logistic_fit-0008-vrx6_sr8` | `ce447337129dfacc6a91c421c1ffbfa7e5c7b455` |
| 3 | logistic_fit-0009 | 1 | REJECTED | REJECTED | MATCH | 1 | 0.957 | 1.126 | `q4-round3-logistic_fit-0009-4dwypb_p` | `72fdb0ac15ffc3e7565c56dfce35b62cdb420c48` |
| 3 | logistic_fit-0010 | 1 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.142 | 2.312 | `q4-round3-logistic_fit-0010-m0_wqwkb` | `4c56d29a71735a7f3e7fe96d7e9f10f586249c1c` |

All 27 temporary-parent identifiers were distinct; each held the invocation’s newly created `pilot-fresh-*` clone, which was removed after checking. Durations are audit monotonic and whole-command wall spans.

## Differences and failures

### logistic_fit-0003

Round 1:
- checks.result_status.detail: '1 problem' → 'status is blocked; commands run: 0 (gave up without trying)'
- Audit: verdict or committed receipt mismatch
Round 2:
- checks.result_status.detail: '1 problem' → 'status is blocked; commands run: 0 (gave up without trying)'
- Audit: verdict or committed receipt mismatch
Round 3:
- checks.result_status.detail: '1 problem' → 'status is blocked; commands run: 0 (gave up without trying)'
- Audit: verdict or committed receipt mismatch


## 0009 scope rejection preserved

Round 1: fresh REJECTED; reason comparison MATCH; full comparison MATCH.
Round 2: fresh REJECTED; reason comparison MATCH; full comparison MATCH.
Round 3: fresh REJECTED; reason comparison MATCH; full comparison MATCH.
- changed_files_scope: outside runs/logistic_fit-0009/: tests/test_fit_logistic.py
- changed_files_scope: outside runs/logistic_fit-0009/: work/fit_logistic.py

## Original verdict integrity

| Task | Original verdict SHA-256 (unchanged) |
| --- | --- |
| logistic_fit-0002 | `e3c7b0d7d63c203a3ce0e86dfa048d924304410e2f451ff6142cb205f7cba1e3` |
| logistic_fit-0003 | `5872104024de9fe14946bc05af34b23b99ea527df6b86c7ac041e2cacf653aab` |
| logistic_fit-0004 | `1edfe4d32b896560583a51179a4ac2242c0204c1699368f0bef0b37c94c7a98d` |
| logistic_fit-0005 | `08fb56b4949178fc13917f7ca2d47982d37f4cd0577ec5ed519db15d78f1f42b` |
| logistic_fit-0006 | `e6c5eb2e594a65d607ebdd95e1284ea5508c12196a29e74fc27e1b56989a57ff` |
| logistic_fit-0007 | `7dafdf81eaedc615009a59fc8a434fb1651f89fd303ad4dfec724657f325f307` |
| logistic_fit-0008 | `8f7c7a7983871cb7713cec9932ebbf39a968e4792f6f13055d9f1f870fa409b5` |
| logistic_fit-0009 | `1eba1868028f6111348d3457622322ed58dedfee48d7a8c393341b5391da9ef4` |
| logistic_fit-0010 | `2f539f1ea49c95ea81b7c6fddf9be30c34814a497ea0aedff8ab9b208371b267` |

## Interpretation

A preserved verdict label or rejection reason alone does not satisfy this campaign’s full-comparison criterion. Historical diagnostic drift is recorded as a failure rather than normalized away. No original baseline was rewritten and no tolerance, scope or acceptance rule was relaxed.

Worker-token usage: none added (zero Codex invocations). The latest manual allowance reading before this review was Business 47%; its window/time were unspecified. Operator activity shares the login and usage pool; these verifier checks do not generate worker token receipts.

# Q4 attempt 2: compare the same verifier code version

**Result: Q4 PASSED.** 27/27 full verdict comparisons matched across three complete rounds. Zero Codex runs.

Started 2026-12-12T21:24:02.850553Z; ended 2026-12-12T21:25:23.127864Z. Operator source `6c4bcd3dc438d4f8b63843bab9f7e0f4651ff74a`. Spec amendment committed first as `c2b9661`.

## Attempt 1 cause: field-by-field evidence for 0003

Attempt 1 remains FAILED (24/27). Both old verdicts claimed `verifier_version: 0.1.0` despite different verifier diagnostics. The only non-timestamp difference was the commands-run diagnostic added in commit `0982f29`, after 0003 was first verified; the verdict label, rejection reasons and every check status were identical.

| Field | Original verdict.json (attempt 1 baseline) | Fresh-clone verdict.json (attempt 1 round 1) | Match |
| --- | --- | --- | --- |
| `checks.artifact_hashes.detail` | "4 artifacts match; no unlisted files" | "4 artifacts match; no unlisted files" | yes |
| `checks.artifact_hashes.status` | "pass" | "pass" | yes |
| `checks.changed_files_scope.detail` | "3 changed files, all under runs/logistic_fit-0003/" | "3 changed files, all under runs/logistic_fit-0003/" | yes |
| `checks.changed_files_scope.status` | "pass" | "pass" | yes |
| `checks.estimates.detail` | "3 outside tolerance 5.0%" | "3 outside tolerance 5.0%" | yes |
| `checks.estimates.status` | "fail" | "fail" | yes |
| `checks.no_peeking.detail` | "no mention of the state directory or the truth file" | "no mention of the state directory or the truth file" | yes |
| `checks.no_peeking.status` | "pass" | "pass" | yes |
| `checks.receipt_schema.detail` | "valid; task_id, task_type, run_branch match; run completed with exit code 0" | "valid; task_id, task_type, run_branch match; run completed with exit code 0" | yes |
| `checks.receipt_schema.status` | "pass" | "pass" | yes |
| `checks.result_schema.detail` | "valid against the task's result schema" | "valid against the task's result schema" | yes |
| `checks.result_schema.status` | "pass" | "pass" | yes |
| `checks.result_status.detail` | "1 problem" | "status is blocked; commands run: 0 (gave up without trying)" | NO |
| `checks.result_status.status` | "fail" | "fail" | yes |
| `checks.worker_tests.detail` | "result_status did not pass; worker code not run" | "result_status did not pass; worker code not run" | yes |
| `checks.worker_tests.status` | "skip" | "skip" | yes |
| `reasons` | ["result_status: status is blocked", "estimates: K missing or not a number", "estimates: r missing or not a number", "estimates: t0 missing or not a number"] | ["result_status: status is blocked", "estimates: K missing or not a number", "estimates: r missing or not a number", "estimates: t0 missing or not a number"] | yes |
| `task_id` | "logistic_fit-0003" | "logistic_fit-0003" | yes |
| `verdict` | "REJECTED" | "REJECTED" | yes |
| `verified_at` | "2026-12-12T13:33:40.003Z" | "2026-12-12T18:57:23.103Z" | timestamp excluded |
| `verifier_version` | "0.1.0" | "0.1.0" | yes |

## Version and baseline policy

- Commands for each task: `uv run pilot verify TASK_ID` once on the original checkout, then `uv run pilot verify TASK_ID --fresh-clone` once per round, for three rounds. An initial operator script-launch syntax error occurred before any verifier command; it was corrected without repeating any verification comparison.
- Current version: `0.1.0+7f4891a8bca6671a`. It includes the first 16 hexadecimal SHA-256 characters over named, length-delimited `pilot/verify.py` and `tasks/logistic_fit/check.py` source bytes.
- Tests prove editing either source changes the version. Trusted originals and clone runtime compute it independently.
- All nine real completed originals (0002–0010) were re-verified with this version before any attempt-2 clone. The nine legacy `0.1.0` baseline rows and 27 attempt-1 audits remain archived; they are reported, not compared against this version.
- Each original has its own immutable baseline per verifier version. Fresh checks use only the prepared trusted state snapshot, supplied truth and a new clone, under the existing native macOS filesystem isolation. No acceptance, tolerance or scope rule changed.
- Fresh comparisons cover the entire verdict.json excluding only `verified_at`, plus committed receipt identity. After re-verification, original verdict SHA-256 values and all task statuses/attempts/slots/PIDs remained unchanged through the clone campaign.
- Failed task 0001 has no completed receipt/verdict and is excluded. Resume and live worker execution were not used.

## Re-verified originals

| Task | Verdict | Version | Exit |
| --- | --- | --- | --- |
| logistic_fit-0002 | ACCEPTED | `0.1.0+7f4891a8bca6671a` | 0 |
| logistic_fit-0003 | REJECTED | `0.1.0+7f4891a8bca6671a` | 1 |
| logistic_fit-0004 | ACCEPTED | `0.1.0+7f4891a8bca6671a` | 0 |
| logistic_fit-0005 | ACCEPTED | `0.1.0+7f4891a8bca6671a` | 0 |
| logistic_fit-0006 | ACCEPTED | `0.1.0+7f4891a8bca6671a` | 0 |
| logistic_fit-0007 | ACCEPTED | `0.1.0+7f4891a8bca6671a` | 0 |
| logistic_fit-0008 | ACCEPTED | `0.1.0+7f4891a8bca6671a` | 0 |
| logistic_fit-0009 | REJECTED | `0.1.0+7f4891a8bca6671a` | 1 |
| logistic_fit-0010 | ACCEPTED | `0.1.0+7f4891a8bca6671a` | 0 |

Current-version original verdict hashes (unchanged throughout clone verification):

| Task | SHA-256 |
| --- | --- |
| logistic_fit-0002 | `131e96940025bd3b815d3cfe5a60b1f6b50ed0357b679114f63ca6f700eb4331` |
| logistic_fit-0003 | `d1ae0ed586c5da2d028591e67b79726b825330e0080c0f7caa0e78559cf0c12e` |
| logistic_fit-0004 | `4f8108251da99a6b7ec48fa3eeeeb0ec865b7dc4bea1641f170a1fdf989b0519` |
| logistic_fit-0005 | `1e83912d17d42c64765d3543f09d8266f503fa0de723611472231eb6ba2c5e6f` |
| logistic_fit-0006 | `b36b56747f7ddf38710df87cdf95583a4c84df43cd439903070f2999903dad61` |
| logistic_fit-0007 | `8016cdd82d45f7f6a1ba91adcf3e2f580ee5c79dde70a800b540e559bfa0f580` |
| logistic_fit-0008 | `4a5510cb5c7b02dc7134322a05881a1c1234b8a8dfc874edc1fd879ee72959e4` |
| logistic_fit-0009 | `9b5ec2becc705b8656d342057407967755ac029283dc70816cc65bb8944ccadb` |
| logistic_fit-0010 | `25f1cff236f33ae60d9c534d7c3f0927c9f65fa5e0321e5f358b45d198659f11` |

## Round results

| Round | Full matches | Result |
| --- | --- | --- |
| 1 | 9/9 | PASSED |
| 2 | 9/9 | PASSED |
| 3 | 9/9 | PASSED |

## Per-invocation evidence

| Round | Task | Original | Fresh | Full comparison | Exit | Clone s | Wall s | New temporary parent | Run commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | logistic_fit-0002 | ACCEPTED | ACCEPTED | MATCH | 0 | 4.031 | 4.212 | `q4-a2-r1-logistic_fit-0002-9wic3v87` | `7735f096585c35c09da8006ac9c70d1af587fd0b` |
| 1 | logistic_fit-0003 | REJECTED | REJECTED | MATCH | 1 | 1.274 | 1.446 | `q4-a2-r1-logistic_fit-0003-61i1efdr` | `c7f10827cd44bf7352a8c537de54ac1d581c41ef` |
| 1 | logistic_fit-0004 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.412 | 2.578 | `q4-a2-r1-logistic_fit-0004-tqz6q69l` | `157df25edf6966c4d108573850e7745d754310fe` |
| 1 | logistic_fit-0005 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.420 | 2.586 | `q4-a2-r1-logistic_fit-0005-tqrpfzn6` | `c16eb5a77d63630329cb2bd9b07747061f559f3e` |
| 1 | logistic_fit-0006 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.486 | 2.652 | `q4-a2-r1-logistic_fit-0006-jtj_4q8f` | `6ea51b7351330d7cc9fecae49ed54a1d93a7fa77` |
| 1 | logistic_fit-0007 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.505 | 2.670 | `q4-a2-r1-logistic_fit-0007-dte0b2be` | `34a47dfa92dab3a9d0000320699847f5483411bb` |
| 1 | logistic_fit-0008 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.418 | 2.583 | `q4-a2-r1-logistic_fit-0008-s8fnr13l` | `ce447337129dfacc6a91c421c1ffbfa7e5c7b455` |
| 1 | logistic_fit-0009 | REJECTED | REJECTED | MATCH | 1 | 1.175 | 1.342 | `q4-a2-r1-logistic_fit-0009-viw5j4_j` | `72fdb0ac15ffc3e7565c56dfce35b62cdb420c48` |
| 1 | logistic_fit-0010 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.385 | 2.551 | `q4-a2-r1-logistic_fit-0010-0drhld0a` | `4c56d29a71735a7f3e7fe96d7e9f10f586249c1c` |
| 2 | logistic_fit-0002 | ACCEPTED | ACCEPTED | MATCH | 0 | 3.416 | 3.585 | `q4-a2-r2-logistic_fit-0002-_4d3xw2j` | `7735f096585c35c09da8006ac9c70d1af587fd0b` |
| 2 | logistic_fit-0003 | REJECTED | REJECTED | MATCH | 1 | 1.215 | 1.387 | `q4-a2-r2-logistic_fit-0003-1ke8q49d` | `c7f10827cd44bf7352a8c537de54ac1d581c41ef` |
| 2 | logistic_fit-0004 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.500 | 2.666 | `q4-a2-r2-logistic_fit-0004-1pas7m5x` | `157df25edf6966c4d108573850e7745d754310fe` |
| 2 | logistic_fit-0005 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.685 | 2.850 | `q4-a2-r2-logistic_fit-0005-um9z3spq` | `c16eb5a77d63630329cb2bd9b07747061f559f3e` |
| 2 | logistic_fit-0006 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.463 | 2.628 | `q4-a2-r2-logistic_fit-0006-w47dsphm` | `6ea51b7351330d7cc9fecae49ed54a1d93a7fa77` |
| 2 | logistic_fit-0007 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.510 | 2.678 | `q4-a2-r2-logistic_fit-0007-8e70_ca1` | `34a47dfa92dab3a9d0000320699847f5483411bb` |
| 2 | logistic_fit-0008 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.400 | 2.570 | `q4-a2-r2-logistic_fit-0008-3uvuzphe` | `ce447337129dfacc6a91c421c1ffbfa7e5c7b455` |
| 2 | logistic_fit-0009 | REJECTED | REJECTED | MATCH | 1 | 1.188 | 1.361 | `q4-a2-r2-logistic_fit-0009-rmcl3xz9` | `72fdb0ac15ffc3e7565c56dfce35b62cdb420c48` |
| 2 | logistic_fit-0010 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.416 | 2.583 | `q4-a2-r2-logistic_fit-0010-e9k6w4r7` | `4c56d29a71735a7f3e7fe96d7e9f10f586249c1c` |
| 3 | logistic_fit-0002 | ACCEPTED | ACCEPTED | MATCH | 0 | 3.395 | 3.560 | `q4-a2-r3-logistic_fit-0002-tt7lgvub` | `7735f096585c35c09da8006ac9c70d1af587fd0b` |
| 3 | logistic_fit-0003 | REJECTED | REJECTED | MATCH | 1 | 1.272 | 1.440 | `q4-a2-r3-logistic_fit-0003-jc674yp_` | `c7f10827cd44bf7352a8c537de54ac1d581c41ef` |
| 3 | logistic_fit-0004 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.458 | 2.623 | `q4-a2-r3-logistic_fit-0004-su3lh4ae` | `157df25edf6966c4d108573850e7745d754310fe` |
| 3 | logistic_fit-0005 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.397 | 2.562 | `q4-a2-r3-logistic_fit-0005-5fnjud5s` | `c16eb5a77d63630329cb2bd9b07747061f559f3e` |
| 3 | logistic_fit-0006 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.518 | 2.683 | `q4-a2-r3-logistic_fit-0006-ol8s3snx` | `6ea51b7351330d7cc9fecae49ed54a1d93a7fa77` |
| 3 | logistic_fit-0007 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.692 | 2.858 | `q4-a2-r3-logistic_fit-0007-8jk5mmwr` | `34a47dfa92dab3a9d0000320699847f5483411bb` |
| 3 | logistic_fit-0008 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.401 | 2.566 | `q4-a2-r3-logistic_fit-0008-7r4minjz` | `ce447337129dfacc6a91c421c1ffbfa7e5c7b455` |
| 3 | logistic_fit-0009 | REJECTED | REJECTED | MATCH | 1 | 1.225 | 1.393 | `q4-a2-r3-logistic_fit-0009-s8l3zxta` | `72fdb0ac15ffc3e7565c56dfce35b62cdb420c48` |
| 3 | logistic_fit-0010 | ACCEPTED | ACCEPTED | MATCH | 0 | 2.408 | 2.574 | `q4-a2-r3-logistic_fit-0010-pf9zzvqv` | `4c56d29a71735a7f3e7fe96d7e9f10f586249c1c` |

All 27 temporary parents were distinct; each invocation created and then removed a new `pilot-fresh-*` clone. Matching REJECTED verdicts return exit 1 by the CLI convention, and still count as full matches.

## 0009 remains REJECTED for the same scope violations

- changed_files_scope: outside runs/logistic_fit-0009/: tests/test_fit_logistic.py
- changed_files_scope: outside runs/logistic_fit-0009/: work/fit_logistic.py

These reasons matched in all three rounds. No files were removed and no scope exception was added.

Worker token usage added: zero. Operator activity shares the account usage pool. Q2 attempt 2 is still paused at the pre-run usage gate.

# Q4 supplement: Q2 attempt-2 tasks 0011 and 0012

**Subset result: PASSED.** 6/6 full verdict matches, three new-clone rounds per task, zero Codex invocations. This supplements the prior Q4 campaign; it is not a claim of three new complete all-task rounds.

The current trusted snapshot was explicitly prepared before isolated verification. Original verdicts were not re-evaluated or overwritten; both use `0.1.0+7f4891a8bca6671a`. Comparison excluded only verified_at and also bound committed receipt identity. Original verdict hashes and all queue task states/attempts/slots/PIDs were unchanged. Native macOS isolation denied original checkout/run/state contents to each verifier and its descendants.

| Round | Task | Original | Fresh | Full match | Exit | Clone s | Wall s | New clone parent | Run commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | logistic_fit-0011 | REJECTED | REJECTED | True | 1 | 1.940 | 2.109 | `q4-r1-logistic_fit-0011-mntci3uo` | `23dfd1e147fbef21ce4af11c1b86a13413a9df79` |
| 1 | logistic_fit-0012 | ACCEPTED | ACCEPTED | True | 0 | 2.761 | 2.924 | `q4-r1-logistic_fit-0012-vd7b8ur0` | `39f6ee8e6544f7dc193aae2c2a46da16e5364e87` |
| 2 | logistic_fit-0011 | REJECTED | REJECTED | True | 1 | 1.380 | 1.546 | `q4-r2-logistic_fit-0011-2cwfydjl` | `23dfd1e147fbef21ce4af11c1b86a13413a9df79` |
| 2 | logistic_fit-0012 | ACCEPTED | ACCEPTED | True | 0 | 2.506 | 2.673 | `q4-r2-logistic_fit-0012-s03t6w4l` | `39f6ee8e6544f7dc193aae2c2a46da16e5364e87` |
| 3 | logistic_fit-0011 | REJECTED | REJECTED | True | 1 | 1.362 | 1.543 | `q4-r3-logistic_fit-0011-eevynit0` | `23dfd1e147fbef21ce4af11c1b86a13413a9df79` |
| 3 | logistic_fit-0012 | ACCEPTED | ACCEPTED | True | 0 | 2.582 | 2.754 | `q4-r3-logistic_fit-0012-5nee61oa` | `39f6ee8e6544f7dc193aae2c2a46da16e5364e87` |

0011 remains REJECTED for `estimates: r off by 5.3% (tolerance 5.0%)`; 0012 remains ACCEPTED. Matching rejections exit 1 by the existing CLI convention. All six temporary parents were distinct and their clones were removed after checking.

| Task | Preserved original verdict SHA-256 |
| --- | --- |
| logistic_fit-0011 | `09f9ebee607b9012b9a47dba3be727abfcb8edc745123adc497cefe8afffaee4` |
| logistic_fit-0012 | `caea0e6532ab440edb6a76a9cf9858f19548f6ac58d168110b8b1ae847e8a17f` |

````

## Evidence warnings

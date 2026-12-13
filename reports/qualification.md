# Pilot 0 qualification report

Generated: 2026-12-13T01:16:29.029Z

Qualification status comes from explicit manual results and fresh-clone audit records. Observed overlaps alone do not qualify Q2. Missing evidence is not a pass.

## Per-test metrics

| Test | Result | Evidence |
| --- | --- | --- |
| Q1 | NOT RUN | no recorded result |
| Q2 | NOT RUN | no recorded result |
| Q3 | NOT RUN | no recorded result |
| Q4 | NOT RUN | no current fresh-clone evidence |

Q2 observed attempt interval overlaps (seconds): not recorded
Q2 observed receipt execution overlaps (seconds): not recorded
Q3 recovery detection latency: not recorded. Recovery-to-retry delays (seconds): not recorded

Q4 fresh-clone checks: 0

| Task | Attempt | Verifier version | Epoch | Match | Clone commit | Duration s | Error |
| --- | --- | --- | --- | --- | --- | --- | --- |

## Per-run metrics

| Task | Attempt | Slot | Status | Verdict | Duration s | Wall s | Input tokens | Output tokens | Model | Human interventions (task total, manual) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TYPE-0001 | 0 | not recorded | rejected | not recorded | not recorded | not recorded | not recorded | not recorded | not recorded | not recorded |
| logistic_fit-0032 | 1 | 1 | completed | not recorded | 52.57511245799833 | 52.574 | 97331 | 1924 | gpt-5.6-luna | not recorded |
| logistic_fit-0033 | 1 | 1 | accepted | ACCEPTED | 50.04620829199848 | 50.046 | 64336 | 1939 | gpt-5.6-luna | not recorded |

Accepted rate (accepted / all tasks): 0.3333333333333333

## Usage and manual evidence

Dashboard allowance changes include operator usage on the same login; receipt token counts cover workers only.

## Evidence warnings

TYPE-0001: verifier code unavailable

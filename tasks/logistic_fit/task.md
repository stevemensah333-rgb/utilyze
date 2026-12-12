# Fit a logistic growth curve

Follow the rules in AGENTS.md at the repository root. Your task id is `{task_id}`.

The data is a CSV file with columns `t` and `N`, at `{input_path}`. It follows
N(t) = K / (1 + exp(-r * (t - t0))) plus Gaussian noise. Estimate K, r and t0
by least squares, with a standard error for each.

Fit with scipy.optimize.curve_fit, unweighted, with initial guess K0 = max(N), t0_0 = the t where N is closest to K0/2, r0 = 1.0, and maxfev ≥ 10000.
Use no parameter bounds: max(N) is a noisy observed maximum, not a lower bound for K.

Your tests will be run from the run directory with: python -m pytest tests -q. Make sure they pass that way before you finish.

1. Write a fitting script in `work/`. It reads the CSV and prints the estimates.
2. Write a pytest test in `tests/` that reruns the fit on the same CSV
   and checks that the estimates are finite and that the fitted curve describes the data.
3. Run the script with `"{python}"`.
4. Run the test with `"{python}" -m pytest tests -q` yourself, exactly from the run directory, before finishing.

Write only inside the current run directory. Use inputs and outputs at the locations given.
The CLI saves your final JSON to `result.json`. Report only numbers your script produced.

Your final message must be only the JSON object required by the output schema:
`task_id`, `status` (`completed`; `blocked` only as below; `in_progress` only for progress
messages, never the final message), `estimates` (`K`, `r`, `t0`, each with `value` and `stderr`), `script_path`, `test_path` (paths relative to the repository root)
and `notes`. For those two metadata fields use `runs/{task_id}/work/fit.py` and
`runs/{task_id}/tests/test_fit.py` (adjust filenames to yours).

Progress messages use status `in_progress` (null estimates, short note). Your final
message is the result JSON with status `completed`, sent after you have run your fit script
and your tests with `{python}`. Use `blocked` only as AGENTS.md says: after a command you ran
failed, quoting that command in `notes`.

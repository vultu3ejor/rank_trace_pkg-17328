# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_m1 | gpt-6.3-astra | 18754 / 673 | 17.682 s | edited 2 file(s) |
| 2 | blind_model_attempt_m2 | gpt-6.3-astra | 17719 / 1013 | 24.309 s | edited 3 file(s) |
| 3 | blind_model_attempt_m3 | gpt-6.3-astra | 20864 / 921 | 21.876 s | edited 2 file(s) |
| 4 | blind_model_attempt_m4 | gpt-6.3-astra | 20005 / 1285 | 30.117 s | edited 3 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 69.412 s | exit 0; Ran 75 tests in 44.507s | OK |

## Calibration Summary

- Total API-metered tokens consumed: `77342` input tokens, `3892` output tokens.
- Distinct files modified autonomously by the blind model: `10` (`environment/app/rank_trace_pkg/attribution.py, environment/app/rank_trace_pkg/context.py, environment/app/rank_trace_pkg/exemplars.py, environment/app/rank_trace_pkg/freshness.py, environment/app/rank_trace_pkg/ordering.py, environment/app/rank_trace_pkg/shortfall.py, environment/app/rank_trace_pkg/slices.py, environment/app/rank_trace_pkg/spans.py, environment/app/rank_trace_pkg/stats.py, environment/app/rank_trace_pkg/versions.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`8596` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 0` (`exit 0; Ran 75 tests in 44.507s | OK`).

# Task 05.1 — Reliability audit and handover

Completed on 2026-12-12 in the Desktop checkout of `vybe-intelligence`. The branch was `main` at `47e782b`, with uncommitted Task 05.1 changes. The FastAPI backend and forecasting routes are operational.

## Recovered work

Claude had completed the Task 05 forecasting engine and left working reliability schemas, warning rules, example responses, the LF portability fix, tests and a completed independent synthetic evaluation. The evaluation JSON contained the run timestamp, protocol, provenance and all results. The handover lacked a final report and fresh verification from this checkout.

Codex verified the inherited work, corrected reliability for conservative rankings at 95%, regenerated the affected API examples, and recorded the completed independent run explicitly. The frozen holdout evaluates the conservative ordering at 80%. A 95% request still returns ranked artists and now reports `evaluation_unavailable` with `no_holdout_ranking_record_for_interval_level`. Ranking metadata describes the eligible holdout catalog at the standard activity floor, including when a request filters the catalog. A regression test covers the 95% case. The API defaults, ranking computation and model output are unchanged.

## Dataset, artifacts and Windows portability

- The canonical dataset passed manifest validation and all four SHA-256 hashes matched [Task 05](TASK05_REPORT.md). Seed `20261212`, 120 fictional artists, 21,600 observations, 180 daily records per artist from 2025-01-01 to 2025-06-29, and eight private profiles.
- All 13 manifest-linked forecasting files passed the production checksum mechanism. All four XGBoost/ridge pairs and the serving snapshot loaded. The frozen holdout prediction file contained 124,800 rows. The selected model remains `ensemble_ets_xgboost` with a 50/50 split. No retraining, recalibration, re-selection or canonical holdout changes occurred.
- `.gitattributes` protects `data/synthetic/**` and `artifacts/forecasting/**` with `-text`. Git reported the attribute for all 20 tracked paths. Their bytes matched HEAD and a temporary checkout of those paths with command-local `core.autocrlf=true`. No global settings changed.

## Reliability and historical cutoffs

- Forecast responses expose `reliability.input_data_status`, `historical_accuracy`, `interval_calibration`, `historical_ranking`, `evidence_timing` and `reliability_warnings`. The forecast's `horizon_days` provides the evaluation horizon. The historical blocks carry evaluation counts, WAPE, macro WAPE, MASE, directional accuracy, nominal interval level, empirical coverage and relative width where applicable.
- `synthetic_validation_only` is unconditional. `evaluation_unavailable` marks missing or inapplicable evidence. `limited_evaluation_origins` requires available evidence from fewer than three origins. `wide_prediction_interval` applies when the forecast's mean daily relative width is at least 1. `weak_historical_breakout_precision` requires a measured Precision@10 below the best descriptive reference. `experimental_long_horizon` applies at 30 days.
- On 2025-04-01, the request used local training through that cutoff and exposed neither calibrated intervals nor holdout figures. On 2025-06-28, the service used the May 30 global fit and showed forecast intervals from frozen development calibration, with holdout numbers withheld. On 2025-06-29, the holdout figures became visible. HTTP and regression tests verified these cases. No private evaluation labels are exposed.

## Independent synthetic evaluation

Claude completed the recorded run in 113.0 seconds on 2026-12-12. Codex reused it after verifying the stored protocol hash, canonical and independent dataset hashes, artifact hashes, May 30 training cutoff, forecast origins, and metrics and counts for all eight candidates at each horizon. The independent seed was `20261213`. Both metrics used all 120 artists with 100% forecast coverage. Origins were May 30, June 6, June 13 and June 20 for 7 days, the first three for 14 days, and May 30 for 30 days.

| Metric | Days | Paths per model | WAPE | MASE | Naive MASE | Moving average MASE | Directional accuracy | 80% daily coverage | Spearman | Precision@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Streams | 7 | 480 | 0.104 | 1.069 | 1.698 | 1.384 | 61.7% | 82.3% | 0.550 | 0.325 |
| Streams | 14 | 360 | 0.116 | 1.245 | 1.855 | 1.644 | 61.1% | 85.9% | 0.597 | 0.333 |
| Streams | 30 | 120 | 0.138 | 1.668 | 1.762 | 1.791 | 55.0% | 88.8% | 0.559 | 0.200 |
| Listeners | 7 | 480 | 0.106 | 1.059 | 1.690 | 1.368 | 64.0% | 81.6% | 0.575 | 0.275 |
| Listeners | 14 | 360 | 0.118 | 1.227 | 1.841 | 1.623 | 60.0% | 85.3% | 0.620 | 0.333 |
| Listeners | 30 | 120 | 0.139 | 1.624 | 1.748 | 1.764 | 55.8% | 88.5% | 0.559 | 0.000 |

Forecast figures are for the selected ensemble. Ranking columns are for predicted end-block growth. At 30 days, momentum reached Precision@10 of 0.500 for streams and 0.400 for listeners in the independent run. The separate canonical holdout remains unchanged, with 30-day streams predictive Precision@10 of 0.000.

This tests transfer to a second seed of the same generator, with shared regime shapes and timing and one 30-day origin. It provides synthetic evidence only. The independent 30-day streams 95% band had mean relative width of 5.39. See the [complete results](docs/forecasting_independent_evaluation.json) and [protocol and analysis](docs/forecasting_generalization.md).

## Verification

| Check | Result |
| --- | --- |
| `uv sync --locked` and `uv run --locked python -m scripts.validate_dataset` | Passed with the vendored Windows executable |
| `ruff check .`, `ruff format --check .` | Passed, 128 Python files already formatted |
| `pytest -v` | **222 passed**, 209 baseline plus 12 inherited Task 05.1 cases and 1 new case, in 41.51 s. One existing Starlette/HTTPX deprecation warning |
| Loopback HTTP | All 11 forecast examples matched exactly. Health, dataset summary, Trend DNA, Breakout, Lifecycle, Swagger, ReDoc and OpenAPI returned 200. Four expected 404/422 responses, the historical cutoffs, both conservative interval levels and opt-in forecasting telemetry were verified |
| TypeScript | `tsc --strict --noEmit` passed against live forecasting and telemetry payloads |

The temporary HTTP server was stopped. Existing servers were left alone. [Development instructions](docs/development.md) cover portable `uv`, the vendored `.tools\uv.exe` and a unique writable `--basetemp` for pytest on Windows.

## Integration and files

- Frontend contract and examples live in [OpenAPI](integration/openapi.json), [TypeScript types](integration/types.ts), the [integration guide](integration/README.md) and [examples](integration/examples/). Use `horizon_days=14` provisionally for discovery and `interval_level=80` for the default visualization. Keep 30 days available with its experimental and evidence warnings.
- Task 05.1 added `app/intelligence/forecasting/reliability.py`, `tests/test_forecasting_reliability.py`, `scripts/evaluate_forecasting_independent.py`, `docs/forecasting_generalization.md`, `docs/forecasting_independent_evaluation.json` and this report.
- It modified `.gitattributes`, `.gitignore`, `AGENTS.md`, `README.md`, `app/intelligence/forecasting/{intervals,responses}.py`, `app/schemas/forecasting.py`, `docs/{development,disclosures,forecast_uncertainty,forecasting,forecasting_methodology,integration}.md`, `integration/{README.md,openapi.json,types.ts}` and seven integration examples. `CLAUDE.md` and both project-specific Claude skills were preserved.
- Remaining work after preliminary judging includes historical catalog latency optimization, deeper interval analysis, full fresh-environment reproducibility, and any evaluation beyond the current synthetic generator. No training or new model families were added. Task 06 has not started.

Suggested commit message `fix: audit forecast reliability and complete Task 05.1 handover`. No commit or push was made.

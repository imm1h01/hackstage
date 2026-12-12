# Task 05 — Adaptive Predictive Music Intelligence Engine: full engineering report

Repository: `vybe-intelligence` (branch `main`). Report date: 2026-12-12.
Status: implemented and verified locally. **Nothing has been committed or pushed.** Task 06 has not been started.

All data in this project is synthetic. Every accuracy, coverage and ranking figure below describes the committed synthetic dataset only and is not an estimate of real-world forecasting performance.

---

## 1. Initial repository state

| Item | State before Task 05 |
| --- | --- |
| Branch / HEAD | `main` at `30197a5` "Task 04 - Completed" (earlier: `bde2966` Task 03, `e4125b4` Task 02, `46c6e36` Task 01) |
| Service | Backend-only FastAPI service: dataset API, Trend DNA, Breakout Intelligence, Lifecycle, opt-in telemetry |
| Forecasting | None |
| Tests | 137 passed, 1 warning (Starlette deprecation). Pytest only ran with `--basetemp`: the default temp directory raised `PermissionError [WinError 5]` |
| Dataset validation | Passed (`scripts.validate_dataset`) |
| Ruff | Check and format clean, 85 files |
| Tooling | uv not on PATH; vendored `.tools\uv.exe` used for every command |

Dataset audited: 120 fictional artists, 2025-01-01 to 2025-06-29 (180 days), daily `streams`, `listeners`, `saves`, no zero values (streams 127–13,445), weekly pattern, eight private behaviour profiles stored separately in `evaluation.parquet`, generator seed 20261212.

Canonical checksums recorded at the start (and confirmed unchanged at the end):

| File | SHA-256 |
| --- | --- |
| `artists.json` | `379860bee2fee78211a14e4e40a86d55c57c66ea4a26a882285c858d564095af` |
| `evaluation.parquet` | `7d79c934e85d60336aab9569ae322a07a556f31f008bc8a922e0e9108d0769e6` |
| `manifest.json` | `2544374459f56745666654a39016f3f5580e9ca08270e304079c0d252f16a99f` |
| `metrics.parquet` | `1a4db531b3212274e0dd79248ec7f05e2c9e00ee649eb20c0ee3d0f785a36ea3` |

## 2. Claude Code handover changes

- `CLAUDE.md`: imports `@AGENTS.md`; notes on the vendored `uv.exe`, `--basetemp`, `PYTHONIOENCODING=utf-8`, never refitting selection/calibration/ensemble weights on the holdout, regenerating artifacts only through `scripts/train_forecasting.py`, and pointers to the skills.
- `.claude/skills/time-series-validation/SKILL.md`: point-in-time features, purged chronological training, frozen selection and calibration, holdout rules.
- `.claude/skills/backend-verification/SKILL.md`: the verification checklist (sync, dataset, Ruff, pytest, contracts, live HTTP, TypeScript, telemetry, disclosures).
- `AGENTS.md`: one new rule on causal forecasting origins, development-only selection, single frozen holdout evaluation and labelling forecasts as experimental predictions.
- No third-party agents or plugins were installed; `.claude/` contains only the two skill files.

## 3. Work log (chronological)

1. **Audit.** Read AGENTS.md, README, pyproject, CI, development docs, app wiring, dataset loader, Trend DNA, Breakout, Lifecycle, telemetry, schemas, integration kit generator, benchmark scripts and existing tests. Established the 137-test baseline and dataset validation.
2. **Measured building blocks** to plan the design: Trend DNA ≈ 4 ms per call, lifecycle timeline ≈ 33 ms per artist, ETS fit 13–44 ms per configuration (all on mains power).
3. **Dependencies.** `uv add statsmodels xgboost` (lockfile updated).
4. **Engine.** Wrote the forecasting package (17 modules), schemas, router, training/evaluation scripts and unit tests.
5. **Smoke run** (`--fast`, 16 artists, streams only, separate output dir): end to end in 2 min 24 s. It exposed a methodology problem: with a single global log-scale quantile, the conservative ranking was almost a monotone transform of expected growth (identical ranking metrics). Switched to volatility-normalised conformal residuals and bumped the calibration version.
6. **Bugs fixed during development:**
   - Walrus-style filters silently dropped legitimate zero values (WAPE 0.0, growth 0.0) → explicit `is not None` checks.
   - Candidate generation short-circuited every model when the latest observation was missing → each model now handles it itself.
   - Worker processes spammed Starlette deprecation warnings because scripts imported `ROOT` from the integration-kit module → `ROOT` defined locally.
   - Ridge `nanmedian` "All-NaN slice" warning → suppressed locally in `fit_ridge`.
   - FastAPI included routers lack `.path` on `app.routes` → tests use OpenAPI paths.
7. **Canonical training run** (all 120 artists, both metrics, 4 workers, 4 XGBoost threads): 564.6 s training + 41.4 s holdout, exit 0.
8. **Verification found and fixed:**
   - The runtime label-isolation test guard matched the artifact folder name `evaluation/` instead of the private `evaluation.parquet` → narrowed, plus a column check on the holdout predictions file.
   - **Point-in-time leak in metadata:** a forecast at an early `as_of` (e.g. 2025-04-01) displayed final-holdout scores and holdout interval coverage computed from later data. Now withheld unless `as_of` ≥ last holdout target date, with warning `holdout_evaluation_postdates_as_of`.
   - Ambiguous growth definition text ("… ending at as_of - 1") reworded to `100 × (A / B − 1)`.
9. **Performance.** A cold predictive ranking took ~16 s (120 live forecasts; profiling showed ETS ≈ 60 %, lifecycle timeline ≈ 25 %). Added a checksum-bound **serving snapshot** for the dataset end (computed offline by the same service code) and serialised historical catalog computations. Cold latest-date ranking fell to under a second.
10. **Integration kit, API tests, ranking tests, TypeScript types, docs.**
11. **Benchmark** over a temporary loopback server; strict TypeScript check.
12. **Label isolation tightening:** removed the per-profile breakdown (derived from private labels) from the runtime-loaded `report.json`; it now exists only in `docs/forecasting_evaluation.json`. Re-ran the evaluation from frozen artifacts — every result reproduced identically.
13. **Checksum robustness:** `core.autocrlf=true` would rewrite JSON artifacts to CRLF on a Windows clone and break their checksums → `.gitattributes` rule `artifacts/forecasting/** -text`.
14. **Final checks:** sync, dataset validation, checksums, Ruff, full pytest.

Environment note: during the second half of the session the laptop ran on **battery** (Balanced plan, status "discharging"), which made computation roughly 4× slower than earlier measurements. Training ran before that; the benchmarks ran on battery.

## 4. P0 / P1 / P2 completion

| # | Item | Status |
| --- | --- | --- |
| P0-1 | Repository handover audit | Done |
| P0-2 | Existing tests and dataset validation | Done (137 baseline, validation passed) |
| P0-3 | Point-in-time forecasting features | Done (53 features, poisoned-future test) |
| P0-4 | Mandatory naive baselines | Done (naive, seasonal naive, moving average, robust trend) |
| P0-5 | ETS / damped Holt | Done (ETS with AICc over ANN, AAdN, ANA, AAdA) |
| P0-6 | Chronological backtesting | Done (11 weekly rolling origins, purged training) |
| P0-7 | Evaluation metrics | Done (MAE, RMSE, WAPE, macro WAPE, MASE, median MASE, bias, directional accuracy, coverage) |
| P0-8 | Genuine pooled XGBoost | Done — trained and served, no blocker |
| P0-9 | Selection on development validation | Done |
| P0-10 | 7, 14, 30-day horizons | Done |
| P0-11 | Experimental prediction intervals | Done (80 %, 95 %) |
| P0-12 | Individual forecast endpoint | Done |
| P0-13 | Mathematical and leakage tests | Done |
| P0-14 | Reproducible training scripts | Done |
| P0-15 | Frontend contracts and verified examples | Done |
| P1-16 | Predictive opportunity rankings | Done |
| P1-17 | Comparison with Breakout scoring | Done |
| P1-18 | Model leaderboard | Done |
| P1-19 | Ensemble when justified | Done (justified by development results) |
| P1-20 | Artifact persistence | Done |
| P1-21 | Final holdout evaluation | Done |
| P1-22 | Forecast telemetry | Done |
| P1-23 | Additional target metrics | Done (`listeners`) |
| P2-24 | ARIMA / SARIMA | Not done |
| P2-25 | Additional statistical candidates | Not done |
| P2-26 | Independent synthetic evaluation dataset | Not done |
| P2-27 | Advanced uncertainty methods | Not done |
| P2-28 | Additional performance optimisation | Partly: serving snapshot and bounded historical catalog computation |
| P2-29 | Calibrated breakout classifier | Not done |

## 5. Files created and modified

### Created

**Forecasting package** `app/intelligence/forecasting/`:

| File | Purpose |
| --- | --- |
| `__init__.py` | Package docstring |
| `config.py` | Versions, constants, model and metric specs, XGBoost search space, split plan |
| `baselines.py` | Naive, seasonal naive, moving average, damped robust trend; `ModelFailure` |
| `statistical.py` | ETS fitting with AICc selection and explicit failures |
| `features.py` | 53 point-in-time features and design matrices |
| `machine_learning.py` | Ridge (JSON-serialisable), XGBoost training and prediction |
| `candidates.py` | Builds every candidate path for one series, ensemble combination |
| `store.py` | Offline feature store and purged training design |
| `backtest.py` | Parallel rolling-origin backtesting, evaluation, calibration tables (offline only) |
| `evaluation.py` | Metrics and summaries |
| `intervals.py` | Normalised split-conformal quantiles and bounds |
| `selection.py` | Selection rule, weight validation |
| `ranking.py` | Rank statistics and ranking metrics |
| `artifacts.py` | Manifest model, checksum verification, model save/load, compatibility checks |
| `snapshot.py` | Serving snapshot format, binding and encode/decode |
| `service.py` | Runtime `ForecastService`, artifact bundle, cache, fallback chain |
| `responses.py` | Builds every public payload |

**API and schemas:** `app/schemas/forecasting.py`, `app/api/intelligence/forecasting.py`.

**Scripts:** `scripts/train_forecasting.py`, `scripts/evaluate_forecasting.py`, `scripts/benchmark_forecasting.py`.

**Tests (9 files, 72 tests):** `test_forecasting_api.py` (28), `test_forecasting_no_leakage.py` (7), `test_predictive_rankings.py` (6), `test_forecasting_models.py` (6), `test_forecasting_metrics.py` (6), `test_forecasting_baselines.py` (6), `test_forecasting_intervals.py` (5), `test_forecasting_selection.py` (4), `test_forecasting_features.py` (4).

**Artifacts:** `artifacts/forecasting/` (section 23).

**Docs:** `docs/forecasting.md`, `docs/forecasting_methodology.md`, `docs/model_selection.md`, `docs/forecast_uncertainty.md`, `docs/forecasting_evaluation.json`, `docs/forecasting_benchmarks.json`.

**Integration examples (11):** `forecast_7d.json`, `forecast_14d.json`, `forecast_30d.json`, `forecast_listeners.json`, `forecast_point_in_time.json`, `forecast_evaluation.json`, `forecasting_models.json`, `forecasting_leaderboard.json`, `forecasting_definitions.json`, `forecasting_summary.json`, `predictive_breakout_rankings.json`.

**Handover:** `CLAUDE.md`, two skill files. This report: `TASK05_REPORT.md`.

### Modified

| File | Change |
| --- | --- |
| `app/main.py` | Creates `ForecastService`, includes the forecasting router, passes it to telemetry |
| `app/core/config.py` | `forecast_artifact_dir` setting (`FORECAST_ARTIFACT_DIR`) |
| `app/core/telemetry.py` | Forecast operations, outcome counters, artifact status, load time, active models |
| `app/schemas/telemetry.py` | Five new `TelemetrySummary` fields |
| `app/api/intelligence/telemetry.py` | Merges forecasting cache summaries |
| `pyproject.toml`, `uv.lock` | statsmodels and xgboost |
| `scripts/generate_integration_kit.py` | `FORECAST_EXAMPLES`, `ALL_EXAMPLES` |
| `integration/openapi.json` | Regenerated (7 new paths, 36 new schemas) |
| `integration/types.ts` | Forecasting types and telemetry fields |
| `integration/README.md` | Forecasting section, table rows, fetch helpers |
| `integration/examples/telemetry_summary.json` | Regenerated |
| `README.md`, `AGENTS.md`, `.env.example`, `.gitattributes` | Status, endpoints, stack, commands; forecasting rule; commented env var; artifact EOL rule |
| `docs/development.md`, `disclosures.md`, `integration.md`, `methodology.md`, `telemetry.md` | Forecasting artifacts and commands; libraries, AI assistance, references; endpoint list; links; telemetry fields |

**Contract compatibility:** a structural comparison of the new and previous `openapi.json` found no removed or changed existing paths and no changed existing schemas except the additive fields on `TelemetrySummary`. All 26 previous example files are byte-identical apart from `telemetry_summary.json`.

## 6. Dependencies added

| Package | Version | Why |
| --- | --- | --- |
| statsmodels | 0.15.0 | ETS state space models |
| xgboost | 3.4.1 | Pooled gradient-boosted model |

Transitive: scipy 1.18.1, pandas 3.1.2, patsy, formulaic, narwhals, python-dateutil, tzdata, wrapt, interface-meta, and on Linux only `nvidia-nccl-cu13` (≈206 MB wheel, pulled by XGBoost's Linux wheel; not needed for CPU training). No PyTorch, TensorFlow, GPU requirement, Redis, PostgreSQL, Celery or external hosting.

## 7. Forecasting models implemented

| Model ID | Family | Complexity | Description |
| --- | --- | --- | --- |
| `naive` | baseline | 0 | Repeats the last valid observation |
| `seasonal_naive` | baseline | 1 | Repeats the last observed 7-day cycle |
| `moving_average_7` | baseline | 2 | Mean of the last 7 days (≥ 4 valid) |
| `robust_trend` | baseline | 3 | 28-day Theil–Sen slope on log1p, damped φ = 0.97, anchored at the 7-day mean, capped ±log 3 |
| `ets` | statistical | 4 | statsmodels `ETSModel` on log1p |
| `ridge_global` | machine learning | 5 | Pooled direct ridge regression |
| `xgboost_global` | machine learning | 6 | Pooled direct gradient-boosted trees |
| `ensemble_ets_xgboost` | ensemble | 7 | Fixed equal-weight mean of ETS and XGBoost paths |

Fallback chain at runtime: preferred model → `ets` → `seasonal_naive` → `moving_average_7` → `naive`. Pre-declared default before selection evidence exists: `ets`.

## 8. Model configurations

- **ETS:** last 120 days on log1p; needs ≥ 28 days and ≤ 10 % missing (interpolated); additive errors; configurations ANN, AAdN, ANA, AAdA fitted with `maxiter=200`; lowest finite AICc wins; constant series and unstable forecasts (> 10× history max) fail explicitly.
- **Ridge:** penalty 10, median imputation, standardisation, output clipped to the training target range; stored as JSON.
- **XGBoost:** `reg:squarederror`, `hist`, learning rate 0.05, subsample 0.8, colsample 0.8, λ 1, max_bin 256, **max_depth 5, min_child_weight 50, 300 rounds** (chosen from the two pre-declared configurations), 4 training threads, 1 inference thread, seed 20261212; stored in native UBJSON.
- **Target for pooled models:** `log1p(y[T+h]) − log1p(mean7_T)` for steps h = 1..30, clipped to the training range, mapped back with `expm1`.
- **Ensemble:** weights 0.5 / 0.5, declared before any evaluation, never fitted.

ETS configurations actually chosen across all development fits — streams: ANN 214, AAdN 6, ANA 528, AAdA 572; listeners: ANN 216, AAdN 5, ANA 536, AAdA 563.

## 9. Forecasting input features (53, schema `forecast-features-1.0.0`)

- **Series (21):** `log_level`, `lag_1`, `lag_2`, `lag_3`, `lag_7`, `lag_14`, `lag_28`, `mean_14`, `mean_28`, `previous_week_mean`, `growth_7`, `growth_14`, `growth_28`, `volatility_7`, `volatility_28`, `robust_dispersion_28`, `min_28`, `max_28`, `slope_14`, `slope_28`, `drawdown`.
- **Trend DNA raw values (9):** momentum, acceleration, consistency, virality, engagement quality, audience loyalty proxy, growth sustainability, trend persistence, anomaly score (30-day window, cutoff = origin).
- **Lifecycle (20):** 10 state one-hots (emerging, rising, accelerating, viral, peak, stable, declining, recovery, dormant, uncertain), candidate-differs flag, days in state, short/medium/long slope, acceleration, growth %, residual dispersion, positive and negative persistence.
- **Step (3):** step, target weekday, same-weekday value from the last observed week.

No behaviour-profile label is a feature (enforced by test).

## 10. Training sample counts

| Quantity | Count |
| --- | --- |
| Pooled training rows, cutoff 2025-05-30 (used for holdout) | 387,000 per metric |
| Pooled training rows, cutoff 2025-06-29 (latest serving) | 495,000 per metric |
| Full offline training design | 495,000 rows × 53 features per metric |
| Development evaluation cells per metric (7 / 14 / 30 d) | 1,320 / 1,200 / 840 artist-forecasts |
| Holdout evaluation cells per metric (7 / 14 / 30 d) | 480 / 360 / 120 artist-forecasts |
| Calibration residuals per step | 1,320 for steps 1–7, falling to 840 at step 30 |
| End-block calibration samples (7 / 14 / 30 d) | 1,320 / 1,200 / 840 |
| Serving snapshot entries | 240 (120 artists × 2 metrics) |

## 11. Chronological split

| Part | Dates |
| --- | --- |
| Feature warm-up | 2025-01-01 to 2025-01-28 (first origin needs a 28-day lag) |
| Development origins (weekly) | 2025-03-14, 03-21, 03-28, 04-04, 04-11, 04-18, 04-25, 05-02, 05-09, 05-16, 05-23 |
| Development target limit | 2025-05-30 (selection and calibration cutoff) |
| Origins used per horizon | 7 d: all 11; 14 d: first 10; 30 d: first 7 |
| Holdout origins | 7 d: 05-30, 06-06, 06-13, 06-20; 14 d: 05-30, 06-06, 06-13; 30 d: 05-30 |
| Holdout targets | 2025-05-31 to 2025-06-29 |
| Pooled model used for holdout | trained on targets ≤ 2025-05-30 |

## 12. Leakage prevention

1. Every feature for origin T uses only observations dated ≤ T (Trend DNA filters to the cutoff; the lifecycle engine is a forward pass, verified equal to a cutoff-specific computation).
2. Pooled training rows are purged by target date (`origin + step ≤ cutoff`); at runtime the latest model with `training_cutoff ≤ as_of` is used.
3. Model choice, XGBoost configuration and interval calibration use development targets ≤ 2025-05-30 only; the holdout was scored once from frozen files (a later re-run from the same frozen files reproduced it exactly).
4. Before 2025-05-30 the service ignores selection and calibration evidence (ETS default, no intervals). Holdout scores and holdout coverage appear only when `as_of` ≥ 2025-06-29.
5. Runtime reads only the three public dataset files and never `evaluation.parquet`.
6. Behaviour profiles are joined to errors offline only, and only in `docs/forecasting_evaluation.json`.

Tests enforcing this (`tests/test_forecasting_no_leakage.py` and others):
- Feature-store design equals serving design for the same artist and cutoff.
- Poisoned future: replacing all values after the cutoff with extreme numbers leaves forecasts identical (both metrics, all horizons, two cutoffs).
- Served artifacts respect `as_of`.
- Selection and calibration sample counts equal 120 × eligible development origins; training row counts match the purge formula.
- The service runs from a directory without `evaluation.parquet`, and `pl.read_parquet` is guarded against it; responses equal the canonical ones.
- Only `app/dataset.py` references the label file; no artifact JSON key mentions profiles.
- Snapshot replay equals live computation exactly.

## 13–14. Evaluation metrics for every model and horizon (final holdout)

Lower MAE, RMSE, WAPE and MASE are better. MASE divides error by the artist's mean one-day change up to the origin (macro average over artist-forecasts). Directional accuracy compares the predicted and actual end-block direction (up / flat ±5 % / down). Sorted by MASE.

### Streams

| Model | H | MAE | RMSE | WAPE | MASE | Dir. acc. |
| --- | --- | --- | --- | --- | --- | --- |
| ensemble_ets_xgboost | 7 | 276 | 446 | 0.100 | 1.060 | 0.585 |
| xgboost_global | 7 | 296 | 481 | 0.107 | 1.170 | 0.565 |
| ets | 7 | 305 | 492 | 0.110 | 1.177 | 0.552 |
| moving_average_7 | 7 | 373 | 612 | 0.135 | 1.420 | 0.481 |
| seasonal_naive | 7 | 437 | 729 | 0.158 | 1.581 | 0.481 |
| naive | 7 | 450 | 705 | 0.162 | 1.655 | 0.423 |
| robust_trend | 7 | 437 | 764 | 0.158 | 1.709 | 0.517 |
| ridge_global | 7 | 425 | 677 | 0.153 | 1.725 | 0.392 |
| ensemble_ets_xgboost | 14 | 313 | 506 | 0.113 | 1.218 | 0.606 |
| xgboost_global | 14 | 336 | 552 | 0.121 | 1.358 | 0.503 |
| ets | 14 | 365 | 629 | 0.131 | 1.461 | 0.622 |
| moving_average_7 | 14 | 439 | 713 | 0.158 | 1.680 | 0.361 |
| seasonal_naive | 14 | 484 | 808 | 0.174 | 1.788 | 0.361 |
| ridge_global | 14 | 450 | 722 | 0.162 | 1.824 | 0.500 |
| naive | 14 | 484 | 752 | 0.174 | 1.832 | 0.442 |
| robust_trend | 14 | 587 | 1041 | 0.211 | 2.386 | 0.558 |
| ensemble_ets_xgboost | 30 | 382 | 635 | 0.138 | 1.577 | 0.600 |
| xgboost_global | 30 | 380 | 633 | 0.137 | 1.608 | 0.475 |
| naive | 30 | 492 | 738 | 0.177 | 1.767 | 0.442 |
| moving_average_7 | 30 | 442 | 697 | 0.159 | 1.788 | 0.433 |
| seasonal_naive | 30 | 485 | 765 | 0.175 | 1.912 | 0.433 |
| ridge_global | 30 | 535 | 869 | 0.193 | 2.243 | 0.342 |
| ets | 30 | 529 | 1011 | 0.191 | 2.433 | 0.658 |
| robust_trend | 30 | 694 | 1351 | 0.250 | 3.261 | 0.625 |

Always-flat directional accuracy for reference: 0.481 (7 d), 0.361 (14 d), 0.433 (30 d).

### Listeners

| Model | H | MAE | RMSE | WAPE | MASE | Dir. acc. |
| --- | --- | --- | --- | --- | --- | --- |
| ensemble_ets_xgboost | 7 | 186 | 304 | 0.101 | 1.037 | 0.571 |
| xgboost_global | 7 | 194 | 317 | 0.106 | 1.113 | 0.573 |
| ets | 7 | 205 | 336 | 0.111 | 1.157 | 0.562 |
| moving_average_7 | 7 | 252 | 419 | 0.137 | 1.395 | 0.496 |
| seasonal_naive | 7 | 296 | 502 | 0.161 | 1.561 | 0.496 |
| naive | 7 | 303 | 484 | 0.164 | 1.626 | 0.421 |
| ridge_global | 7 | 277 | 445 | 0.150 | 1.631 | 0.429 |
| robust_trend | 7 | 295 | 521 | 0.160 | 1.674 | 0.523 |
| ensemble_ets_xgboost | 14 | 210 | 343 | 0.113 | 1.191 | 0.619 |
| xgboost_global | 14 | 217 | 355 | 0.117 | 1.275 | 0.514 |
| ets | 14 | 246 | 430 | 0.133 | 1.434 | 0.611 |
| moving_average_7 | 14 | 296 | 487 | 0.160 | 1.649 | 0.372 |
| ridge_global | 14 | 292 | 471 | 0.158 | 1.726 | 0.506 |
| seasonal_naive | 14 | 328 | 555 | 0.177 | 1.764 | 0.372 |
| naive | 14 | 328 | 517 | 0.177 | 1.803 | 0.439 |
| robust_trend | 14 | 396 | 705 | 0.214 | 2.334 | 0.564 |
| xgboost_global | 30 | 240 | 389 | 0.130 | 1.501 | 0.517 |
| ensemble_ets_xgboost | 30 | 255 | 427 | 0.138 | 1.536 | 0.583 |
| naive | 30 | 333 | 512 | 0.181 | 1.740 | 0.442 |
| moving_average_7 | 30 | 294 | 465 | 0.159 | 1.751 | 0.442 |
| seasonal_naive | 30 | 325 | 514 | 0.176 | 1.885 | 0.442 |
| ridge_global | 30 | 351 | 566 | 0.190 | 2.159 | 0.325 |
| ets | 30 | 354 | 685 | 0.192 | 2.323 | 0.625 |
| robust_trend | 30 | 457 | 876 | 0.248 | 3.148 | 0.625 |

Always-flat directional accuracy: 0.496 (7 d), 0.372 (14 d), 0.442 (30 d).

Selected-model extras: median MASE 0.879 / 0.981 / 1.010 (streams) and 0.867 / 0.979 / 1.045 (listeners); macro WAPE 0.114 / 0.129 / 0.151 (streams) and 0.114 / 0.128 / 0.152 (listeners); percentage bias +0.4 % / +1.5 % / +3.8 % (streams) and +0.2 % / +1.4 % / +3.9 % (listeners). Bias for every model is in `docs/forecasting_evaluation.json`.

## 15. Comparison against naive baselines

Skill = 1 − selected MASE / naive MASE (holdout).

| Metric | H | Selected | Naive | Seasonal naive | Skill vs naive | Skill vs seasonal naive |
| --- | --- | --- | --- | --- | --- | --- |
| streams | 7 | 1.060 | 1.655 | 1.581 | 36.0 % | 33.0 % |
| streams | 14 | 1.218 | 1.832 | 1.788 | 33.5 % | 31.9 % |
| streams | 30 | 1.577 | 1.767 | 1.912 | 10.8 % | 17.5 % |
| listeners | 7 | 1.037 | 1.626 | 1.561 | 36.2 % | 33.6 % |
| listeners | 14 | 1.191 | 1.803 | 1.764 | 33.9 % | 32.5 % |
| listeners | 30 | 1.536 | 1.740 | 1.885 | 11.7 % | 18.5 % |

These are relative error reductions on synthetic data, not accuracy percentages.

## 16. Prediction interval coverage and calibration

Method: normalised split-conformal. Absolute log1p residuals from development forecasts are divided by each artist's volatility scale `max(volatility_28, 0.02)` at the origin; per step, the finite-sample quantile at rank ⌈(n+1)·level⌉ is taken and made non-decreasing across steps; bounds are `expm1(log1p(point) ± q × scale)`. A separate end-block quantile gives the growth range. Frozen in `calibration.json` (version `split-conformal-normalized-log-1.0.0`).

Selected model, final holdout (daily coverage / end-block coverage / mean width relative to mean actual):

| Metric | H | 80 % daily | 80 % block | 80 % width | 95 % daily | 95 % block | 95 % width |
| --- | --- | --- | --- | --- | --- | --- | --- |
| streams | 7 | 0.820 | 0.831 | 0.38 | 0.969 | 0.981 | 0.74 |
| streams | 14 | 0.859 | 0.917 | 0.52 | 0.979 | 0.994 | 1.48 |
| streams | 30 | 0.897 | 0.817 | 0.76 | 0.995 | 1.000 | 4.30 |
| listeners | 7 | 0.816 | 0.810 | 0.38 | 0.969 | 0.985 | 0.74 |
| listeners | 14 | 0.857 | 0.919 | 0.51 | 0.979 | 0.994 | 1.46 |
| listeners | 30 | 0.895 | 0.833 | 0.75 | 0.995 | 1.000 | 3.97 |

Calibration samples: 1,320 per step for steps 1–7, down to 840 at step 30; end block 1,320 / 1,200 / 840. Near nominal at 7 days; over-covering (too wide) at 14 and 30 days.

## 17. Selected models and rationale

Rule `dev-macro-mase-1pct-simplest-1.0.0`: lowest development macro MASE among candidates with ≥ 95 % coverage; any candidate within 1 % of the best yields to the simplest; ties by complexity then ID. Scope: global per metric and horizon (per-artist selection rejected: at most 11 origins per artist).

Development macro MASE:

| Model | Streams 7 | 14 | 30 | Listeners 7 | 14 | 30 |
| --- | --- | --- | --- | --- | --- | --- |
| naive | 1.787 | 2.263 | 2.988 | 1.764 | 2.227 | 2.927 |
| seasonal_naive | 2.043 | 2.455 | 3.038 | 2.016 | 2.417 | 2.976 |
| moving_average_7 | 1.917 | 2.294 | 2.887 | 1.885 | 2.251 | 2.821 |
| robust_trend | 2.327 | 3.142 | 4.863 | 2.291 | 3.089 | 4.765 |
| ets | 1.362 | 1.942 | 2.877 | 1.338 | 1.890 | 2.770 |
| ridge_global | 1.988 | 2.365 | 3.214 | 1.888 | 2.188 | 2.901 |
| xgboost_global | 1.468 | 1.845 | 2.843 | 1.438 | 1.797 | 2.791 |
| **ensemble_ets_xgboost** | **1.265** | **1.745** | **2.673** | **1.240** | **1.698** | **2.606** |

Result: `ensemble_ets_xgboost` selected for all six metric-horizon pairs, reason `lowest_validation_score`; no candidate within 1 %; every candidate covered 100 % of development cells.

XGBoost configuration search (development macro MASE, retrained at every origin):

| Config | Streams 7 / 14 / 30 | Listeners 7 / 14 / 30 |
| --- | --- | --- |
| depth 3 | 1.598 / 2.001 / 3.030 | 1.606 / 1.995 / 2.989 |
| depth 5 (chosen) | 1.468 / 1.845 / 2.843 | 1.438 / 1.797 / 2.791 |

## 18. Ensemble results

The ensemble was implemented because it improved development performance over both members at every horizon (e.g. streams 7 d: 1.265 vs ETS 1.362 and XGBoost 1.468). On the holdout it was best in 5 of 6 pairs; for 30-day listeners XGBoost alone was better (1.501 vs 1.536). This hindsight winner is reported (`best_holdout_model_in_hindsight`) but was not used to change the selection.

## 19–20. Predictive ranking results and comparison with heuristic Breakout

Evaluation: at each holdout origin, orderings are compared with realised end-block growth over the eligible cohort (7-day baseline ≥ 100/day). A breakout event = realised growth ≥ 20 %, fixed before evaluation. Values are means over holdout origins (7 d: 4, 14 d: 3, 30 d: 1).

### Streams

| H | Ordering | Spearman | Kendall τb | Precision@10 | Recall@10 | Top-10 mean realised growth |
| --- | --- | --- | --- | --- | --- | --- |
| 7 | predictive expected growth | 0.527 | 0.391 | 0.350 | 0.616 | +24.8 % |
| 7 | predictive conservative growth | 0.380 | 0.286 | 0.250 | 0.208 | +18.3 % |
| 7 | heuristic Breakout score | 0.037 | 0.023 | 0.000 | 0.000 | −6.1 % |
| 7 | momentum | −0.090 | −0.041 | 0.000 | 0.000 | −9.9 % |
| 7 | recent relative growth | 0.159 | 0.094 | 0.050 | 0.042 | −3.3 % |
| 7 | absolute popularity | 0.114 | 0.076 | 0.000 | 0.000 | +4.1 % |
| 14 | predictive expected growth | 0.618 | 0.461 | 0.367 | 0.692 | +23.7 % |
| 14 | predictive conservative growth | 0.460 | 0.345 | 0.333 | 0.192 | +23.3 % |
| 14 | heuristic Breakout score | −0.014 | 0.003 | 0.033 | 0.019 | −9.3 % |
| 14 | momentum | 0.073 | 0.074 | 0.033 | 0.019 | −9.0 % |
| 14 | recent relative growth | 0.037 | 0.014 | 0.067 | 0.038 | −13.9 % |
| 14 | absolute popularity | 0.073 | 0.049 | 0.067 | 0.038 | +8.1 % |
| 30 | predictive expected growth | 0.508 | 0.366 | 0.000 | 0.000 | +5.4 % |
| 30 | predictive conservative growth | 0.391 | 0.266 | 0.000 | 0.000 | +5.0 % |
| 30 | heuristic Breakout score | 0.454 | 0.298 | 0.300 | 0.375 | +17.5 % |
| 30 | momentum | 0.572 | 0.398 | 0.400 | 0.500 | +18.5 % |
| 30 | recent relative growth | 0.334 | 0.228 | 0.100 | 0.125 | +12.6 % |
| 30 | absolute popularity | 0.280 | 0.194 | 0.300 | 0.375 | +16.0 % |

### Listeners

| H | Ordering | Spearman | Kendall τb | Precision@10 | Recall@10 | Top-10 mean realised growth |
| --- | --- | --- | --- | --- | --- | --- |
| 7 | predictive expected growth | 0.523 | 0.386 | 0.350 | 0.492 | +24.7 % |
| 7 | predictive conservative growth | 0.378 | 0.281 | 0.250 | 0.196 | +17.4 % |
| 7 | heuristic Breakout score | 0.043 | 0.027 | 0.000 | 0.000 | −6.1 % |
| 7 | momentum | −0.083 | −0.035 | 0.000 | 0.000 | −10.1 % |
| 14 | predictive expected growth | 0.600 | 0.445 | 0.367 | 0.685 | +24.0 % |
| 14 | heuristic Breakout score | −0.009 | 0.011 | 0.067 | 0.037 | −9.3 % |
| 30 | predictive expected growth | 0.496 | 0.362 | 0.100 | 0.083 | +3.7 % |
| 30 | heuristic Breakout score | 0.465 | 0.311 | 0.400 | 0.333 | +17.7 % |
| 30 | momentum | 0.580 | 0.408 | 0.500 | 0.417 | +18.3 % |

Interpretation: at 7 and 14 days the predictive ordering is much better than every descriptive reference on this synthetic data. At 30 days (one origin) momentum and the heuristic Breakout score found more realised breakouts than the forecast. The predictive ranking does not replace the descriptive Breakout score; each entry carries both.

## 21. Forecast examples (from the integration kit, `vybe-001`, `as_of` 2025-06-29)

Baseline: 3,741.3 streams/day (mean of 2025-06-23 to 2025-06-29). Model: `ensemble_ets_xgboost`. Interval 80 % unless stated.

| Example | Window | Day 1 forecast (range) | End-block mean | Expected growth (range) | Total |
| --- | --- | --- | --- | --- | --- |
| `forecast_7d.json` | 2025-06-30 → 07-06 | 3,343 (2,959–3,777) | 3,653.0 | −2.4 % (−11.1 to +7.3) | 25,571 streams |
| `forecast_14d.json` | 2025-06-30 → 07-13 | 3,343 (2,959–3,777) | 3,684.8 | −1.5 % (−20.6 to +22.1) | 51,365 streams |
| `forecast_30d.json` | 2025-06-30 → 07-29 | 3,343 (2,959–3,777) | 4,148.2 | +10.9 % (−13.5 to +42.2) | 114,848 streams |
| `forecast_listeners.json` (14 d, 95 %) | 2025-06-30 → 07-13 | 2,677 (2,212–3,240) | 2,968.6 | −3.3 % (−43.4 to +65.0) | none (listeners not additive) |
| `forecast_point_in_time.json` | as_of 2025-04-01 | ETS a-priori default, no intervals, warning `holdout_evaluation_postdates_as_of` | | | |

Holdout empirical daily coverage reported alongside: 0.820 (7 d), 0.859 (14 d), 0.897 (30 d); 0.979 for listeners 14 d at 95 %.

## 22. Benchmark results

`scripts/benchmark_forecasting.py`, 2026-12-12, Windows 11, Intel 16 threads, Python 3.13.18, **on battery**. Output: `docs/forecasting_benchmarks.json`.

| Workload | n | Median | p95 |
| --- | --- | --- | --- |
| Forecast at dataset end, uncached (snapshot replay), HTTP | 6 | 9.96 ms | 10.70 ms |
| Forecast at historical cutoff, uncached (live ETS + XGBoost), HTTP | 6 | 711.68 ms | 856.52 ms |
| Cached forecast, HTTP | 6 | 7.09 ms | 9.96 ms |
| Cached forecast at another horizon/level (shared computation), HTTP | 6 | 9.48 ms | 10.11 ms |
| First listeners ranking at dataset end, HTTP | 1 | 391.56 ms | — |
| Warm ranking page (offset 20), HTTP | 6 | 155.35 ms | 369.89 ms |
| Forecasting summary, warm, HTTP | 6 | 145.94 ms | 156.97 ms |
| Ranking at historical cutoff, uncached (120 live forecasts), HTTP | 2 | 40,205 ms | 43,662 ms |
| Ranking at same historical cutoff, warm, HTTP | 6 | 134.15 ms | 470.98 ms |
| Artifact bundle load + checksum verification | 6 | 184.41 ms | 255.94 ms |
| Cold ranking at dataset end, fresh services (in process) | 6 | 618.83 ms | 656.71 ms |
| Live forecast computation per artist (in process) | 120 | 623.27 ms | 889.46 ms |
| Snapshot replay per artist (in process) | 120 | 1.43 ms | 1.74 ms |

Full catalog live forecasting: 79.2 s for 120 artists; snapshot replay: 175 ms.

Offline pipeline (canonical build, mains power, 4 workers): feature store 78.5 s, local development forecasts 126.9 s, pooled development models 302.8 s, serving fits 48.7 s, **training total 564.6 s**; holdout evaluation 41.4 s (41.8 s on the re-run). Snapshot build 142.6 s (battery). Before the snapshot, the cold default ranking took ≈ 16 s on mains power.

## 23. Model artifact locations

`artifacts/forecasting/` (≈ 4.7 MB, committed-by-design, marked `-text` in `.gitattributes`):

| Path | Content |
| --- | --- |
| `manifest.json` | Versions, dataset ID and metrics checksum, split, features, seed, threads, XGBoost search, model records, SHA-256 of every file, dependency versions |
| `selection.json` | Frozen selection with all candidate scores and coverage |
| `calibration.json` | Frozen per-step and end-block quantiles for every model |
| `models/xgboost_global-{streams,listeners}-{2025-05-30,2025-06-29}.ubj` | 4 XGBoost models, ≈ 810 KB each |
| `models/ridge_global-{streams,listeners}-{2025-05-30,2025-06-29}.json` | 4 ridge models, ≈ 5.8 KB each |
| `evaluation/report.json` | Runtime evaluation report (no profile data) |
| `evaluation/development.json`, `training_timings.json` | Development results and timings |
| `evaluation/holdout_predictions.parquet` | 124,800 frozen holdout predictions with actuals |
| `serving/snapshot.json` | 240 dataset-end serving entries (≈ 444 KB) |

No pickle is used. Override location with `FORECAST_ARTIFACT_DIR`.

## 24. Telemetry availability

With `TELEMETRY_ENABLED=true`, `/telemetry/summary` adds: `forecasting_version`; `forecast_outcomes` (`selected_model`, `a_priori_default`, `fallback`, `unavailable`, `error`); `forecast_artifact_status`; `forecast_artifact_load_ms`; `active_forecast_models`; operations `forecast`, `forecast_inference`, `forecast_ranking`; caches `forecast` (hits/misses of the 1,024-entry cache) and `forecast_snapshot` (snapshot hits vs live computations). Labels are route templates and fixed names only; a test asserts no artist IDs or query strings appear. Nothing is transmitted externally.

## 25. Test counts

| | Count |
| --- | --- |
| Before Task 05 | 137 passed |
| After Task 05 | **209 passed, 0 failed**, 1 pre-existing Starlette deprecation warning |
| New | 72 |

Command: `pytest -v -p no:cacheprovider --basetemp <scratch dir>` (38.7 s).

## 26. Dataset validation

`scripts.validate_dataset`: "Validated artifact hashes, unique IDs, continuous dates, metrics, and evaluation labels." All four checksums identical to section 1. The dataset was never modified.

## 27. Ruff

`ruff check .`: All checks passed. `ruff format --check .`: 123 files already formatted.

Other checks that ran:
- Live HTTP verification (temporary server, port 8000, stopped afterwards): all Task 03, Task 04 and Task 05 examples, `/docs`, `/redoc`, `/openapi.json`, exports and health matched; four validation errors (422/404) confirmed.
- Strict TypeScript (`tsc --strict --noEmit`, TypeScript 7.0.2): passed on 12 live Task 05 payloads and 17 Task 03/04 payloads.
- Your own dev server (`python -m app`, started 14:00) was not touched.

## 28. New endpoints

All under `/api/v1/intelligence`, all `GET`:

| Path | Parameters | Response |
| --- | --- | --- |
| `/artists/{artist_id}/forecast` | `metric` (streams, listeners), `horizon_days` (7, 14, 30), `interval_level` (80, 95), `as_of` | `ArtistForecast` |
| `/artists/{artist_id}/forecast/evaluation` | `metric`, `horizon_days`, `interval_level` | `ArtistForecastEvaluation` |
| `/rankings/predictive-breakout` | `metric`, `horizon_days`, `as_of`, `interval_level`, `order_by` (expected_growth, conservative_growth), `minimum_activity`, `genre`, `country`, `limit` 1–50, `offset` | `PredictiveRanking` |
| `/forecasting/models` | — | `ForecastingModels` |
| `/forecasting/leaderboard` | `metric`, `horizon_days`, `period` (final_holdout, development) | `ForecastLeaderboard` |
| `/forecasting/definitions` | — | `ForecastingDefinitions` |
| `/forecasting/summary` | `metric`, `horizon_days`, `as_of` | `ForecastingSummary` |

Errors: 404 unknown artist or missing report, 422 invalid parameters, 503 no dataset.

## 29. Frontend integration files

- `integration/openapi.json`
- `integration/types.ts` (forecasting types appended; `TelemetrySummary` extended)
- `integration/README.md` (forecasting section, `fetchForecast`, `fetchPredictiveRanking`)
- `integration/examples/forecast_7d.json`, `forecast_14d.json`, `forecast_30d.json`, `forecast_listeners.json`, `forecast_point_in_time.json`, `forecast_evaluation.json`, `forecasting_models.json`, `forecasting_leaderboard.json`, `forecasting_definitions.json`, `forecasting_summary.json`, `predictive_breakout_rankings.json`, `telemetry_summary.json`

## 30. PowerShell commands

```powershell
.\.tools\uv.exe sync --locked
.\.tools\uv.exe run --locked python -m scripts.validate_dataset
.\.tools\uv.exe run --locked python -m scripts.train_forecasting --docs-report
.\.tools\uv.exe run --locked python -m scripts.evaluate_forecasting --docs-report
.\.tools\uv.exe run --locked python -m scripts.train_forecasting --snapshot-only
.\.tools\uv.exe run --locked python -m scripts.train_forecasting --fast --output (Join-Path $env:TEMP "vybe-forecast-$([guid]::NewGuid())")
.\.tools\uv.exe run --locked python -m scripts.generate_integration_kit
.\.tools\uv.exe run --locked python -m scripts.benchmark_forecasting --report docs/forecasting_benchmarks.json --typecheck-dir "$env:TEMP\vybe-ts"
.\.tools\uv.exe run --locked ruff check .
.\.tools\uv.exe run --locked ruff format --check .
.\.tools\uv.exe run --locked pytest -v --basetemp (Join-Path $env:TEMP "vybe-pytest-$([guid]::NewGuid())")
.\.tools\uv.exe run --locked python -m app
```

Training options: `--metrics`, `--threads`, `--workers`, `--seed`, `--skip-holdout`, `--fast`, `--output`, `--docs-report`, `--snapshot-only`.

## 31. Remaining limitations

- Synthetic data only; eight generated behaviour profiles do not represent real streaming dynamics.
- The 30-day horizon has a single holdout origin (120 forecasts): high sampling variance.
- Tasks 03 and 04 analysed the same final 30 days, so the holdout is untouched by Task 05 choices but not pristine for the whole project.
- Selection and calibration are global per metric and horizon; before 2025-05-30 the service uses ETS without intervals.
- Split-conformal guarantees assume exchangeable residuals, which daily series violate; intervals are marginal per day.
- Back-transformed paths approximate conditional medians; totals are not bias-corrected.
- Development scores for XGBoost and the ensemble are slightly optimistic because the XGBoost configuration was chosen on the same development errors (holdout unaffected).
- A historical catalog ranking takes tens of seconds the first time (serialised, then cached).
- On Linux, XGBoost pulls `nvidia-nccl-cu13` (≈ 206 MB); it could be excluded with a uv override, but that was not applied or verified on Linux.
- Pre-existing: `data/synthetic` JSON files have the same CRLF checksum exposure on Windows clones with `core.autocrlf=true`; not changed.
- Your running dev server started before these changes and must be restarted to serve forecasting.
- Not implemented: ARIMA/SARIMA, independent evaluation dataset, breakout classifier, neural models.

## 32. Failed experiments and unfavourable results

- XGBoost depth 3 was worse than depth 5 on development data and was rejected.
- Pooled ridge was worse than the 7-day moving average at every holdout horizon.
- The damped robust trend was the weakest model at 14 and 30 days (MASE 2.39 / 3.26 streams).
- ETS at 30 days was poor (2.433 streams, 2.323 listeners), worse than naive.
- Offline profile breakdown (streams, 30 d): the selected ensemble was worse than naive on `late_surge` (4.11 vs 2.69) and `cyclic` (2.95 vs 2.71); ETS reached 8.29 and 5.48 there.
- Aggregate MASE above 1 at every horizon for every model.
- 30-day predictive ranking: precision@10 of 0 (streams), beaten by momentum and the heuristic Breakout score.
- Conservative ordering found fewer realised breakouts than expected growth at 7 and 14 days.
- Intervals over-cover at 14 and 30 days; the 30-day 95 % interval is about 4× the mean level.
- 30-day listeners: XGBoost alone beat the selected ensemble on the holdout.
- First calibration design (global log quantile) made the conservative ranking redundant; replaced before training.
- Cold default ranking without the snapshot took ≈ 16 s (≈ 40 s on battery for historical cutoffs).

## 33. Recommended Git commit message

```
Task 05 - Adaptive predictive forecasting engine

- Forecast daily streams and listeners 7/14/30 days ahead with naive,
  seasonal naive, moving average, robust trend, ETS, pooled ridge and
  pooled XGBoost candidates plus a fixed ETS+XGBoost ensemble
- Rolling-origin development backtests, frozen dev-MASE selection and
  normalized split-conformal intervals; final holdout scored once
- Checksummed artifact bundle (UBJSON/JSON, no pickle), dataset-end
  serving snapshot and explicit fallback chain
- Forecast, evaluation, predictive ranking, models, leaderboard,
  definitions and summary endpoints with forecasting telemetry
- Leakage, model, metric, interval, selection, API and ranking tests
- Integration kit, TypeScript types, documentation and benchmarks
- Claude Code handover: CLAUDE.md and project skills

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
```

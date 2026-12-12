# Task 09 — Unified Intelligence API and final QA

The backend exposes a typed, selectable artist profile, a lightweight catalog overview and runtime capability discovery. All P0 deliverables are complete. P1 includes capabilities, a proposed collector contract, unified timings and a bounded response cache. A separate unified export and wider optimizations are deferred.

## Contract and compatibility

| GET path under `/api/v1/intelligence` | Behavior |
|---|---|
| `/artists/{artist_id}/intelligence` | Defaults to activity, Trend DNA, Breakout and Lifecycle. Repeated `include` selects individual sections, or use `include=full` for all ten. |
| `/catalog/overview` | Dataset identity, roster counts, streams, coverage and complete-cohort growth. Optional `breakout`, `market` and `lifecycle` add existing analytics. |
| `/system/capabilities` | Backend, dataset and forecast readiness, supported parameters, limitations and module versions. |

The profile carries `artist`, `artist_id`, `artist_name`, methodology and dataset identifiers, revision, provenance, cutoff, time window, forecast horizon and interval, overall availability, requested sections, warnings and limitations. Each section has `status`, `reason` and nullable typed `data`. Forecast keeps its standalone structure and reliability, including explicit fallback metadata when artifacts are unavailable. Recommendation forecast evidence uses its own 14-day/80% snapshot policy. All selected components share an inclusive cutoff.

The catalog's default trailing 30-day response reports **9,980,679 observed streams**, **3,600 artist-days** and **−6.03%** comparable aggregate growth across 120 fully observed artists. Under optional market ranking, Jazz leads with **53.38**.

The pre-task OpenAPI contract had **50 versioned GET operations**. The final contract has **53**, and the existing 50 path definitions compare equal to HEAD. Swagger, ReDoc, OpenAPI JSON and docs assets are infrastructure routes outside that count. [Full module and endpoint inventory](docs/architecture.md)

## Demo and performance

Run the [verified demo sequences](docs/demo.md). Juno Flintlight qualifies for discovery (Breakout **58.46**), Brindle Flintlight shows post-viral risk (peak **9,001**), and Brindle Starhollow pairs confirmed decline with an experimental **+65.74%** 14-day projection and linked risks. Jazz ranks first despite **−0.77%** aggregate growth, with **10 of 14** artists rising. The historical example withholds later holdout scores, and the post-dataset example preserves observed activity alongside an unavailable forecast.

Local loopback HTTP, latest cutoff. First requests ran sequentially in one new server. The catalog measurements reused analytical work from earlier requests. Response sizes are uncompressed JSON. Repeat times are medians of five requests.

| Request | First | Repeat | Payload |
|---|---:|---:|---:|
| Default artist profile, Juno | 131.45 ms | 2.51 ms | 25,001 bytes |
| Full selected profile, Brindle Starhollow | 691.93 ms | 2.25 ms | 66,703 bytes |
| Core catalog overview | 2.39 ms | 1.94 ms | 2,422 bytes |
| Catalog overview with Breakout and Market leaders | 18.41 ms | 2.50 ms | 8,609 bytes |

Extended HTTP warm-up completed **11/11 requests** on a fresh temporary server. Including process startup and the cache proof, the run took **5.35 s**. Unified cache entries grew from zero to three, and the next identical profile request incremented the hit counter. The slowest route was Lifecycle summary at **3.82 s**. Temporary servers were stopped after verification.

## Final verification and integrity

- Locked dependency sync, canonical dataset validation, Ruff lint and format passed across 156 Python files. Pytest passed **328 cases** in **54.80 seconds**, from the actual **302-case baseline** plus **26 new cases**. The baseline includes the prior CI forecast-rounding test. One existing Starlette/HTTPX deprecation warning remains.
- Live HTTP checked all new endpoints and six examples, existing analytical and dataset routes, health, system info, Swagger, ReDoc, OpenAPI, demo scenarios and opt-in telemetry. Strict TypeScript compilation passed against the actual responses. Tests covered missing artifacts, historical cutoffs, invalid requests, cache isolation, missing evidence and label isolation.
- Before and after checks matched **23 protected SHA-256 paths**, including the canonical dataset, generator, model bundle and both forecast evaluations. All **13** forecast manifest checksums passed, four XGBoost/ridge pairs loaded, and the holdout and serving snapshot loaded. The validator confirmed **120 artists** and **21,600 observations**.
- The focused tracked-source scan found no matches for the tested private-key and common token patterns. The repository tracks only `.env.example` among environment files. The API uses exact local default origins, fixed route names in telemetry, finite response schemas and bounded caches. Extreme calendar dates return an explicit unavailable forecast in unified profiles. Current configuration is for local or trusted-network use and the existing debug flag should remain off for demos.

## Handoff and limits

[Cross-service guide](integration/CROSS_SERVICE_HANDOFF.md) covers frontend, AI Studio, simulator and the collector. The integration kit includes [OpenAPI](integration/openapi.json), [TypeScript](integration/types.ts), the [six unified examples](integration/examples/) and the [proposed collector specification](integration/data_contract.json). Actual network tests were confined to the Intelligence process. The other VYBE services were not available in the checkout used for testing.

Canonical streams WAPE is **10.0%, 11.3%, 13.8%** at 7, 14 and 30 days. Independent-seed WAPE is **10.4%, 11.6%, 13.8%**. The independent 7-day streams MASE was **1.069** versus **1.698** for naive, about **37% lower**. These evaluations use the same synthetic generator family. The 30-day holdout has one origin, weak breakout ranking evidence and wide intervals. Authorized real data still needs its own adapter, rights verification, source-level provenance and independent validation. No real-data ingestion, retraining or platform-level deployment was performed. [Forecast evaluation](docs/forecasting_generalization.md)

**Suggested commit** `feat: unify artist intelligence and finalize cross-service handoff`. Changes are local with no commit or push.

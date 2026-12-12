# Task 10: real artist data

Date: 2026-12-12. Status: the backend is complete and verified with fixtures and live identity search. **No genuine listening history exists yet**, so no real artist has a real forecast or accuracy result.

## Who did what

- **Codex (interrupted):** vendored the collector reader and importer as `vybe_collector/`, added the Wikidata search provider, permission adapter, `/real` routes and schemas, resolved the 100-artist roster, and wrote the benchmark and roster scripts. There were no real-data tests, frontend types, examples or report.
- **Claude Code:** added `tests/test_real_api.py` and carried over the collector tests, fixed lint, fixed one failing guard test (the capability key `profile` is now `identity`), generated OpenAPI and examples, added TypeScript types and docs, ran the benchmark and verification, wrote this report.

## Endpoints

All under `/api/v1/intelligence/real`, search provider Wikidata (identity only, 1 request/s, 10 min cache, 5 s timeout):

- `GET /artists/search`, `/artists`, `/artists/{artist_id}`
- `GET /artists/{artist_id}/history`, `/intelligence`, `/forecast`
- `GET /dataset/coverage`, `/system/capabilities`

Real forecasts use local ETS with a naive-family fallback, at 7, 14 or 30 days, without intervals. The synthetic-trained XGBoost models are not applied. Lifecycle, breakout, similarity, market and recommendations report `real_data_method_unvalidated`.

## Roster and results

| | Mainstream | Niche |
| --- | --- | --- |
| Requested | 50 | 50 |
| Identity resolved | 50 | 50 |
| With authorized history | 0 | 0 |
| Forecasting eligible | 0 | 0 |
| Forecast executed | 0 | 0 |
| Retrospectively evaluated | 0 | 0 |

Exclusion reason for all 100: `no_authorized_historical_export`. WAPE, macro WAPE, MAE, MASE, directional accuracy and latency are `null` in `benchmarks/`. No mainstream-versus-niche conclusion is possible.

Cohorts are provisional: Wikipedia-language sitelink counts within a curated pool of 190 titles (185 verified). This measures visibility, not audience popularity.

## Blocker

Wikidata has no streaming history. History needs a CSV export that the rights holder authorizes (for example Spotify for Artists, or a label or analytics export) with storage, handoff, descriptive and forecasting permission: daily values, ideally 180 days per artist.

## Verification

- Pytest: 357 passed (previous baseline 328).
- Ruff lint and format check: passed.
- `scripts.validate_dataset`: passed; synthetic checksums match; `git status` shows no change in `data/` or `artifacts/`.
- TypeScript strict compile of `integration/types.ts`: passed.
- Live loopback server: identity search (live Wikidata), coverage and the synthetic artist list without a dataset; profile, history, intelligence, ETS forecast and coverage with a fixture export. The server was stopped.
- Fixture tests cover permissions, tampered exports, the historical cutoff, synthetic isolation, provider failures and the benchmark. Fixture values are invented test data, not observations.
- Not checked: telemetry counters for the new routes.

## Limitations

- The dataset loads at startup; restart after a new import.
- A live search candidate outside the roster and export is remembered only by the running process, so its ID returns 404 after a restart.
- Real indicators and forecasts are unvalidated on real data.
- Set `WIKIDATA_USER_AGENT` to include a project contact before heavier Wikidata use.

## Frontend

Use `integration/openapi.json`, `integration/types.ts`, `integration/README.md` (section "Real artists") and `integration/examples/real_*.json`. Render by each capability's `status` and `reason`. Synthetic routes are unchanged.

## Commands

```powershell
.\.tools\uv.exe run --locked python -m vybe_collector import-csv --spec private/import-spec.json --output data/real/bundle
```

```powershell
.\.tools\uv.exe run --locked python -m scripts.benchmark_real_artists --dataset-path data/real/bundle
```

Without `--dataset-path` the benchmark reproduces the current empty result. `scripts.resolve_real_artist_roster` rebuilds the roster from live Wikidata.

## Recommended commit message

The working tree also holds earlier uncommitted work (unified API, Task 09).

```
Add unified API and isolated real-artist intelligence (Tasks 9-10)
```

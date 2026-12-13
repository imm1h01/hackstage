# Development disclosures

## Libraries and tooling

| Purpose | Components |
| --- | --- |
| Runtime | Python 3.13, FastAPI, Pydantic v2, Pydantic Settings, Uvicorn and Polars |
| Data generation | NumPy random generator and Polars Parquet writer |
| Feature calculations | NumPy medians, array operations and percentiles, Python math, Polars calendar filtering |
| Forecasting | statsmodels ETS (exponential smoothing state space models), XGBoost gradient-boosted trees, NumPy ridge regression and conformal quantiles; statsmodels brings SciPy, pandas and patsy as dependencies |
| Dependency management | Astral uv and the public Python Package Index |
| Developer checks | HTTPX, Pytest, Ruff and actionlint |
| CI | Official Actions Checkout and Astral setup-uv GitHub Actions |
| Browser documentation | Swagger UI Dist 5.36.0 and ReDoc 3.3.0 |

The Swagger UI and ReDoc bundles are redistributed from the listed npm releases so API documentation can work offline. Their notices and licenses are in [third-party](third-party/). The uv lockfile records exact Python package resolutions.

## AI assistance

OpenAI Codex assisted with implementation, test authoring, documentation and local verification for Tasks 01–04. Anthropic Claude Code (Claude Opus) assisted with the Task 05 forecasting engine and the Task 05.1 reliability metadata and independent evaluation, including their tests, documentation, training and evaluation runs and local verification. Codex completed the Task 05.1 handover audit, fixed ranking evidence applicability and verified the results and API contracts. Runtime analytics use deterministic numerical calculations and trained statistical or machine learning models; no language model is used to calculate, select or explain a number at runtime.

OpenAI Codex implemented and verified Task 06. Artist Similarity uses the existing NumPy and Polars dependencies with synthetic observational metrics. The pairwise explanations are deterministic templates, and private generator labels remain outside the serving path.

OpenAI Codex implemented and verified Task 07. Market Opportunity Radar uses the existing Polars and NumPy dependencies and synthetic stream observations from the catalog. Opportunity signals use fixed rules and remain descriptive.

OpenAI Codex implemented and verified Task 08. Recommendation evidence and actions are produced by deterministic rules using the existing analytical modules. No new dependencies or external data sources were added.

OpenAI Codex implemented and verified Task 09 integration, contracts, warm-up, and backend QA. Unified responses reuse the existing numerical engines, and the warm-up uses the existing HTTPX development dependency. No data providers or libraries were added.

## Data sources

The service calls no external data provider. `data/synthetic/manifest.json` identifies the dataset, generator version, seed, date range and artifact hashes. Artist identities and daily metrics are fictional. NumPy generates the measurements and Polars stores the daily metrics and separate evaluation labels. Public API responses and exports carry synthetic provenance.

The offline evaluation joins the private labels to computed features after analysis. Its results describe this generated dataset and selected date windows. They provide no estimate of real-world hit prediction performance.

The breakout retrospective compares a fixed descriptive model with three baselines using Polars rank transforms and NumPy correlation. Local telemetry uses standard-library timing and aggregated counters. These changes use the existing dependency set.

Forecasting trains on the public daily metrics only. Model selection uses development backtests ending at 2025-05-30, and the later final holdout is evaluated once from frozen artifacts. Behavior profile labels are joined after forecasting, offline, for a descriptive breakdown in `docs/forecasting_evaluation.json`. They are never features, training targets or inference inputs. Forecasts and their evaluation describe this generated dataset and say nothing about real-world forecasting accuracy. The Task 05.1 independent evaluation generates a second synthetic dataset with the same generator and seed 20261213 in an ignored local workspace. It is not committed, and its labels are used only for an offline breakdown in `docs/forecasting_independent_evaluation.json`.

Lifecycle uses Polars filtering and NumPy median, MAD, percentile, pairwise slope and log-excess fit calculations. The retrospective optimizer is implemented locally. The independent fixture evaluation supplies known event dates from its own constructed series. Catalog profile labels are used offline for descriptive grouping and supply no dated event labels.

## HTTP and dependency references

- FastAPI framework documentation. [FastAPI](https://fastapi.tiangolo.com/)
- uv dependency management and CI setup. [Astral uv GitHub Actions guide](https://docs.astral.sh/uv/guides/integration/github/)
- Action releases used in the workflow. [Actions Checkout v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1), [Astral setup-uv v10.4.2](https://github.com/astral-sh/setup-uv/releases/tag/v10.4.2)
- Sources of locally served documentation assets. [Swagger UI Dist 5.36.0](https://www.npmjs.com/package/swagger-ui-dist/v/5.36.0), [ReDoc 3.3.0](https://www.npmjs.com/package/redoc/v/3.3.0)
- ReDoc's HTML integration and telemetry setting. [Redoc CE HTML deployment](https://redocly.com/docs/redoc/deployment/html)
- Interval score. Gneiting and Raftery (2007), "Strictly Proper Scoring Rules, Prediction, and Estimation", *Journal of the American Statistical Association* 102(477), section 6.2; Winkler (1972).
- ETS state space models and AICc selection. [statsmodels ETSModel](https://www.statsmodels.org/stable/generated/statsmodels.tsa.exponential_smoothing.ets.ETSModel.html); Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd ed., chapters on ETS and forecast accuracy (MASE).
- Gradient-boosted trees and the native UBJSON model format. [XGBoost documentation](https://xgboost.readthedocs.io/)
- Split-conformal prediction intervals. Lei, G'Sell, Rinaldo, Tibshirani and Wasserman (2018), "Distribution-Free Predictive Inference for Regression", *Journal of the American Statistical Association*.

## Real artist data (Task 10)

OpenAI Codex started the real-artist adapter, routes, roster and benchmark scripts; Claude Code finished verification, tests, contracts and reporting. Identity metadata comes from Wikidata (CC0), including Wikipedia-language sitelink counts used as a provisional visibility proxy. No real listening history has been collected, and no real-world statistics are claimed.

## Public-interest data (Task 11)

`data/public_interest/` holds daily pageviews from the Wikimedia Analytics API (CC0 1.0), collected on 2026-12-12 for the 100-artist roster, with article titles resolved through Wikidata (CC0). Pageviews measure public interest in a Wikipedia article, not music consumption. Forecasts over them are experimental model predictions. ListenBrainz was probed for feasibility only; none of its data is stored. Claude Code implemented Task 11.

## Universal artist discovery

The underground catalog uses MusicBrainz artist country, identity, release and URL relationship evidence, including metadata served by ListenBrainz. Official or artist-supplied platform URLs provide outbound attribution. VYBE collects cumulative ListenBrainz counts for community visibility and Wikimedia Analytics observations for public-interest forecasting. The catalog SQLite file stores public artist and release metadata, platform references, aggregate counts and pageview series. OpenAI Codex implemented this extension and ran the acquisition. [MusicBrainz data license](https://musicbrainz.org/doc/About/Data_License) · [ListenBrainz metadata API](https://listenbrainz.readthedocs.io/en/latest/users/api/metadata.html)

OpenAI Codex integrated live MusicBrainz artist metadata, ListenBrainz community popularity and on-demand Wikimedia pageviews for verified English Wikipedia articles. VYBE saves displayed discovery identities in a bounded SQLite cache for restart and outage recovery. Listening and pageview responses are cached in memory. ListenBrainz totals represent cumulative community activity. Wikimedia daily pageviews are historical public-interest observations. Existing local statistical models produce the experimental public-interest forecasts. [MusicBrainz search API](https://musicbrainz.org/doc/MusicBrainz_API/Search) · [ListenBrainz popularity API](https://listenbrainz.readthedocs.io/en/latest/users/api/popularity.html)

## Live chart collection (Next.js app)

The Next.js app collects public charts for the Trend Radar, market charts, dashboard and AI Studio trend evidence. Apple Music positions and genres come from the Apple Marketing Tools RSS feed. Deezer positions, ISRCs and popularity scores come from the public Deezer API playlists of the Deezer Charts account. With an API key, YouTube positions and view counts come from the YouTube Data API v3. Snapshots carry the source, endpoint without keys, fetch time and `observed` provenance. None of these sources publishes play counts. Leader, growth, emerging and breakout scores are deterministic heuristics over observed chart positions, not forecasts. YouTube data is stored for at most 30 days and kept out of the scores unless the deployment is approved for derived metrics under YouTube API policy III.L. Claude Code (Claude Opus) implemented the collectors, storage, scoring, routes, pages and tests and ran the verification. [Collection guide](../DATA_COLLECTION.md) · [YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies)

The genres of Deezer chart tracks come from the public Deezer album endpoint (`/album/{id}`) and are stored with each album's check time. VYBE sorts Apple Music genres, Deezer album genres and the MusicBrainz, ListenBrainz and Wikidata genres of the niche catalog into its own categories, `vybe-genres-1`. These keyword rules are a VYBE classification, not a classification published by any source. Genre shares and the chart fit of niche artists (`vybe-chart-fit-1`) are deterministic descriptions of observed charts, not forecasts. The app no longer uses the ListenBrainz community benchmark. This service keeps the `/real/market` routes for existing clients and marks them deprecated. Claude Code (Claude Opus) implemented the taxonomy, the album lookups, chart fit, the multi-genre catalog filter and the deprecation, with their tests and documentation.

## Underground eligibility and local niche

The niche catalog now records each artist's public Deezer profile, found through the public Deezer API without a key: followers, release dates and genres of the newest albums and the labels of the newest three releases. The followers of the artists in each country's "Top <country>" playlist of the Deezer Charts account give the country reference. MusicBrainz life spans already stored with the catalog candidates identify deceased and disbanded artists, who are hidden. `vybe-eligibility-1` excludes artists who are known in their own country, signed to a third-party label, established for at least 15 years, deceased or disbanded. `vybe-local-niche-1` scores followers against the country reference. Both are VYBE heuristics over public observations: followers are not listeners, and a label printed on a streaming release is not proof of a contract. The VYBE score of the app (`vybe-chart-fit-2`) multiplies chart fit by the local niche score. It describes the present and is not a forecast. Genre statements that only Wikidata supplied were removed from the catalog. The app no longer shows ListenBrainz counts or Wikipedia pageviews, and its forecasts use authorized stream exports only. This service keeps the public-interest and listening routes for API clients. The product pages do not name data sources, except the trend source switch of Trend Radar. The API responses and these documents keep the provenance. [Deezer API](https://developers.deezer.com/api) · [Collection guide](../DATA_COLLECTION.md#underground-eligibility-and-local-niche)

Claude Code (Claude Opus) implemented the Deezer lookups, the eligibility and local niche rules, the catalog run, the market selection, the trends per source and the page changes, with their tests and documentation. The catalog run on 2026-12-13 made 4,910 Deezer requests.

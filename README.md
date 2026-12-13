# VYBE — The Breakout Lab

VYBE helps A&R teams and music managers discover emerging artists, evaluate their fit with a market, and plan releases. Breakout brings together artist discovery, chart trends, rankings, comparisons, forecasts and recommendations. The Lab provides AI Studio, the Label Simulator and a recruitment workspace.

## Repository layout

| Path | Role |
| --- | --- |
| `src/` | Next.js App Router frontend, authenticated API routes, chart collection and AI Studio |
| `vybe-intelligence/` | FastAPI catalog, analytics, forecasts and recommendations |
| `services/label-simulator/` | FastAPI release simulator and persistent saves |
| `vercel.json` | Vercel services, internal bindings and chart collection schedule |
| `compose.yaml` and `deploy/` | Self-hosted deployment with Docker Compose and Caddy |
| `firebase.json` and `database.rules.json` | Firebase Realtime Database configuration and access rules |

## Local setup

Install Node.js 24+, npm, [uv](https://docs.astral.sh/uv/) and Python 3.13 (`uv python install 3.13`). Run these commands from the repository root in PowerShell.

```powershell
npm ci
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

Add the Firebase web app settings to `.env.local`. Enable the sign-in providers you plan to use in Firebase Authentication and authorize your development and deployment domains. Set up Realtime Database for profiles and workspace data. Review the existing project rules before applying the repository rules with `firebase deploy --only database --project YOUR_PROJECT_ID`.

Set `LABEL_SIMULATOR_TOKEN` to a random shared secret. The frontend and the local simulator launcher read it from the same file. AI Studio uses Gemini or OpenAI when `GEMINI_API_KEY` or `OPENAI_API_KEY` is set and falls back to a labeled template otherwise. Keep all service credentials and provider keys server-side.

Start each process in a separate terminal.

| Working directory | Command | Address |
| --- | --- | --- |
| Repository root | `npm run dev -- --hostname localhost` | [VYBE](http://localhost:3000) |
| `vybe-intelligence/` | `uv sync --locked` then `uv run --locked python -m app` | [Intelligence Swagger](http://127.0.0.1:8000/docs) |
| Repository root | `npm run simulator` | `http://127.0.0.1:8001` |

For Python tooling on Windows, use `.\.tools\uv.exe` from the Intelligence directory if your checkout has the vendored executable and `uv` is unavailable on PATH. The local launcher sets up the simulator environment. To use different service instances, set `INTELLIGENCE_API_URL` (including `/api/v1/intelligence`) and `LABEL_SIMULATOR_API_URL`. If simulator port 8001 is in use, configure `LABEL_SIMULATOR_PORT` and update its URL to match.

The root [.env.example](.env.example) lists the app settings. The [Intelligence example](vybe-intelligence/.env.example) covers its optional host, data and diagnostics settings. To warm the Intelligence cache after startup, run `uv run --locked python -m scripts.warmup_demo --base-url http://127.0.0.1:8000/api/v1/intelligence` from the backend directory.

## Deployment

### Vercel

Import the repository as a Vercel Services project. The Next.js service `app` owns the public routes. `label-simulator` runs internally as FastAPI, and `vybe-intelligence` runs internally in its own container with the native analytics dependencies. Vercel injects `VYBE_LABEL_SIMULATOR_INTERNAL_URL` and `VYBE_INTELLIGENCE_INTERNAL_URL` via the bindings in [vercel.json](vercel.json). The Next.js gateway adds `/api/v1/intelligence` to the Intelligence binding. [Vercel Services](https://vercel.com/docs/services)

| Service | Deployment settings |
| --- | --- |
| `app` | Firebase web configuration via `NEXT_PUBLIC_FIREBASE_*`, `LABEL_SIMULATOR_TOKEN`, and optionally `GEMINI_API_KEY` or `OPENAI_API_KEY` |
| `app` chart collector | `CRON_SECRET` (at least 16 characters), `VYBE_CHARTS_FIREBASE_CREDENTIALS` (service-account JSON), and optionally `YOUTUBE_API_KEY` |
| `label-simulator` | Same `LABEL_SIMULATOR_TOKEN`, `NEXT_PUBLIC_FIREBASE_DATABASE_URL` and `VYBE_SIMULATOR_FIREBASE_CREDENTIALS` (service-account JSON). Set `VYBE_SIMULATOR_FIREBASE_DATABASE_URL` if this service uses a separate database. |
| `vybe-intelligence` | The bundled catalog, model artifacts and lockfile ship with its container. Use the backend environment example for overrides. |

Set variables for each environment where the service runs and redeploy after changing them. Apply [database.rules.json](database.rules.json) to each target database. The chart store and simulator require persistent storage on Vercel. The simulator uses Firebase and stores saves under `labelSimulator/<environment>/<hashed-uid>`. Provide separate service accounts for the two workloads with access to the relevant Realtime Database. The simulator can also use `VYBE_CHARTS_FIREBASE_CREDENTIALS` if that variable is available to its service.

Chart collection runs at 06:00 and 18:00 UTC. In Production, verify that both jobs appear in Vercel and that `/api/cron/collect-charts` returns success when called with the cron bearer token. With Docker available, `vercel dev --local` exercises the service bindings locally.

### Docker Compose

Install Docker Engine and Compose, point the domain to the host, and open TCP ports 80 and 443 for Caddy. From the repository root on the server, copy `deploy/.env.example` to `deploy/.env.production`, restrict its permissions and configure the domain, Firebase, simulator token and optional AI keys. Use the included catalog and model artifacts.

```bash
docker compose --env-file deploy/.env.production config --quiet
docker compose --env-file deploy/.env.production up -d --build
docker compose --env-file deploy/.env.production ps
docker compose --env-file deploy/.env.production logs --tail=80 caddy frontend intelligence simulator
```

The Python services communicate over the Compose network. Back up the `simulator_data` and `charts_data` volumes. Use ordinary `docker compose down` with the same environment file to stop the stack while retaining data.

## Data, rankings and API

Run `npm run charts:collect` for a local chart refresh. The app combines published positions from Apple Music, Deezer and optionally YouTube. Keep `VYBE_YOUTUBE_DERIVED_METRICS` empty unless Google has approved the project for derived metrics. Without approval, YouTube charts are available as published positions. Local chart snapshots default to `.vybe-data/music-charts`. Firebase-backed collection uses the deployed environment’s persistent chart store. A bundled chart snapshot can serve initial coverage until a collected snapshot is available.

Global uses a mix of worldwide Deezer and selected national Apple Music and YouTube charts. Local markets with chart coverage are Romania, the United States, the United Kingdom, Germany and France. Rankings use the artist’s genre fit against the selected charts and their following relative to the reference in their home market. The VYBE score is chart fit multiplied by local niche score, divided by 100. Chart positions and community counts describe observed activity. Forecasts and simulator scenarios carry their own model or scenario labels.

Catalog identities, countries and releases draw on MusicBrainz, ListenBrainz relationships and Wikidata. Deezer supplies public profile and release context. Wikimedia pageviews, where served by the backend, measure public interest. Observed stream histories for real artists require authorized data. The backend also has an explicitly synthetic dataset for reproducible modelling and evaluation. Historical requests use `as_of` to limit the evidence available to the analysis.

The backend contract is available in [OpenAPI](vybe-intelligence/integration/openapi.json), with [typed contracts](vybe-intelligence/integration/types.ts) and [example responses](vybe-intelligence/integration/examples/). Start with `GET /api/v1/intelligence/health` and `GET /api/v1/intelligence/system/info`. The app proxies authenticated operations and exposes chart summaries at `/api/intelligence/chart-trends`. Analytics use versioned deterministic rules and statistical models. AI Studio uses a language model for campaign copy and planning text. Codex and Claude Code assisted with implementation and verification. Third-party notices are in [the backend notices directory](vybe-intelligence/docs/third-party/).

## Verify and demo

```powershell
npm run lint
npm run typecheck
npm test
npm run build
```

From `vybe-intelligence/`, run `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, and `uv run --locked pytest`. Use `uv run --locked python -m scripts.validate_dataset` to verify the canonical synthetic data. After a public contract change, regenerate the integration kit with `uv run --locked python -m scripts.generate_integration_kit` and verify the typed contract and examples.

With services running, `node scripts/verify-intelligence.mjs` exercises the live contract. Optional flags are `VYBE_VERIFY_SIMULATOR=1` for an isolated simulator save and `VYBE_VERIFY_WIKIDATA=1` for live identity lookup. To verify chart providers separately, set `VYBE_LIVE_CHART_TESTS=1` and run `node --test test/music-charts-live.test.js`.

For a demo, open the landing page and verify that a direct dashboard visit asks for sign-in. Complete profile setup, open Discover and Rankings, compare two artists and inspect forecast provenance. In the Lab, create a campaign in Studio and run a release decision in Label Simulator. Reopen the simulator to verify that the save persists.

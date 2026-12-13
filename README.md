# VYBE — The Breakout Lab

Run everything from the `vybe-frontend` directory. The Next.js app and embedded AI Studio are under `src/`, Intelligence is under `vybe-intelligence/` and the Label Simulator is under `services/label-simulator/`. Install Node.js 24 or newer and [uv](https://docs.astral.sh/uv/). Both Python services use Python 3.13.

## Start the workspace

In `vybe-frontend`, install the Node dependencies and create the local environment file.

```powershell
npm.cmd ci
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

Set the Firebase web app values in `.env.local` and enable the team's sign-in providers in Firebase. Set `LABEL_SIMULATOR_TOKEN` to a shared random secret. The local launcher and Next.js read the same file. Set a server-side Gemini or OpenAI key to enable provider generation. Studio displays its template generation mode when running offline.

Start each process in a separate terminal.

| Folder | Command | Address |
| --- | --- | --- |
| `vybe-frontend/vybe-intelligence` | `uv sync --locked` then `uv run --locked python -m app` | [Intelligence Swagger](http://127.0.0.1:8000/docs) |
| `vybe-frontend` | `npm.cmd run simulator` | [Label Simulator](http://127.0.0.1:8001) |
| `vybe-frontend` | `npm.cmd run dev -- --hostname localhost` | [VYBE](http://localhost:3000) |

Use `INTELLIGENCE_API_URL` and `LABEL_SIMULATOR_API_URL` to select the service instances. Use the actual trusted-network address if a teammate runs a service on another computer. The browser calls the Next.js application. Firebase stays required for the workspace and API gateways.

Optional warm-up from `vybe-intelligence` after the API starts.

```powershell
uv run --locked python -m scripts.warmup_demo --base-url http://127.0.0.1:8000/api/v1/intelligence
```

## Live chart data

Trend Radar, the market charts, the dashboard and the chart fit of niche artists use Apple Music, Deezer and YouTube charts collected by the app, with one set of VYBE genre categories for chart and catalog genres. Run `npm.cmd run charts:collect` to store the first charts. Growth appears after another collection at least 6 hours later. Set `YOUTUBE_API_KEY` to add YouTube. The [collection guide](vybe-intelligence/DATA_COLLECTION.md) covers sources, scheduling, storage and scores.

## Verify

```powershell
npm run lint
npm run typecheck
npm test
npm run build
```

See the [final audit](FINAL_AUDIT_REPORT.md), [demo checklist](DEMO_CHECKLIST.md) and [deployment guide](DEPLOY.md).

Run `node scripts/verify-intelligence.mjs` to check the live contract and sample journeys. Set `VYBE_VERIFY_SIMULATOR=1` and provide the simulator token in the environment to also sign an artist and schedule a campaign in an isolated test save. Set `VYBE_VERIFY_WIKIDATA=1` to check the live identity provider. Set `VYBE_LIVE_CHART_TESTS=1` and run `node --test test/music-charts-live.test.js` to check the live chart sources.

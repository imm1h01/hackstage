# VYBE platform integration report

## Scope and services

| Component | Source inspected and integration status |
| --- | --- |
| Frontend | `vybe-frontend`. The current Next.js routes, Firebase workspace, watchlist, navigation, Studio drafts and Label Simulator game remain in use. |
| Intelligence | Sibling `vybe-intelligence`. The frontend now uses the running API at `http://127.0.0.1:8000/api/v1/intelligence`. All 65 operations and schemas matched the checked-in OpenAPI document during verification. The backend calculations and model artifacts were left untouched. |
| AI Studio | Sibling `VYBE-AI Studio` and its embedded engine in `src/features/ai-studio`. The workspace uses the existing `/api/ai-studio/[action]` routes at `http://127.0.0.1:3000`. The separate FastAPI prototype in `VYBE/VYBE-AI-integration` has a different request schema and is outside this runtime. |
| Simulator | `services/label-simulator` in the frontend repository. The protected gateway forwards requests to `http://127.0.0.1:8001`. No separate simulator checkout was required. |

## Connected views

- Overview reads catalog size, observation period, aggregate activity, comparable growth and coverage. It loads market, Breakout and Lifecycle panels after the overview.
- Discover uses the 120-artist synthetic roster and the analytical endpoints. Rankings include a 14-day predictive view. Real Discover debounces local search and requests Wikidata live through a separate action.
- Synthetic profiles use the default unified response, observed stream history and on-demand signals, anomalies and similarity. Compare supports the common analysis window, pair comparisons and a behavioral PCA map.
- Forecast supports 7, 14 and 30 days, a historical cutoff and available 80% or 95% synthetic intervals. Observed lines remain visible if the forecast fails. Real profiles show Wikimedia pageviews, their provenance, derived indicators and independent ETS forecasts. Streaming availability is read separately from the authorized metric contract.
- Market Radar uses observed genre and country cohorts, opportunity scores, concentration and the underlying growth evidence. Genre links lead to filtered Discover results. Recommendations show observed evidence, projections and independent risks.
- Studio builds server-side artist evidence at the selected cutoff and sends observed and forecast evidence separately to the existing engine. Studio accepts a Wikipedia public-interest brief without transferring it to the simulator.
- The synthetic Studio-to-Simulator flow retains artist ID, cutoff, objective, concept, duration and channel allocation. A synthetic Discover scenario uses the latest observed simulated daily listeners to seed the virtual audience. Platform diversity, audience fit and saturation risk use disclosed neutral game inputs of 50/100. Game results and funds are virtual.

## Verification

| Check | Result |
| --- | --- |
| Next.js production build and startup | Passed. Browser rendered the public homepage and redirected the protected dashboard to sign-in. |
| Protected frontend routes | HTTP 401 confirmed for real search, AI Studio and Simulator without a session. |
| Intelligence runtime | Health, OpenAPI parity, catalog and growth evidence passed. The delivered smoke script checks pagination, predictive ranking, synthetic profile, history, forecasts and intervals, comparative evidence and recommendations. |
| Synthetic examples | Juno Flintlight returned its history, forecast and similar artists. Brindle Flintlight returned post-event risks. Brindle Starhollow returned a confirmed decline alongside a positive forecast. Jazz ranked first for relative opportunity with negative comparable aggregate growth and positive median artist growth. |
| Studio and Simulator | The embedded Studio generated its labeled template from live Intelligence evidence. The resulting plan signed Juno Flintlight and scheduled a two-week campaign in a separate test save using the actual Python simulator. |
| Real artist data | Local search and a 14-day ETS forecast passed for Michael Jackson and Kokoroko. Each history had 180 reported days. Both profiles reported authorized streaming history as unavailable. |
| Wikidata live | The live request returned provider status `unavailable` and included a local Shakira result. Live upstream identity resolution remains unverified. |
| Frontend checks | `npm run lint`, `npm run typecheck`, `npm test` and `npm run build` passed. The targeted typecheck covers the generated contracts and the request, chart and handoff adapters. |

The browser check stopped at the Firebase configuration gate. This checkout had no frontend Firebase settings or authenticated test session. API and engine verification covered the data and scenario workflows independently. Live model-provider generation also requires a configured Gemini or OpenAI key. The running backend reported the authorized real streaming dataset as `not_configured`.

## Start and demonstrate

1. In `vybe-intelligence`, run `uv sync --locked` and `uv run --locked python -m app`.
2. In `vybe-frontend`, run `npm ci`. Copy `.env.example` to `.env.local` and fill in the Firebase web app settings and the simulator token. Start `npm run simulator` and `npm run dev` in separate terminals.
3. Sign in, then open Overview → Discover → Juno Flintlight → Forecast → Recommendations → Studio → Label Simulator. Generate a strategy with simulator-supported channels and a whole-euro budget, then load it into Plan A.
4. Open Market → Jazz → Discover Jazz artists. Switch Discover to Real artists and search Michael Jackson or Kokoroko for Wikimedia history and a 14-day forecast.

The [shared startup guide](README.md) includes the warm-up and verification commands.

## Files

- Configuration and contracts include `.env.example`, `package.json`, `src/lib/contracts/intelligence.d.ts` and the Intelligence adapters under `src/lib/`.
- Views and application state live in `src/app/(platform)/` and the Intelligence, chart, search, workspace selection, AI Studio and Simulator components under `src/components/`.
- Gateway and handoff updates live in `src/app/api/`, `src/lib/lab-catalog.js`, `src/lib/intelligence-handoff.js`, `src/lib/lab-transfer.js` and `src/features/ai-studio/`.
- Verification and startup are documented in `scripts/verify-intelligence.mjs`, `test/intelligence.test.js`, `README.md` and `FRONTEND_INTEGRATION.md`.

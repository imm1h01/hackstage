# VYBE frontend integration

Run `npm run dev` and open `http://localhost:3000`. Use `npm run lint`, `npm test` and `npm run build` before merging.

| Route | Current behavior |
| --- | --- |
| `/` | Public VYBE presentation |
| `/dashboard` | Breakout overview, momentum charts, artists to watch |
| `/discover` | Search, combined filters, sorting, local watchlist |
| `/discover/[id]` | Artist metrics, momentum history, analysis, and direct links to that artist in Studio, Recruitment and Simulator |
| `/radar?trend=<id>` | Trend lifecycle filters, charts, risk comparison and related artists |
| `/rankings`, `/compare`, `/forecast`, `/market`, `/recommendations` | Breakout analysis tools |
| `/lab` | Lab overview |
| `/label` | Label Simulator with roster, plan comparisons, weekly campaigns, finances and seasons |
| `/studio` | Campaign strategy, concepts, content, release calendar, trend insights, evaluation and simulator handoff |
| `/recruitment` | Search and sort artists, compare up to three, and track shortlist stages and notes |
| `/cont` | Firebase profile, profile editing and sign-out |
| `/autentificare`, `/inregistrare`, `/parola-uitata` | Dedicated account screen and links to its registration and reset modes |

`src/components/site-header.js` contains the responsive header and sidebar. The dashboard, artist catalog, artist profile, radar and shared visual components are in `src/components/intelligence.js`. Each team can replace its route's `page.js` and keep the shared shell.

## Data adapter

Set `INTELLIGENCE_API_URL=http://127.0.0.1:8000/api/v1/intelligence` in the frontend's ignored `.env.local` and restart the app. Server components communicate directly with FastAPI. `NEXT_PUBLIC_INTELLIGENCE_API_URL` is accepted as an alternative configuration name and requests still run on the server. With neither variable set the UI uses 12 fictional artists and simulated history. A configured server returns its own data, loading failures and unavailable modules separately.

Paths below follow the integration guides. All are GET requests relative to the configured base. `src/lib/intelligence-api.js` owns response normalization and `src/lib/intelligence.js` combines modules for the UI. Match the provisional aliases against the final OpenAPI and JSON examples when available.

| Routes | API calls |
| --- | --- |
| Dashboard | `/datasets/summary`, `/artists`, `/rankings/breakout`, `/rankings/momentum`, `/market/trends`, `/market/opportunities` |
| Discover / Lab artist picker | `/artists`, plus `/features/summary` and `/rankings/breakout` for Discover |
| Artist profile | `/artists/{artist_id}` and `/artists/{artist_id}/intelligence`. Missing modules are requested individually via `history`, `trend-dna`, `signals`, `anomalies`, `breakout`, `lifecycle`, `similar`, and `recommendations` |
| Rankings | `/rankings/breakout`, `/rankings/momentum`, `/scoring/definitions` |
| Compare | `/artists`, then individual artist profiles |
| Radar and Market | `/market/trends`; Market additionally requests `/market/genres` and `/market/opportunities` |
| Forecast | `/artists/{artist_id}/history`, `/artists/{artist_id}/forecast` |
| Recommendations | `/artists/{artist_id}/recommendations` |

- `artist_id` is the canonical identifier. The adapter also recognizes legacy `id` and wrapped list or profile payloads. Normalized scores only come from response values. Missing values render as `N/A`.
- Catalog filtering, sorting and pagination operate on the records returned by the API. Server-side pagination and the `/artists/compare` request await the final query schema. Comparisons show analytical metrics only when the analysis window and date match.
- Forecasts are experimental. The view displays supplied predictions and bounds. Score sensitivity, forecast query controls and dedicated breakout history require the final backend contract.

The watchlist is stored in the browser. Studio draft keys are scoped to the signed-in account in that browser.

## AI Studio

Set `GEMINI_API_KEY` or `OPENAI_API_KEY` in the server environment to enable external generation. The Studio API loads the selected artist and available trend evidence from the server. It validates structured provider output and applies deterministic budget calculations. If credentials or a valid provider response are unavailable, the UI labels the result as a template fallback. Demo catalog inputs are visibly marked as simulated.

Use **Review in Label Simulator** to transfer the artist, objective, concept, budget and duration in the same tab. The simulator accepts whole euros and up to 84 campaign days, rounded up to whole weeks. The user signs the artist if needed, reviews and edits Plan A, then confirms the transaction. Studio channels without a simulator equivalent, such as Press and PR, must have zero allocation before transfer.

## Label Simulator

The Python engine and fictional artist catalog from the simulator archive are included in `services/label-simulator`. Run `npm run simulator` in a separate terminal with `uv` installed. It runs the engine at `127.0.0.1:8001`. Set `LABEL_SIMULATOR_API_URL` to override that address and use `LABEL_SIMULATOR_PORT` when starting the engine on a different port.

The launcher reuses an existing VYBE simulator on the requested port. If a different service is listening, it reports the conflict and leaves that service running.

Configure the same random `LABEL_SIMULATOR_TOKEN` in the Next.js server and the engine. With the local launcher both read it from the ignored `.env.local`. Keep the engine on a private interface. The Next.js gateway verifies the VYBE session, forwards approved game operations and maps each Firebase account to a separate save. Saves are stored under the ignored `services/label-simulator/.progress` directory by default. Override `VYBE_SIMULATOR_DATA_DIR` on deployments that use a persistent disk.

Amounts are virtual. Forecasts and weekly results come from the deterministic Python engine. Signing a Discover artist requires a country, monthly listener baseline, breakout score and all six normalized metrics. Discover demo listener baselines are synthetic. Imported campaign objectives and concepts are saved with the allocation and visible in campaign history.

## Recruitment

Recruitment uses the shared Lab catalog and marks fictional records as demo data. The shortlist, stages and notes are stored in the signed-in manager's browser. The stage reflects the manager's own tracking. Use **Test in Simulator** to review a candidate in the virtual artist market. The old `/arena` link redirects to Recruitment.

### Example campaign

On a fresh save, sign **NOVA** for €18,000. Open **Campaign desk**, set the seed to `42`, and enter these values in Plan A.

| Field | Value |
| --- | --- |
| Objective | Grow the audience for NOVA's new single |
| Weeks | 4 |
| Social media | €1,800 |
| Playlists | €1,200 |
| Creators | €1,000 |
| Live events | €2,000 |

Confirm the €6,000 Plan A to leave €76,000 in cash before the first week. Play four weeks and open **Roster & history** to see the result. To test **Compare plans** first, set Plan B to four weeks, €6,000 for Live events and €0 for the other channels.

## Firebase Authentication

Set `NEXT_PUBLIC_FIREBASE_API_KEY`, `NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN`, `NEXT_PUBLIC_FIREBASE_PROJECT_ID`, and `NEXT_PUBLIC_FIREBASE_APP_ID` in the ignored `.env.local` file using the Firebase web app settings. The storage bucket and messaging sender ID are optional for authentication. Set the same variables before building for deployment.

Enable the Email/Password and Google providers in Firebase Authentication. For Google, use an authorized domain such as `localhost` and add the production hostname before deployment.

The homepage is public. Workspace pages require the server session established by `POST /api/session`. The server verifies the Firebase ID token against Google signing keys and the configured project, and puts it in an expiring HttpOnly cookie. The browser refreshes the cookie when Firebase renews its ID token. Sign-out clears both the server cookie and the Firebase browser session. Deploy over HTTPS so the secure production cookie is available.

The Next.js gateway and server components guard the workspace. An independently deployed FastAPI API needs its own authentication when accessed outside this frontend.

## Realtime Database profiles

Set `NEXT_PUBLIC_FIREBASE_DATABASE_URL` to the HTTPS URL of the Realtime Database for the same Firebase project. Add it with the other public Firebase configuration before building. First sign-in after the server and browser session are verified opens the profile form when the account has no record. **My Account** reads and edits the resulting profile across browsers and devices.

The profile record is stored at `/profiles/<firebase-uid>`. Display name, industry role, organization and primary market are required. Existing accounts with missing fields open the same form with their saved values prefilled. Firebase rules deny listing the collection and allow each authenticated account to read and update only its own record. The rules validate the profile fields and timestamps and reject undeclared fields. The selected industry role is profile information. Application access continues to require a verified Firebase session.

Publish [database.rules.json](database.rules.json) to the target Realtime Database using Firebase Console or a Firebase CLI account with project access. The app checks that anonymous profile reads are denied before connecting the profile UI or submitting a profile. It exposes a retry on **My Account** when the database is unavailable.

```sh
firebase deploy --only database --project hackstage-fa491
firebase emulators:exec --only database --project demo-vybe-profile "node scripts/verify-profile-rules.mjs"
```

## Production release

1. Get the final Intelligence API base URL, OpenAPI definition and credentials if required from the backend team. Set `INTELLIGENCE_API_URL` on the Next.js server. Verify response fields and pagination, then test Discover, rankings, trends and Lab handoffs against real data.
2. Deploy Next.js and the Intelligence API over HTTPS. Configure the production domain in Firebase Authentication and register the public Firebase settings at build time. Store a rotated `GEMINI_API_KEY` and any private API credentials as hosting secrets.
3. If Label Simulator ships with the release, deploy its FastAPI service on a private network. Configure `LABEL_SIMULATOR_API_URL`, the shared `LABEL_SIMULATOR_TOKEN` and a persistent `VYBE_SIMULATOR_DATA_DIR`.
4. On the deployed URL, verify email and Google sign-in, password reset, first-time profile setup, profile access from two accounts, Gemini generation and its fallback, and the Studio-to-Simulator flow.

# VYBE frontend integration

The [root startup guide](README.md) runs the consolidated source tree. Use the [deployment guide](DEPLOY.md) for the public site and the [final audit](FINAL_AUDIT_REPORT.md) for current test results.

| Route | Current behavior |
| --- | --- |
| `/` | Public VYBE presentation |
| `/dashboard` | Live chart leaders, Romanian risers and niche artists ranked by chart fit |
| `/discover` | Search, combined filters including the VYBE genre categories, sorting, local watchlist |
| `/discover/[id]` | Artist metrics, momentum history, chart fit, analysis, and direct links to that artist in Studio, Recruitment and Simulator |
| `/radar?scope=<scope>` | Live genre trends, emerging and breakout rankings, niche alerts, chart leaders and source status |
| `/market?scope=<scope>` | Current Apple Music, Deezer and YouTube charts and their leaders |
| `/rankings`, `/compare`, `/forecast`, `/recommendations` | Breakout analysis tools |
| `/lab` | Lab overview |
| `/label` | Label Simulator with roster, plan comparisons, weekly campaigns, finances and seasons |
| `/studio` | Campaign strategy, concepts, content, release calendar, trend insights, evaluation and simulator handoff |
| `/recruitment` | Search and sort artists, compare up to three, and track shortlist stages and notes |
| `/cont` | Firebase profile, profile editing and sign-out |
| `/autentificare`, `/inregistrare`, `/parola-uitata` | Dedicated account screen and links to its registration and reset modes |

`src/components/site-header.js` contains the responsive header and sidebar. The dashboard, artist catalog, artist profile, radar and shared visual components are in `src/components/intelligence.js`. Each team can replace its route's `page.js` and keep the shared shell.

## Intelligence data

Follow the [shared startup guide](README.md) to start the services. The Next.js server uses `INTELLIGENCE_API_URL`, which defaults to `http://127.0.0.1:8000/api/v1/intelligence`. The app displays service errors when the backend cannot be reached. The frontend consumes the backend's generated contracts under `src/lib/contracts`.

| View | Intelligence API requests |
| --- | --- |
| Overview | Live chart rankings, `/real/niche/catalog-summary` for chart fit, `/real/niche/artists` |
| Synthetic Discover | `/artists`, `/features/summary`, `/rankings/breakout`, `/lifecycle/summary` |
| Synthetic artist | `/artists/{id}/intelligence` and `/history`, with signals and similarity available on demand |
| Real artist | `/real/artists/search`, `/real/artists/{id}`, public-interest history, intelligence and forecast, plus authorized streaming routes when enabled |
| Rankings / Compare | `/rankings/breakout`, `/rankings/momentum`, 14-day `/rankings/predictive-breakout`, `/artists/compare`, `/similarity/map` |
| Forecast / Recommendations | `/artists/{id}/history`, `/artists/{id}/forecast`, `/artists/{id}/recommendations` |

Synthetic observations come from the fictional Intelligence catalog. Real public-interest views come from Wikimedia Analytics and carry article, period and license provenance. Real streaming views depend on the artist's authorized metrics. Forecasts are experimental, and interval bands render only for supplied bounds.

## Live chart data

Trend Radar, the market charts, the dashboard, chart fit and the AI Studio trend evidence read the charts that the Next.js app collects from Apple Music, Deezer and YouTube. `src/lib/music-charts/` holds the adapters, storage and scoring, and `src/components/live-charts.js` renders them. `/api/v1/music/{source}/{region}`, `/api/intelligence/global-leaders`, `/api/intelligence/romania-emerging` and `/api/intelligence/chart-trends` serve the same data to signed-in users and to services with `CRON_SECRET`. See the [collection guide](vybe-intelligence/DATA_COLLECTION.md).

Chart genres and catalog genres use one set of VYBE genre categories from `src/lib/music-charts/genres.js`. The dashboard, `/rankings`, `/discover/[id]` and `/recommendations` rank niche catalog artists by chart fit: the share of the chosen scope's chart weight that lies in the artist's genre categories. `src/lib/chart-fit.js` combines the scope summary with `/real/niche/catalog-summary`. Chart pages open on the scope in `?scope=`, or on the primary market of the user's profile when VYBE collects charts there. The Discover genre filter lists the same categories and sends each category's catalog genres as repeated `genre` parameters. AI Studio adds the artist's catalog genre to the trend of its category, so its genre match uses the same categories. The app no longer calls the deprecated `/real/market` routes.

The watchlist is stored in the browser. The workspace shares the selected artist and analysis cutoff through supported navigation. Studio drafts are scoped to the signed-in account in that browser.

## AI Studio

Set `GEMINI_API_KEY` or `OPENAI_API_KEY` in the server environment to enable external generation. The Studio API loads the selected artist and same-cutoff Intelligence evidence on the server. It supports Wikipedia public-interest interpretation without a simulator transfer. It validates structured provider output and applies deterministic budget calculations. If credentials or a valid provider response are unavailable, the UI labels the result as a template fallback. Demo catalog inputs are visibly marked as simulated.

Use **Review in Label Simulator** to transfer the artist, objective, concept, budget and duration in the same tab. The simulator accepts whole euros and up to 84 campaign days, rounded up to whole weeks. The user signs the artist if needed, reviews and edits Plan A, then confirms the transaction. Studio channels without a simulator equivalent, such as Press and PR, must have zero allocation before transfer.

## Label Simulator

The Python engine and fictional artist catalog from the simulator archive are included in `services/label-simulator`. Run `npm run simulator` in a separate terminal with `uv` installed. It runs the engine at `127.0.0.1:8001`. Set `LABEL_SIMULATOR_API_URL` to override that address and use `LABEL_SIMULATOR_PORT` when starting the engine on a different port.

The launcher reuses an existing VYBE simulator on the requested port. If a different service is listening, it reports the conflict and leaves that service running.

Configure the same random `LABEL_SIMULATOR_TOKEN` in the Next.js server and the engine. With the local launcher both read it from the ignored `.env.local`. Keep the engine on a private interface. The Next.js gateway verifies the VYBE session, forwards approved game operations and maps each Firebase account to a separate save. Saves are stored under the ignored `services/label-simulator/.progress` directory by default. Override `VYBE_SIMULATOR_DATA_DIR` on deployments that use a persistent disk.

Amounts are virtual. Forecasts and weekly results come from the deterministic Python engine. Signing a synthetic Discover artist seeds a hypothetical game audience from the latest observed simulated daily listeners. Unsupported platform diversity, audience fit and saturation risk use the disclosed neutral game baseline of 50/100. The simulator preserves its built-in label catalog and campaign mechanics. Imported campaign objectives and concepts are saved with the allocation and visible in campaign history.

## Recruitment

Recruitment uses the shared Lab catalog and marks fictional records as demo data. The shortlist, stages and notes are stored in the signed-in manager's browser. The stage reflects the manager's own tracking. Use **Test in Simulator** to review a candidate in the virtual artist market. **A&R Arena** offers three scouting missions with artists from the fictional simulator catalog.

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

1. Set the deployed `INTELLIGENCE_API_URL` on the Next.js server. Verify the service OpenAPI and test the synthetic and public-interest journeys against that instance.
2. Deploy Next.js and the Intelligence API over HTTPS. Configure the production domain in Firebase Authentication and register the public Firebase settings at build time. Store a rotated `GEMINI_API_KEY` and any private API credentials as hosting secrets.
3. If Label Simulator ships with the release, deploy its FastAPI service on a private network. Configure `LABEL_SIMULATOR_API_URL`, the shared `LABEL_SIMULATOR_TOKEN` and a persistent `VYBE_SIMULATOR_DATA_DIR`.
4. On the deployed URL, verify email and Google sign-in, password reset, first-time profile setup, profile access from two accounts, Gemini generation and its fallback, and the Studio-to-Simulator flow.

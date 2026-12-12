# VYBE universal artist search

The existing **Discover → Real artists** flow now searches the VYBE catalog, MusicBrainz and Wikidata. Type for debounced local results, then select **Search live providers** to expand the search. Results show the identities and source metadata available from each provider. **Load more artists** continues from the returned offset. Exact names and aliases rank ahead of partial matches. Shared provider identifiers support deduplication, and distinct same-name artists keep distinct links.

Selecting a result opens the existing Discover profile. Provider-qualified IDs resolve by MusicBrainz artist ID or Wikidata item ID. A bounded local SQLite cache keeps previously returned discovery identities available after a restart during an upstream outage. Profile views can load cumulative ListenBrainz community totals and ranked recordings and release groups, with source and retrieval time. Verified English Wikipedia articles can use recent Wikimedia daily pageviews with the existing public-interest analytics and forecast endpoints. Artists without available pageviews still have a profile and can open AI Studio with available identity and listening evidence. The Label Simulator continues to accept its existing compatible synthetic scenarios.

## Routes

| Method and route | Purpose |
| --- | --- |
| `GET /api/intelligence/real-search?q=…&live=true&offset=0` | Signed-in Next.js gateway. `live=false` searches the local catalog. |
| `GET /api/v1/intelligence/real/artists/search?q=…&live=true&limit=12&offset=0` | Unified search, legacy Wikidata status, per-provider statuses and `next_offset`. |
| `GET /api/v1/intelligence/real/artists/{artist_id}` | Stable identity, source identifiers and capability map. |
| `GET /api/v1/intelligence/real/artists/{artist_id}/listening` | On-demand ListenBrainz community counts and popular recordings and releases. |
| `GET /api/v1/intelligence/real/artists/{artist_id}/public-interest` | Observed Wikipedia pageviews. Add `/intelligence` for statistical indicators or `/forecast?horizon_days=7` for an experimental forecast. |

### Upstream APIs

- MusicBrainz artist search uses `GET https://musicbrainz.org/ws/2/artist/`. Artist lookup uses `GET https://musicbrainz.org/ws/2/artist/{mbid}?fmt=json&inc=aliases%2Burl-rels`. [Search and lookup documentation](https://musicbrainz.org/doc/MusicBrainz_API/Search) · [Rate limits](https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting)
- ListenBrainz uses `POST https://api.listenbrainz.org/1/popularity/artist` and `GET /1/popularity/top-recordings-for-artist/{mbid}` and `GET /1/popularity/top-release-groups-for-artist/{mbid}`. [ListenBrainz popularity API](https://listenbrainz.readthedocs.io/en/latest/users/api/popularity.html)
- The integration uses Wikidata `wbsearchentities` and `wbgetentities`, plus Wikimedia Analytics `GET https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{title}/daily/{start}/{end}`.

## Live verification

On 2026-12-12, the expanded search found the intended identity in the top five for **12 of 12 queries**, up from **10 of 12** with the previous local plus Wikidata search. Eleven intended identities were outside the local roster. Implant Pentru Refuz and Sâmbăta Morților were the two new top-five hits. Ten selected profiles returned ListenBrainz counts. Eight had Wikipedia history, and four had no verified English Wikipedia article available during the run.

The previous catalog method took a median **0.65 s**. The expanded search took a median **4.19 s** through the local HTTP API, including upstream time and retries. MusicBrainz was rate limited on 3 of 12 searches and Wikidata supplied the matching identities for those queries. ListenBrainz counts below were retrieved during the run. The same-name Nirvana target was the US band, Wikidata Q11649.

| Query | Previous top five | Selected identity | Expanded latency | ListenBrainz listens / listeners | Wikimedia history |
| --- | --- | --- | ---: | ---: | ---: |
| Janet Jackson | Yes | [Q131324](https://www.wikidata.org/wiki/Q131324) | 3.39 s | 4,602,053 / 115,672 | 365 days |
| Nine Inch Nails | Yes | [Q11647](https://www.wikidata.org/wiki/Q11647) | 6.37 s | 53,916,929 / 289,853 | 365 days |
| Björk | Yes | [Q42455](https://www.wikidata.org/wiki/Q42455) | 5.37 s | 28,234,458 / 279,103 | 365 days |
| Șuie Paparude | Yes | [Q423377](https://www.wikidata.org/wiki/Q423377) | 4.18 s | 8,697 / 200 | 365 days |
| Subcarpați | Yes | [Q18548263](https://www.wikidata.org/wiki/Q18548263) | 5.90 s | 54,446 / 937 | 365 days |
| Implant Pentru Refuz | No | [MusicBrainz](https://musicbrainz.org/artist/23b652d1-85fd-495b-a834-150f76997728) | 5.90 s | 9,476 / 359 | Unavailable |
| Dordeduh | Yes | [Q104963343](https://www.wikidata.org/wiki/Q104963343) | 2.38 s | 73,570 / 3,723 | Unavailable |
| Negură Bunget | Yes | [Q1429330](https://www.wikidata.org/wiki/Q1429330) | 2.54 s | 771,291 / 14,566 | 365 days |
| Slauson Malone 1 | Yes | [Q141620434](https://www.wikidata.org/wiki/Q141620434) | 4.20 s | Unavailable | 365 days |
| The :Egocentrics | Yes | [Q106313340](https://www.wikidata.org/wiki/Q106313340) | 5.58 s | 35,559 / 1,715 | Unavailable |
| Sâmbăta Morților | No | [MusicBrainz](https://musicbrainz.org/artist/12df109d-8204-47ec-9d8a-80eedf886553) | 2.00 s | Unavailable | Unavailable |
| Nirvana | Yes | [Q11649](https://www.wikidata.org/wiki/Q11649) | 4.06 s | 56,902,893 / 436,672 | 180 days |

Nine Inch Nails, Björk and Nirvana each returned five recordings and five release groups. The additional alias query `Wiccan Rede` and accent-free partial query `Negura Bun` both resolved Negură Bunget. The Japanese-script query `森田童子` returned a MusicBrainz artist entry with that name.

The US and UK Nirvana bands appeared under distinct IDs on separate result pages. The live Negură Bunget profile produced a seven-day ETS pageview forecast. Sâmbăta Morților reopened by MusicBrainz ID after stopping and restarting the Intelligence process.

## Checks

- Frontend production build, ESLint, TypeScript, and 41 Node tests passed.
- All 367 Intelligence tests passed before the final search refinements and outage cache. Twenty focused backend tests passed on the final code, including restart during provider outage, partial provider failure, same-name identities, verified identity merging, and live-pageview pipeline behavior with provider fixtures. Ruff lint and formatting checks passed. Dataset validation verified the committed synthetic data hashes.
- Both Label Simulator release tests passed. Real-artist evidence stays out of the simulator's stream and listener inputs.
- The production frontend redirected Discover to the existing sign-in page in a browser. This checkout had no Firebase web configuration, so the signed-in search, profile and Studio browser journeys remain unverified. Provider integrations were exercised through the running Intelligence API and through focused route tests.
- No Spotify or YouTube credentials were configured. The optional providers and 100-query run were skipped.
- The Docker image was not built in this environment.

## Local startup

From the `hackstage` repository root, install the frontend dependencies and create your local configuration.

```powershell
npm.cmd ci
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

Set the team's `NEXT_PUBLIC_FIREBASE_*` values in `.env.local` and enable its sign-in methods in Firebase. Set `LABEL_SIMULATOR_TOKEN` to a shared random secret for the simulator launcher and Next.js. The example uses loopback for both service URLs. Install Node.js 24 or newer, Python 3.13 and `uv` per the repository setup. On Windows, `py -3.13 -m uv` can replace `uv` for the Intelligence commands when uv was installed with pip. The simulator launcher requires the `uv` executable on PATH.

Start each process in a separate terminal.

| Folder under `hackstage` | Command | Address |
| --- | --- | --- |
| `vybe-intelligence` | `uv sync --locked` then `uv run --locked python -m app` | [Intelligence API docs](http://127.0.0.1:8000/docs) |
| Repository root | `npm.cmd run simulator` | [Simulator](http://127.0.0.1:8001/) |
| Repository root | `npm.cmd run dev -- --hostname localhost` | [VYBE Real Artists](http://localhost:3000/discover?mode=real) |

MusicBrainz and ListenBrainz use public access. `MUSICBRAINZ_USER_AGENT` and `WIKIDATA_USER_AGENT` can override the default project contact. The MusicBrainz limiter and provider caches operate inside the Intelligence process.

The identity fallback defaults to `vybe-intelligence/private/real-identities.sqlite3` for local startup. Set `REAL_IDENTITY_CACHE_PATH` to a writable persistent path when deploying with replaceable containers.

## Modified files

- **Discover and Studio UI** `src/components/real-artist-search.js`, `src/components/ai-studio.js`, `src/app/(platform)/discover/[id]/page.js`, `src/app/(platform)/studio/page.js`.
- **Next.js routes and artist context** `src/app/api/intelligence/real-search/route.js`, `src/app/api/ai-studio/[action]/route.js`, `src/lib/intelligence-http.js`, `src/lib/intelligence-handoff.js`, `src/lib/intelligence-values.js`, `src/lib/lab-catalog.js`, `src/features/ai-studio/intelligence.js`, `src/lib/contracts/intelligence.d.ts`.
- **Intelligence runtime** `vybe-intelligence/app/data/musicbrainz.py`, `vybe-intelligence/app/data/listenbrainz.py`, `vybe-intelligence/app/data/wikidata.py`, `vybe-intelligence/app/data/pageviews.py`, `vybe-intelligence/app/data/artist_identity_cache.py`, `vybe-intelligence/app/intelligence/real.py`, `vybe-intelligence/app/intelligence/public_interest.py`, `vybe-intelligence/app/schemas/real.py`, `vybe-intelligence/app/api/intelligence/real.py`, `vybe-intelligence/app/core/config.py`, `vybe-intelligence/app/main.py`, `vybe-intelligence/vybe_collector/contract.py`, `vybe-intelligence/scripts/collect_pageviews.py`, `vybe-intelligence/.env.example`, `vybe-intelligence/Dockerfile`.
- **Tests and contracts** `vybe-intelligence/tests/test_universal_search.py`, `vybe-intelligence/integration/openapi.json`, `vybe-intelligence/integration/types.ts`. Updated files under `vybe-intelligence/integration/examples/` are `real_artist_search.json`, `real_artists.json`, `real_artist_profile.json`, `real_artist_intelligence.json`, `public_interest_history.json`, `public_interest_intelligence.json`, and `public_interest_forecast.json`.
- **Documentation** `vybe-intelligence/docs/disclosures.md`, `vybe-intelligence/integration/README.md`, `UNIVERSAL_SEARCH_REPORT.md`.

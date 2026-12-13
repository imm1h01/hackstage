# Live chart data collection

The VYBE Next.js app collects public music charts from Apple Music, Deezer and YouTube, keeps their history and turns them into explainable artist scores. The code is in the Next.js app at the repository root, under `src/lib/music-charts/`. This Python service does not run it. The document lives here with the other data disclosures.

Trend Radar (`/radar`), the market charts (`/market`), the dashboard, the VYBE score of underground artists (`/rankings`, `/discover/{id}`, `/recommendations`) and the AI Studio trend evidence read only these observations. Chart genres and the genres of niche catalog artists are sorted into the same VYBE genre categories, so every page compares the same categories. No demo or static trend data remains, and the app no longer uses the ListenBrainz community benchmark, ListenBrainz listener counts or Wikipedia pageviews. When nothing has been collected, the pages say so and explain how to run a collection.

The pages do not name the data sources. The only exception is the trend source switch of Trend Radar, which shows the overall trends or the trends of one scored source. Provenance stays in the API responses, in this document and in `docs/disclosures.md`.

The sources publish only their current charts, so earlier days or hours cannot be collected after the fact. History starts with the first collection and grows with every scheduled run.

## Sources

| Source | Request | Key | Charts |
| --- | --- | --- | --- |
| Apple Music | `GET https://rss.marketingtools.apple.com/api/v2/{storefront}/music/most-played/100/songs.json` | None | Top 100 most played songs in RO, US, GB, DE, FR |
| Deezer | `GET https://api.deezer.com/playlist/{id}` | None | Official "Deezer Charts" playlists, 100 tracks each |
| Deezer albums | `GET https://api.deezer.com/album/{id}` | None | Genres of the albums of charted Deezer tracks |
| YouTube | `GET https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics&chart=mostPopular&videoCategoryId=10&regionCode={code}&maxResults=50&key=…` | `YOUTUBE_API_KEY` | 50 most popular music videos in RO, US, GB, DE, FR |

None of these sources publishes play or stream counts. `playCount` is always `null`. Growth is measured from chart positions and, where allowed, from YouTube view counts.

### Apple Music

- The Apple Marketing Tools RSS feed is free JSON without a key. It gives positions, the full artist credit, the primary artist's URL, Apple track and artist IDs, genres, the release date and a link.
- The old host `rss.applemarketingtools.com` now answers HTTP 301 to `rss.marketingtools.apple.com`, which the adapter calls directly.
- `artistName` lists every credited artist. The adapter takes the primary artist from the slug of `artistUrl`, so a group name that contains a comma or an ampersand stays whole.
- Genre names are localized per storefront ("Musik", "Musique"). The adapter maps Apple genre IDs to English labels and ignores the root genre 34 ("Music"). The labels are sorted into VYBE genre categories (see [Genre categories](#genre-categories)).

### Deezer

- The adapter reads playlists published by the Deezer Charts account (user 637006841) and rejects a playlist with another owner.

  | Region | Playlist | ID |
  | --- | --- | --- |
  | Worldwide | Top Worldwide | 3155776842 |
  | Romania | Top Romania | 1279117071 |
  | United States | Top USA | 1313621735 |
  | United Kingdom | Top UK | 1111142221 |
  | Germany | Top Germany | 1111143121 |
  | France | Top France | 1109890291 |

- The `/chart/0/tracks` endpoint follows the caller's location. In a check from Romania during implementation, only 36 of its 100 tracks were in the Top Worldwide playlist, so VYBE uses the playlists.
- Stored fields include the ISRC, Deezer's `rank` popularity score and `time_add`. `rank` is a popularity score, not a stream count, and no score uses it. `time_add` is the time Deezer added the track to the playlist. It is stored but not used: in the first collection, 22–35% of the tracks of most chart playlists, and 92 of the 100 tracks of Top Romania, had been added in the previous 48 hours, which points to playlist rebuilds rather than chart entries.
- Playlist tracks carry no genre. In a check during implementation, only 25% of the Top Romania artists also appeared with an Apple Music genre (52–70% in the other regions). The collector therefore reads the genres of each charted album from `/album/{id}`. Deezer localizes genre names by the caller's country ("Dans", "Alternativă"), so the adapter maps the 21 genre IDs of Deezer's `/genre` list to English names and lists the album's primary genre (`genre_id`) first. Unknown IDs keep Deezer's name.
- A run looks up at most 200 albums within 25 seconds, starting at most one request every 125 ms, with three at a time. Results are kept in the `catalog/deezer-albums` document, so later runs look up only new albums. Albums without genres are checked again after 30 days, and albums that no chart has listed for 90 days are dropped. A failed lookup is retried at the next run. Deezer's "no data" answer (code 800) is stored as an album without genres. The limits are in `COLLECTION` in `config.js`.
- On 2026-12-13 the six chart playlists listed 289 different albums. The first run looked up 200 of them and left 89 for the next run. 60 of the 200 albums had no Deezer genre (`genre_id` −1), and the ten checked were Christmas albums. Such tracks take their artist's category when the artist has one.
- Deezer reports errors inside HTTP 200 responses as `{"error": {"code": …}}`. Quota errors (code 4) and busy errors (code 700) are retried once after 1.6 seconds. Code 800 means no data.
- Deezer's API documentation and terms are behind a developer login. Accept and review them for your use case.

### YouTube

- One `videos.list` call costs 1 quota unit, and every request costs at least one unit, including invalid ones. Projects start with 10,000 units a day for endpoints like this one. A full run uses 5 units, so two runs a day use 10. The quota resets at midnight Pacific Time. [Quota costs](https://developers.google.com/youtube/v3/determine_quota_cost)
- YouTube has no artist field. The adapter reads the "Artist - Title" convention of music video titles and falls back to the channel name. `artistConfidence` records which one was used. Artist names already collected from Apple and Deezer resolve collaborations such as "A x B - Song".
- Videos outside the Music category (10) are skipped.

#### YouTube API policies

The [YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies) limit what VYBE may do with data fetched with an API key.

- III.E.4: statistics fetched with an API key may be stored for at most 30 days, after which they must be deleted or refreshed. VYBE stores YouTube snapshots and history points for at most 30 days. Each collection run deletes older YouTube data, and readers ignore it until then.
- III.E.4: API data may not be used to create new or derived data or metrics. III.L allows derived metrics only for audited developers with analytics use cases who have applied for permission. [Derived metrics policy](https://developers.google.com/youtube/terms/derived-metrics-policy)
- III.E.2 restricts aggregating API data.

VYBE therefore shows YouTube charts as published, with positions and current view counts, and keeps them out of every score, signal and movement calculation. Set `VYBE_YOUTUBE_DERIVED_METRICS=approved` only if Google has approved the project for derived metrics. Then YouTube charts feed the scores, and view counts measure growth. Review the policies before setting `YOUTUBE_API_KEY` in production.

#### Set up the YouTube key

1. In the [Google Cloud console](https://console.cloud.google.com/), select or create a project, open **APIs & Services → Library** and enable **YouTube Data API v3**.
2. Open **APIs & Services → Credentials**, create an API key and restrict it to YouTube Data API v3.
3. Set `YOUTUBE_API_KEY` in `.env.local` for local runs, in `deploy/.env.production` for Docker Compose or in the Vercel project's Production environment. Never commit it.
4. Leave `VYBE_YOUTUBE_DERIVED_METRICS` empty unless the project has the approval described above.

The key is sent only to `www.googleapis.com`. Stored endpoints, snapshots, run reports and API responses never contain it. Without a key, YouTube charts are reported as "not configured" and Apple Music and Deezer are collected as usual.

## Normalized format

Every adapter returns entries in one format. `src/lib/music-charts/adapters/` holds one file per source.

| Field | Meaning |
| --- | --- |
| `source` | `apple`, `deezer` or `youtube` |
| `country` | ISO country code of the chart, `null` for the worldwide chart |
| `chartPosition` | Position from 1, renumbered after unusable entries are skipped |
| `artistName` | Primary artist |
| `artistCredit` | Full credit as published |
| `artistKey` | Accent- and punctuation-free name used to match artists across sources |
| `songTitle` | Song title, without video labels such as "(Official Video)" for YouTube |
| `trackId` | Source-prefixed ID: `apple:…`, `deezer:…` or `youtube:…` |
| `sourceArtistId` | Source-prefixed artist or channel ID |
| `isrc` | Deezer ISRC |
| `sourceAlbumId` | Deezer album ID (`deezer:…`), used to look up genres |
| `genres` | Apple genre labels, or the Deezer album genres the collector adds |
| `releaseDate`, `publishedAt` | Apple release date, YouTube publication time |
| `playCount` | Always `null` |
| `viewCount`, `likeCount`, `commentCount` | YouTube statistics at fetch time |
| `popularity` | Deezer `rank` popularity score |
| `chartEntryAt` | Deezer `time_add` |
| `url`, `artworkUrl` | HTTPS links to the source |

A snapshot wraps the entries with `target` (`apple:ro`), `fetchedAt`, `sourceUpdatedAt`, `runId`, `attempts`, the `endpoint` without keys, a SHA-256 `contentHash`, `entryCount`, `schemaVersion` and `provenance` (`kind: "observed"` and the source terms).

Entries without an artist, a title or an ID are skipped. A chart with fewer than 10 usable entries is rejected with `insufficient_entries`.

## Collection run

`collectCharts` in `src/lib/music-charts/collector.js` runs once per trigger.

1. It applies pending storage migrations.
2. It fetches the Apple Music and Deezer charts, four at a time, then the YouTube charts. Deezer charts get their album genres from the album document or from new lookups.
3. Each request has an 8-second timeout and up to 3 attempts. Network errors, timeouts, HTTP 429 and 5xx responses and invalid JSON are retried after 400–800 ms and then 800–1,200 ms, or after `Retry-After` when it is at most 5 seconds. Other HTTP 4xx responses fail at once.
4. A successful chart replaces the latest snapshot and adds a history point.
5. A failed chart keeps its previous snapshot. The run reports it as `stale`, or as `failed` when no snapshot exists. Rankings keep using the stale snapshot, and the pages label it "Stale · last good data".
6. It deletes YouTube data older than 30 days.
7. It recomputes the rankings of every scope and adds a run report. The last 40 reports are kept.

A run report lists each chart's status, entry count, attempts, duration and error, the counts of `ok`, `stale`, `failed` and `notConfigured` charts, and a summary of each scope. With all regions and no YouTube key, a run fetches 11 charts. Locally, runs took 4–10 seconds without album lookups. The first run with 200 album lookups took 35 seconds. The album budget keeps a run within the 60 seconds that the cron route allows.

Charts come in six regions: `global` (Deezer only), `ro`, `us`, `gb`, `de` and `fr`. `VYBE_CHART_REGIONS=ro,global` limits collection to some regions.

## Scheduling

Every scheduler calls the same collection. Pick the one that matches the deployment.

### Vercel Cron

`vercel.json` defines two daily jobs, at 06:00 and 18:00 UTC, which call `GET /api/cron/collect-charts?slot=morning` and `?slot=evening`. Vercel sends `Authorization: Bearer <CRON_SECRET>`.

1. Set `CRON_SECRET` to a random value of at least 16 characters in the project's Production environment. The route answers 503 without it and 401 to any other token.
2. Configure the Firebase store described under [Storage](#storage). Serverless functions keep no files between invocations. Without Firebase, each run sees only its own data in `/tmp`, and the pages say storage is temporary.
3. Deploy to Production, because cron jobs run only on production deployments. Then check that both jobs appear in the project's Cron Jobs settings and that each run returns HTTP 200. `vercel.json` uses Vercel Services, and the Services documentation does not mention cron jobs, so confirm this on the first deployment.

On the Hobby plan each cron job runs at most once a day, within the hour of its schedule, which is why there are two jobs instead of one 12-hour expression. Vercel does not retry a failed job and can deliver one twice. A second run within 30 minutes replaces the previous history point instead of adding one. The route allows 60 seconds per run.

### Self-hosted server

On `next start` and Docker Compose, set `VYBE_CHARTS_SCHEDULE_HOURS` to an interval from 1 to 24 hours. `src/instrumentation.js` then starts a timer inside the Next.js server process. It skips the start-up run when a run finished within the interval. `compose.yaml` sets 12 hours and keeps the data in the `charts_data` volume at `/app/.vybe-data`.

### Command line and other schedulers

```powershell
npm run charts:collect
npm run charts:collect -- --regions=ro,global
npm run charts:collect -- --json
```

The command reads `.env.local`, writes to the configured store and exits with code 1 when no chart could be collected or kept. Use it from cron, Windows Task Scheduler or a CI schedule. A scheduler can also call the route of a running deployment.

```bash
curl -fsS -H "Authorization: Bearer $CRON_SECRET" https://YOUR_HOST/api/cron/collect-charts
```

## Storage

The store keeps these JSON documents.

| Document | Content |
| --- | --- |
| `meta` | Schema version and applied migrations |
| `runs` | The last 40 run reports |
| `latest/<source>-<region>` | Latest snapshot of one chart |
| `history/<source>-<region>` | Up to 120 history points of one chart |
| `scopes/<scope>` | Rankings, genre trends, chart previews and source status of one scope |
| `catalog/deezer-albums` | Genres of the Deezer albums seen in the charts, with the time of the last check and of the last chart listing. About 20–35 KB. |

A history point holds the run ID, fetch time, content hash, chart size and `[trackId, position, artistKey, viewCount, labels]` for every entry, where `labels` are up to three source genre labels. Points written by earlier versions of the collector hold Apple genre counts instead of labels, and their tracks take their artist's category. With two runs a day, 120 points cover about 60 days. YouTube points are kept for 30 days.

| `VYBE_CHARTS_STORE` | Where | Use |
| --- | --- | --- |
| `file` (default) | `.vybe-data/music-charts`, or `VYBE_CHARTS_DATA_DIR` | Local development, `next start`, Docker Compose |
| `firebase` | Firebase Realtime Database, under `musicCharts/<environment>` | Vercel and other serverless hosts. Selected automatically when `VYBE_CHARTS_FIREBASE_CREDENTIALS` is set |
| `memory` | Process memory | Tests |

The file store writes each document to a temporary file and renames it into place. `.vybe-data/` is ignored by Git and Docker.

### Firebase Realtime Database

1. In the Firebase project of the app, create a service account with the **Firebase Realtime Database Admin** role and download a JSON key.
2. Set the JSON as the secret `VYBE_CHARTS_FIREBASE_CREDENTIALS`. The database URL defaults to `NEXT_PUBLIC_FIREBASE_DATABASE_URL`, and `VYBE_CHARTS_FIREBASE_DATABASE_URL` overrides it.
3. Deploy the rules: `firebase deploy --only database --project YOUR_PROJECT_ID`. Check first whether the target project has rules to keep. Deploy them again whenever `database.rules.json` changes. The `catalog` entry was added for the album document. Under older rules the album genres are not saved, and each run looks them up again.

The store signs a Google OAuth token with the service account and calls the database REST API. Each request acts as the uid `vybe-music-charts-<environment>`, and `database.rules.json` limits that uid to `musicCharts/<environment>`. The environment comes from `VYBE_CHARTS_ENVIRONMENT`, then `VERCEL_ENV`, then `production` or `development`. Documents are stored as JSON strings. Read-modify-write updates use ETags and retry on conflicts.

The latest snapshots and scope summaries take about 1.5 MB. A full history document is about 0.5 MB. Once histories are full, a run reads and writes roughly 25 MB, which is about 1.5 GB a month at two runs a day. These figures are estimates from the local documents. Check them against your Firebase plan.

### Migrations

`meta.schemaVersion` records the storage schema. To add a field:

1. Increase `SCHEMA_VERSION` in `src/lib/music-charts/config.js`.
2. Give the field a default in `upgradeSnapshot` or `upgradeHistory` in `snapshot.js`, so older documents read like new ones.
3. Add a step to `migrations` in `store.js` that rewrites stored documents. Each step must be safe to run more than once.

Each collection run applies the pending steps before it writes anything.

## Scores

The scoring version is `vybe-chart-scores-3`. Weights and thresholds are in `SCORING` in `config.js`. Change `SCORING_VERSION` with any change to them. Every response carries the version and the methodology text.

A scope groups the charts one ranking combines. `ro`, `us`, `gb`, `de` and `fr` use the Apple Music, Deezer and YouTube charts of that country. `global` uses Deezer Top Worldwide with the Apple and YouTube charts of the US, UK, Germany and France, because Apple and YouTube publish no worldwide chart. YouTube charts count only when derived metrics are approved.

| Score | Formula |
| --- | --- |
| Position score | `100 × (1 − ln(position) / ln(size + 1))`. #1 scores 100 and the last place is close to 0. |
| Leader score | Mean position score over the scope's available charts, using the artist's best position in each. A chart without the artist counts as 0. |
| Growth score | `100 × clip(1 − (M_base / M_now)^e, 0, 1)`, where `M` is the play proxy `1 / position`, or YouTube views when approved, and `e = 24 / h` for a baseline `h` hours old when `h` is over 24, otherwise 1. Over a day or less this is `(previous position − current position) / previous position`. A new entry climbs from `size + 1`. The artist's value is the mean over charts with a measured change. |
| Emerging score | `growth × (1 − 0.5 × leader / 100)` |
| Breakout index | `0.6 × leader + 0.4 × growth` |

The baseline is the stored observation closest to 24 hours before the latest one, between 1 and 72 hours old. Until a second collection at least 1 hour after the first exists, nothing is measured, and the emerging and breakout rankings are empty with the reason `growth_needs_baseline`.

Version 1 required a baseline at least 6 hours old and extrapolated every interval to 24 hours, which turned a one-place climb within an hour into a near-maximal score. Version 2 accepts baselines from 1 hour, because charts change within the hour: on 2026-12-13, 74 of the 100 Apple Music Romania positions changed between two collections 40 minutes apart, while the Deezer playlists did not change. It no longer extrapolates intervals shorter than a day, so growth over a few hours shows only the movement observed in them. A collection 4 hours after the previous one measured growth for all 132 artists of the `ro` charts. Pages recompute summaries stored by an earlier scoring version from the stored snapshots.

Version 3 gives the genre history one point per collection run instead of one per day. Points of different charts less than 20 minutes apart belong to one run, and a chart missing from a run counts with its previous observation for up to 36 hours. The change in share compares the latest run with the previous one. None of the sources publishes earlier charts, so the history starts with the first collection and grows with each one; VYBE adds no estimated past points.

The design document proposed `100 − 10 × (rank − 1)` for leaders and `100 × min(max((now − yesterday) / yesterday, 0), 1)` for growth, to be finalized after experiments. VYBE keeps both scores and the 0.6/0.4 breakout weights, with two changes.

- The linear leader formula reaches 0 at position 11. The log form uses the whole chart and follows the Zipf-like distribution of plays over chart positions.
- Percentage growth is undefined without play counts and saturates at a doubling. The growth score above measures the share of current activity gained since the baseline. It stays between 0 and 100 without an arbitrary cap and separates a climb from #90 to #10 (89) from a doubling (50).

Signals:

- `new_entry`: absent from the baseline chart.
- `rank_climb`: up at least 10 places, or a growth score of at least 50 from an observed earlier position.
- `view_surge`: YouTube views growing at least 25% since the baseline, scaled to a day for baselines older than a day, only when approved.
- `multi_source`: in the charts of at least two sources.
- `local_only`: in a country scope and absent from the worldwide chart and from every other market's charts.

An artist is a **niche emergent** alert when it is `local_only` and has `new_entry`, `rank_climb` or `view_surge`.

Artists are matched across sources by `artistKey`. Different artists with the same name merge, and differently spelled names of one artist stay apart.

### Genre categories

Apple Music song genres, Deezer album genres and the genres of the niche artist catalog (MusicBrainz and ListenBrainz tags and the Deezer genres of the artist's newest albums) are sorted into one VYBE taxonomy, `vybe-genres-1`, in `src/lib/music-charts/genres.js`. It has 23 categories: Children's music, Christian & gospel, Soundtrack, K-pop, J-pop & Asian pop, Indian, Latin, Brazilian, African, World & regional, Reggae & dancehall, Metal, Hip-hop & rap, Jazz, Blues, R&B & soul, Country, Folk & singer-songwriter, Alternative & indie, Rock, Electronic & dance, Pop, Classical, and Experimental & avant-garde. Change the version with any change to the categories or their keywords.

- A label is lowercased and stripped of accents and punctuation. The longest keyword phrase found in it picks the category, and phrases of equal length go to the category listed first. "Indie rock" is Alternative & indie, "pop rock" is Rock and "latin pop" is Latin.
- Occasions and formats such as Holiday, Christmas, Instrumental and Spoken Word have no category.
- A chart track takes the category of its first label that has one. Apple lists the song's primary genre first, and the adapter lists the album's primary Deezer genre first. A track without such a label takes its artist's most frequent category across the latest Apple Music and Deezer charts of all regions. Otherwise it stays uncategorized.
- Inside a chart, each track counts with its position score. A chart's share of a category is that category's weight divided by the categorized weight. A chart counts only when at least half of its weight is categorized. A scope's share is the mean over its counted charts, so the shares add up to 100%.
- Shares are computed per UTC day from each chart's last observation of the day. `shareChange` is the change in percentage points since the previous day with data. `coverage` gives the number of charts counted on the latest day and the categorized share of their weight.
- Ranking items list the categories of the artist's tracks, most frequent first, as IDs in `categories` and names in `genres`. Chart previews give each track's `category`, `categoryLabel` and `categoryBasis` (`label` or `artist`).
- YouTube videos have no genre. When YouTube data is approved for scores, its tracks take their artist's category.

On 2026-12-13, with 89 Deezer albums not yet looked up, the categorized share of the chart weight was 95.1% in `ro`, 79.4% in `global`, 73.0% in `us` and 75.1% in `de`.

### Trends per source

Trend Radar shows the overall trends of a scope, from every scored chart, or the trends of one scored source with `?source=apple` or `?source=deezer`. A per-source view computes the rankings and genre shares from that source's charts only. Artist categories still come from every scored chart, so an artist keeps the same category in every view. YouTube has no genres and feeds no scores unless the deployment is approved for derived metrics, so it has no per-source view.

### Market selection

Trend Radar, `/market`, `/rankings`, `/recommendations` and the artist profiles offer three choices: Global, Your region and a specific country. Your region is the primary market saved in the user's VYBE profile, used when VYBE collects charts for it. A page opened without `?scope=` switches to that region. Otherwise it shows `global`.

The chart market only chooses the charts an artist is compared with. The artists themselves always come from the label's own country: a VYBE user is a label, and a label signs artists from its own market. The browser keeps the country of the profile's primary market in the `vybe_label_country` cookie, and Discover, `/rankings`, the dashboard, the artist pickers of `/compare`, `/forecast` and `/recommendations`, Recruitment, AI Studio and the Label Simulator list only artists from that country. A primary market that names a region rather than a country limits nothing, and the pages ask for a country.

### VYBE score of underground artists

The dashboard, `/rankings`, `/discover/{id}` and `/recommendations` evaluate eligible underground catalog artists against the charts of one scope. Known, signed, established, deceased and disbanded artists are not evaluated; see [Underground eligibility](#underground-eligibility-and-local-niche).

- The VYBE score (`vybe-chart-fit-2`) is chart fit × local niche score / 100. Chart fit is the sum of the scope's latest category shares over the categories of the artist's catalog and streaming genres, from 0 to 100. An artist tagged "hip hop" and "dance-pop", in a scope where Hip-hop & rap holds 40% and Pop 35%, has a chart fit of 75. With a local niche score of 80, the VYBE score is 60.
- Results list both components: `chartFit` and `localNiche`. Version 1 (`vybe-chart-fit-1`) was chart fit alone and favored artists who were already known in their own country.
- The score measures how much of the current chart weight lies in the artist's genres. It is not a forecast and says nothing about the artist's own audience.
- The shares of all the artist's categories add up. An artist whose catalog genres span several categories can therefore outscore a single-genre artist. On 2026-12-13 the five best `ro` scores all belonged to artists with genres in three to five categories. Each result lists its matched categories.
- An artist without a score gets a reason: `not_evaluated` for an artist who is not eligible, with the exclusion reasons, `artist_genres_unavailable` when the catalog lists no genre, `artist_genres_uncategorized` when no genre has a category, `local_niche_unavailable` without a follower count, or the scope's reason when it has no categorized charts, such as `chart_genres_unavailable`. An artist whose categories hold no chart weight scores 0 with `no_matching_chart_categories`.
- Rankings order artists by score, then by name. Artists without a score come last.
- The artists, their genres and their local niche scores come from the Python service's `/real/niche/catalog-summary`, which returns eligible artists only. Its `genres` field lists every catalog genre of an artist and `streamingGenres` the genres of their newest streaming releases. The Discover genre filter offers the same categories and sends the catalog genres of the chosen category as repeated `genre` parameters.

### Underground eligibility and local niche

The Python service decides which catalog artists VYBE evaluates (`vybe-eligibility-1`) and how niche they are in their own country (`vybe-local-niche-1`). The code is in `app/data/niche_status.py` and `scripts/enrich_niche_status.py`.

1. Deceased and disbanded artists leave the served catalog. MusicBrainz records them with an ended life span. On 2026-12-13 this hid 138 artists, among them classical composers and folk singers who died decades ago.
2. Each remaining artist is looked up on the public Deezer API by name and up to two aliases. Only exact name matches count, ignoring case, accents and punctuation. Among homonyms, the most-followed one is taken, which errs towards treating an artist as known. The lookup stores followers, the release dates and genres of the newest albums and the labels of the newest three releases.
3. The country reference is the 25th percentile of the followers of the artists in that country's "Top <country>" playlist of the Deezer Charts account. It is refreshed at most every 30 days. Countries without such a playlist use the median of the country references. In Romania it was 18,441 followers on 2026-12-13.
4. An artist is excluded as `known_locally` at or above the reference, as `signed` when most of their newest three labelled releases carry a third-party label, and as `established` when their first release, or a group's formation, is at least 15 years old. A label that carries the artist's name, its first two words or its initials, a self-release marker or the name of a distribution service is not a signing.
5. Artists with no exact streaming match are `unverified`. Neither excluded nor unverified artists appear in Discover, the rankings or the Lab tools. Their profiles say why VYBE does not evaluate them.
6. The local niche score is 100 × (1 − ln(1 + followers) / ln(1 + reference)), from 100 without followers to 0 at the reference.

On 2026-12-13, 144 of the 1,195 served artists were eligible, 991 were excluded and 60 were unverified. The exclusion reasons were `signed` (855), `established` (638), `known_locally` (105) and `no_streaming_profile` (72); an artist can have several. Because a label signs only artists from its own country, the acquisition read further pages of the MusicBrainz artist search for Romania with the catalog's own admission rules (`seed` and `verify` in `scripts/build_niche_artist_catalog.py`), then reviewed and classified the new artists. Eligible Romanian artists went from 5 to 34. Genre statements that only Wikidata supplied were removed from the catalog. `data/niche/status-summary.json` holds the counts and references of the latest run.

```powershell
.venv\Scripts\python.exe -m scripts.enrich_niche_status --seconds 3600
.venv\Scripts\python.exe -m scripts.enrich_niche_status --stage classify
```

The first command refreshes the references and the artists not looked up in the last 30 days within an hour, then classifies the catalog. It made 4,910 Deezer requests in about 15 minutes for the full catalog. The second reclassifies without network access. Follower counts include listeners outside the artist's country, and labels are those printed on streaming releases, so both rules are heuristics. A missing follower count or label never makes an artist eligible.

Chart fit replaces the ListenBrainz community benchmark of `/real/market/*`. The Python service keeps those routes for existing API clients and marks them deprecated in OpenAPI.

## API

All routes need the VYBE session cookie or `Authorization: Bearer <CRON_SECRET>`. Responses are `private, no-store`.

| Route | Returns |
| --- | --- |
| `GET /api/v1/music/{source}/{region}?limit=1..100` | One chart fetched live through its adapter and cached for 10 minutes per server instance, with movement since the baseline. If the source fails, the stored snapshot with `status: "stale"` and the error. 404 lists the supported pairs. 502 when nothing is available, 503 when the YouTube key is missing. |
| `GET /api/intelligence/global-leaders?limit=1..40` | Leader ranking of the `global` scope |
| `GET /api/intelligence/romania-emerging?limit=1..40` | Emerging ranking of `ro` and its niche alerts in `niche` |
| `GET /api/intelligence/chart-trends?scope=global\|ro\|us\|gb\|de\|fr&source=apple\|deezer` | The full scope summary: leaders, emerging, breakout, niche, genre categories, chart previews, source status, coverage and methodology. With `source`, the rankings and genre categories of that scored source only. |
| `GET /api/cron/collect-charts` | Runs a collection and returns the run report. Bearer token only. 200 when at least one chart was collected or kept, 502 otherwise. |

Supported chart pairs are `apple/{ro,us,gb,de,fr}`, `deezer/{global,ro,us,gb,de,fr}` and `youtube/{ro,us,gb,de,fr}`.

A ranking item has `rank`, `artistId`, `artistName`, `categories`, `genres`, `leaderScore`, `growthScore`, `emergingScore`, `breakoutScore`, `chartCount`, `sources`, `signals`, `nicheEmergent`, `metrics` and `charts`. Each entry of `charts` gives the artist's best position, previous position, change, growth basis and top track in one chart. Ranking responses also carry `status`, `reason`, `asOf`, `coverage` and the status of each source.

The `genres` block of the scope summary has `taxonomyVersion`, `latestDate`, `baselineDate`, `coverage` and one item per category with `id`, `name`, `share`, `shareChange`, `artistCount`, a daily `history` and `topArtists`. In live chart responses, Apple Music and Deezer entries carry `category` and `categoryLabel`.

## Fallback behavior

| Situation | Behavior |
| --- | --- |
| A source fails or returns too few entries | The previous snapshot stays in use and is marked stale. The other sources are unaffected. |
| A source failed and has no snapshot | The chart is reported as failed and left out of the rankings. |
| The live chart route cannot reach the source | It returns the stored snapshot with `status: "stale"`, or 502 without one. |
| No YouTube key | YouTube charts are "not configured". Apple Music and Deezer continue. |
| YouTube data older than 30 days | It is ignored and deleted at the next run. |
| No baseline yet | Leaders are ranked, emerging and breakout are empty with `growth_needs_baseline`. |
| The store cannot be read | Pages and routes return `status: "unavailable"` and no data. |

## Free and limited services

| Service | Cost | Limit relevant to VYBE | Requests per run |
| --- | --- | --- | --- |
| Apple Marketing Tools RSS | Free, no key | No published rate limit | 5 |
| Deezer API | Free, no key | Quota errors (code 4) when exceeded; terms behind a developer login | 6 charts, plus up to 200 album lookups for albums not yet stored |
| YouTube Data API v3 | Free within quota, API key | 10,000 units a day by default, 1 unit per call; storage and derived-metrics policies | 5 |
| Vercel Cron | Included | Hobby: each job at most once a day | 2 jobs |
| Firebase Realtime Database | Plan-dependent | Storage and download volume | About 25 MB of transfer with full histories |

## Tests

- `npm test` runs `test/music-charts.test.js` with mocked HTTP. It covers the three adapters, retries and timeouts, normalization, history and baselines, the scores and signals, the genre categories and genre shares, Deezer album lookups and their stored results, chart fit, the file, memory and Firebase stores, migrations, full collection runs with failing sources, the YouTube retention and display-only rules, and the absence of the API key from stored data.
- `test/music-charts-live.test.js` calls the real APIs and writes to an in-memory store. Its collection run looks up 40 Deezer albums and checks the Romanian genre shares. It is skipped unless `VYBE_LIVE_CHART_TESTS=1`, and it tests YouTube only with `YOUTUBE_API_KEY`.

  ```powershell
  $env:VYBE_LIVE_CHART_TESTS = "1"; node --test test/music-charts-live.test.js
  ```

- `npm run charts:collect` runs a real collection into the configured store.

### Verification status (2026-12-13)

| Part | Checked |
| --- | --- |
| Apple Music and Deezer adapters, collection, storage and scoring | Mocked tests, live tests and four live collection runs into the file store: 11 charts collected each time |
| Genre categories, Deezer album genres and chart fit | Mocked tests, the live test and a live collection run on 2026-12-13: 199 albums looked up, 1 failed and 89 left for the next run. The taxonomy was checked against the Apple labels in the stored charts and the niche catalog: 465 of the 474 catalog artists with genres get a category. |
| API routes and the cron route | Called on a local `next dev` server with a test `CRON_SECRET`: authentication, validation, live charts, rankings and a full collection. The genre categories of `/api/intelligence/chart-trends` and `/api/v1/music/{apple,deezer}/ro` were checked on a local `next start` server. |
| YouTube adapter | Mocked tests only. No API key was available. |
| Firebase store | Mocked OAuth and REST tests only. Not yet run against a real database or the deployed rules. |
| Vercel Cron | Configuration only. Not yet deployed. |
| Pages | Production build only. The pages require a VYBE sign-in and were not opened. Without a session they redirect to sign-in with no server errors. Chart fit was computed outside the pages, from the live `/real/niche/catalog-summary` response and the stored charts. |
| Eligibility and local niche | Python unit and API tests with fictional artists, and a full catalog run on 2026-12-13: 4,910 Deezer requests, 43 country references, 101 eligible artists. The Romanian results were reviewed by hand. |
| Trends per source, market selection and the VYBE score | Mocked tests of the score and the production build. The pages were not opened with a sign-in. |

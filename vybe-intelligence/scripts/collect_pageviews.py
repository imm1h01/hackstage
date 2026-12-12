"""Collect completed days of Wikimedia pageviews for the real-artist roster. Resumable."""

import argparse
import json
import os
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import httpx
import polars as pl

from app.data.pageviews import (
    ACCESS,
    AGENT,
    DEFAULT_DIR,
    ENDPOINT,
    LICENSE,
    METRIC,
    PROJECT,
    SCHEMA,
    SCHEMA_VERSION,
    write_snapshot,
)
from app.intelligence.real import ROSTER

ROOT = Path(__file__).resolve().parents[1]
INTERVAL = 0.25  # seconds between requests, one request at a time
ATTEMPTS = 3


class Client:
    def __init__(self, user_agent: str) -> None:
        self.http = httpx.Client(timeout=15, headers={"User-Agent": user_agent})
        self.last = 0.0
        self.requests = 0

    def get(self, url: str, params: dict | None = None) -> httpx.Response:
        """Bounded retries that honour Retry-After on throttling and server errors."""
        for attempt in range(1, ATTEMPTS + 1):
            time.sleep(max(0.0, self.last + INTERVAL - time.monotonic()))
            self.last = time.monotonic()
            self.requests += 1
            try:
                response = self.http.get(url, params=params)
            except httpx.TransportError:
                if attempt == ATTEMPTS:
                    raise
                time.sleep(2**attempt)
                continue
            if response.status_code != 429 and response.status_code < 500:
                return response
            if attempt < ATTEMPTS:
                wait = response.headers.get("retry-after", "")
                time.sleep(min(int(wait), 60) if wait.isdigit() else 2**attempt)
        return response


def sitelinks(client: Client, qids: list[str]) -> dict[str, str]:
    """Current English Wikipedia titles of the verified Wikidata items."""
    titles = {}
    for index in range(0, len(qids), 50):
        response = client.get(
            "https://www.wikidata.org/w/api.php",
            {
                "action": "wbgetentities",
                "ids": "|".join(qids[index : index + 50]),
                "props": "sitelinks",
                "sitefilter": "enwiki",
                "format": "json",
                "maxlag": 5,
            },
        )
        response.raise_for_status()
        for qid, entity in response.json()["entities"].items():
            if title := entity.get("sitelinks", {}).get("enwiki", {}).get("title"):
                titles[qid] = title
    return titles


def parse_items(payload: dict, start: date, end: date) -> dict[date, int]:
    result = {}
    for item in payload["items"]:
        day = datetime.strptime(item["timestamp"][:8], "%Y%m%d").date()
        views = item["views"]
        if start <= day <= end and type(views) is int and views >= 0:
            result[day] = views
    return result


def fetch_article(
    client: Client, title: str, start: date, end: date, cache: Path
) -> tuple[str, dict[date, int]]:
    """Return a status and the observed days. Successful responses are cached for resuming."""
    if cache.is_file():
        return "observed", parse_items(json.loads(cache.read_bytes()), start, end)
    url = ENDPOINT.format(
        project=PROJECT,
        access=ACCESS,
        agent=AGENT,
        title=quote(title.replace(" ", "_"), safe=""),
        start=f"{start:%Y%m%d}00",
        end=f"{end:%Y%m%d}00",
    )
    try:
        response = client.get(url)
        if response.status_code == 404:
            return "no_pageview_data", {}
        response.raise_for_status()
        days = parse_items(response.json(), start, end)
    except (httpx.HTTPError, ValueError, KeyError):
        return "request_failed", {}
    if not days:
        return "no_pageview_data", {}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(response.content)
    return "observed", days


def collect(
    client: Client, artists: list[dict], start: date, end: date, cache: Path
) -> tuple[pl.DataFrame, list[dict]]:
    titles = sitelinks(client, [row["provider_identifiers"]["wikidata"] for row in artists])
    records, rows = [], []
    for artist in artists:
        qid = artist["provider_identifiers"]["wikidata"]
        title = titles.get(qid)
        status, days = "no_english_sitelink", {}
        if title:
            key = cache / f"{qid}_{start:%Y%m%d}_{end:%Y%m%d}.json"
            status, days = fetch_article(client, title, start, end, key)
        records.append(
            {
                "artist_id": artist["artist_id"],
                "name": artist["artist_name"],
                "cohort": artist["cohort"],
                "wikidata": qid,
                "title": title,
                "status": status,
                "observed_days": len(days),
            }
        )
        rows.extend((artist["artist_id"], day, views) for day, views in days.items())
        print(f"{artist['cohort']:10} {artist['artist_name'][:40]:40} {status} {len(days)}")
    return pl.DataFrame(rows, schema=SCHEMA, orient="row"), records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--end", type=date.fromisoformat, help="default: yesterday (UTC)")
    parser.add_argument("--per-cohort", type=int, default=50)
    parser.add_argument("--output", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--cache", type=Path, default=ROOT / "private/pageview_cache")
    args = parser.parse_args()
    end = args.end or datetime.now(UTC).date() - timedelta(days=1)
    if not 28 <= args.days <= 730 or end >= datetime.now(UTC).date():
        parser.error("use 28 to 730 days ending before today (UTC)")
    start = end - timedelta(days=args.days - 1)
    roster = json.loads(ROSTER.read_bytes())["artists"]
    selected = [
        row
        for cohort in ("mainstream", "niche")
        for row in [item for item in roster if item["cohort"] == cohort][: args.per_cohort]
    ]
    agent = "VYBE-Intelligence/0.1 (HACKSTAGE 2026 academic project)"
    if contact := os.environ.get("WIKIMEDIA_CONTACT"):
        agent = f"{agent[:-1]}; {contact})"
    client = Client(agent)
    views, records = collect(client, selected, start, end, args.cache)
    write_snapshot(
        args.output,
        views,
        {
            "schema_version": SCHEMA_VERSION,
            "metric": METRIC,
            "unit": "daily human pageviews of the English Wikipedia article",
            "source": "Wikimedia Analytics API",
            "endpoint": ENDPOINT,
            "license": LICENSE,
            "project": PROJECT,
            "access": ACCESS,
            "agent": AGENT,
            "collected_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "period": {"start": start.isoformat(), "end": end.isoformat()},
            "artists": records,
        },
    )
    observed = sum(row["status"] == "observed" for row in records)
    print(f"{observed}/{len(records)} artists, {views.height} artist-days, {client.requests} calls")


if __name__ == "__main__":
    main()

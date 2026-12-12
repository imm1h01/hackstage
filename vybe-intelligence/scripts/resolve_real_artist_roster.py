"""Reproduce the two provisional visibility cohorts using Wikidata metadata."""

import argparse
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.data.wikidata import QID, wikidata_artist_id

ROOT = Path(__file__).resolve().parents[1]


def fetch(client: httpx.Client, host: str, params: dict) -> dict:
    time.sleep(1)
    response = client.get(host + "/w/api.php", params={"format": "json", "maxlag": 5, **params})
    response.raise_for_status()
    payload = response.json()
    if "error" in payload:
        raise RuntimeError(f"Wikimedia API error: {payload['error'].get('code', 'unknown')}")
    return payload


def resolve(client: httpx.Client, titles: list[str]) -> list[tuple[int, str, str]]:
    identities = {}
    for i in range(0, len(titles), 40):
        pages = fetch(
            client,
            "https://en.wikipedia.org",
            {
                "action": "query",
                "titles": "|".join(titles[i : i + 40]),
                "redirects": 1,
                "prop": "pageprops",
                "ppprop": "wikibase_item|disambiguation",
                "formatversion": 2,
            },
        )["query"]["pages"]
        for page in pages:
            properties = page.get("pageprops", {})
            if "wikibase_item" in properties and "disambiguation" not in properties:
                identities[properties["wikibase_item"]] = page["title"]

    entities = []
    ids = sorted(identities)
    for i in range(0, len(ids), 35):
        batch = fetch(
            client,
            "https://www.wikidata.org",
            {
                "action": "wbgetentities",
                "ids": "|".join(ids[i : i + 35]),
                "props": "sitelinks",
            },
        )["entities"]
        for qid, row in batch.items():
            if "missing" in row or not QID.fullmatch(qid):
                continue
            links = row.get("sitelinks", {})
            if links.get("enwiki", {}).get("title") != identities[qid]:
                continue
            count = sum(
                site.endswith("wiki") and site not in {"commonswiki", "specieswiki", "wikidatawiki"}
                for site in links
            )
            entities.append((count, qid, identities[qid]))
    return sorted(entities, key=lambda row: (-row[0], int(row[1][1:])))


def roster(entities: list[tuple[int, str, str]], pool_size: int) -> dict:
    if len(entities) < 100:
        raise ValueError("fewer than 100 verified candidates")
    now = datetime.now(UTC)
    rows = []
    for cohort, selected in (("mainstream", entities[:50]), ("niche", entities[-50:])):
        for count, qid, title in selected:
            # Use the verified page title, removing an editorial disambiguation suffix.
            name = re.sub(r" \([^()]+\)$", "", title)
            rows.append(
                {
                    "artist_id": wikidata_artist_id(qid),
                    "artist_name": name,
                    "cohort": cohort,
                    "provider_identifiers": {"wikidata": qid},
                    "english_wikipedia_title": title,
                    "popularity_measurement": count,
                    "popularity_measurement_date": now.date().isoformat(),
                    "classification_evidence": (
                        "Top 50 in candidate pool by Wikipedia language sitelinks"
                        if cohort == "mainstream"
                        else "Bottom 50 in candidate pool by Wikipedia language sitelinks"
                    ),
                    "identity_resolution_status": "verified_wikidata_sitelink",
                    "historical_acquisition_status": "authorized_history_not_supplied",
                    "available_metrics": [],
                    "observed_history_days": 0,
                    "forecasting_eligible": False,
                    "failure_reason": "no_authorized_historical_export",
                }
            )
    return {
        "source": "wikidata_cc0",
        "retrieved_at": now.isoformat(),
        "metric": "wikidata_wikipedia_sitelink_count_visibility_proxy",
        "method": "Provisional cohorts from a curated candidate pool. "
        "Descending Wikipedia-language "
        "sitelink counts, ascending numeric QID ties, top 50 and bottom 50. "
        "Measures coverage, not audience popularity or historical metric access.",
        "candidate_titles": pool_size,
        "verified_candidate_pool": len(entities),
        "artists": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, default=ROOT / "benchmarks/candidate_titles.txt")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--user-agent", default="VYBE-Intelligence/0.1 (HACKSTAGE 2026 metadata)")
    args = parser.parse_args()
    titles = args.candidates.read_text(encoding="utf-8").splitlines()
    if not 100 <= len(titles) <= 250:
        parser.error("provide a curated pool of 100 to 250 English Wikipedia artist titles")
    with httpx.Client(timeout=20, headers={"User-Agent": args.user_agent}) as client:
        entities = resolve(client, titles)
    result = roster(entities, len(titles))
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(entities)} verified candidates; wrote two cohorts of 50")


if __name__ == "__main__":
    main()

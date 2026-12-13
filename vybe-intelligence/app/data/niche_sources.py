"""Verify regional MusicBrainz artists against linked releases and community measurements."""

import re
from datetime import UTC, date, datetime
from time import monotonic, sleep
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.data.listenbrainz import count
from app.data.musicbrainz import MusicBrainz, mbid, wikipedia_title
from app.data.niche_catalog import CORE_PLATFORMS, fold
from app.data.wikidata import QID
from app.schemas.niche import CommunityVisibility, NicheArtist, PlatformLink, VerifiedRelease

LB_ROOT = "https://api.listenbrainz.org/1"
REGIONS = {
    "Europe": (
        "RO PL PT SE UA FI CZ GR RS NL NO DE GB FR ES IT BE AT CH DK IE HU "
        "BG HR SK SI LT LV EE IS RU BY MD"
    ),
    "North America": "CA US",
    "South America": "BR AR CL CO PE UY VE EC BO PY",
    "Asia": "JP KR ID IN PH TH TW MY VN TR GE KZ CN HK SG LK PK BD NP IL LB IR AM AZ MN",
    "Africa": "ZA NG KE GH SN MA EG TN ET TZ UG ZW CM CI DZ",
    "Oceania": "NZ AU FJ",
    "Central America and Caribbean": "MX CR PR CU JM DO GT PA TT",
}
COUNTRY_REGION = {country: region for region, codes in REGIONS.items() for country in codes.split()}
WEIGHTS = dict(zip(REGIONS, (250, 180, 150, 200, 120, 50, 50), strict=True))
ARTIST_TYPES = {"Group", "Person", "Orchestra", "Choir"}
NON_MUSIC_TYPES = {"audiobook", "spokenword", "interview", "audio drama"}


# MusicBrainz area names for the countries above. City-level areas stay unmapped.
COUNTRY_NAMES = dict(
    pair.split(":")
    for pair in (
        "Romania:RO|Poland:PL|Portugal:PT|Sweden:SE|Ukraine:UA|Finland:FI|Czechia:CZ|Greece:GR|"
        "Serbia:RS|Netherlands:NL|Norway:NO|Germany:DE|United Kingdom:GB|England:GB|Scotland:GB|"
        "Wales:GB|Northern Ireland:GB|France:FR|Spain:ES|Italy:IT|Belgium:BE|Austria:AT|"
        "Switzerland:CH|Denmark:DK|Ireland:IE|Hungary:HU|Bulgaria:BG|Croatia:HR|Slovakia:SK|"
        "Slovenia:SI|Lithuania:LT|Latvia:LV|Estonia:EE|Iceland:IS|Russia:RU|Belarus:BY|Moldova:MD|"
        "Canada:CA|United States:US|Brazil:BR|Argentina:AR|Chile:CL|Colombia:CO|Peru:PE|Uruguay:UY|"
        "Venezuela:VE|Ecuador:EC|Bolivia:BO|Paraguay:PY|Japan:JP|South Korea:KR|Indonesia:ID|"
        "India:IN|Philippines:PH|Thailand:TH|Taiwan:TW|Malaysia:MY|Vietnam:VN|Turkey:TR|Türkiye:TR|"
        "Georgia:GE|Kazakhstan:KZ|China:CN|Hong Kong:HK|Singapore:SG|Sri Lanka:LK|Pakistan:PK|"
        "Bangladesh:BD|Nepal:NP|Israel:IL|Lebanon:LB|Iran:IR|Armenia:AM|Azerbaijan:AZ|Mongolia:MN|"
        "South Africa:ZA|Nigeria:NG|Kenya:KE|Ghana:GH|Senegal:SN|Morocco:MA|Egypt:EG|Tunisia:TN|"
        "Ethiopia:ET|Tanzania:TZ|Uganda:UG|Zimbabwe:ZW|Cameroon:CM|Côte d'Ivoire:CI|Algeria:DZ|"
        "New Zealand:NZ|Australia:AU|Fiji:FJ|Mexico:MX|Costa Rica:CR|Puerto Rico:PR|Cuba:CU|"
        "Jamaica:JM|Dominican Republic:DO|Guatemala:GT|Panama:PA|Trinidad and Tobago:TT"
    ).split("|")
)


class ProviderFailure(Exception):
    pass


BOT_CHECK = "listenbrainz_bot_check"


def reject_challenge(response: httpx.Response) -> None:
    """An HTML page means the provider wants a browser. Stop; do not work around it."""
    if "text/html" in response.headers.get("content-type", ""):
        raise ProviderFailure(BOT_CHECK)


class ListenBrainzBatch:
    def __init__(self, client: httpx.Client, interval: float = 1.05) -> None:
        self.client = client
        self.interval = interval
        self.next_request = 0.0

    def _list(self, path: str, *, params: dict | None = None, body: dict | None = None) -> list:
        delay = self.next_request - monotonic()
        if delay > 1.1:
            raise ProviderFailure("listenbrainz_retry_after")
        sleep(max(0, delay))
        self.next_request = monotonic() + self.interval
        try:
            response = self.client.request(
                "POST" if body else "GET",
                LB_ROOT + path,
                params=params,
                json=body,
            )
            if response.status_code in {429, 503}:
                delay = response.headers.get("Retry-After", "5")
                self.next_request = max(
                    self.next_request,
                    monotonic()
                    + (
                        int(delay) if delay.isascii() and delay.isdigit() and len(delay) < 8 else 60
                    ),
                )
            reject_challenge(response)
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as error:
            raise ProviderFailure(f"listenbrainz_http_{error.response.status_code}") from error
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderFailure(f"listenbrainz_{type(error).__name__}") from error
        if not isinstance(payload, list):
            raise ProviderFailure("listenbrainz_unexpected_payload")
        return payload

    def fresh_releases(self, until: date, days: int = 90) -> list[dict]:
        sleep(max(0, self.next_request - monotonic()))
        self.next_request = monotonic() + 1.05
        try:
            response = self.client.get(
                LB_ROOT + "/explore/fresh-releases/",
                params={
                    "release_date": until.isoformat(),
                    "days": days,
                    "past": "true",
                    "future": "false",
                },
                timeout=120,
            )
            reject_challenge(response)
            response.raise_for_status()
            return response.json()["payload"]["releases"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise ProviderFailure(f"listenbrainz_fresh_{type(error).__name__}") from error

    def popularity(self, identifiers: list[str]) -> dict[str, dict]:
        return {
            row["artist_mbid"]: row
            for row in self._list("/popularity/artist", body={"artist_mbids": identifiers})
            if isinstance(row, dict) and row.get("artist_mbid") in identifiers
        }

    def metadata(
        self, identifiers: list[str], fields: str = "artist release_group tag"
    ) -> dict[str, dict]:
        return {
            row["artist_mbid"]: row
            for row in self._list(
                "/metadata/artist/",
                params={
                    "artist_mbids": ",".join(identifiers),
                    "inc": fields,
                },
            )
            if isinstance(row, dict) and row.get("artist_mbid") in identifiers
        }


def listenbrainz_genres(payload: dict, identifier: str) -> list[str]:
    """Keep only tags mapped to MusicBrainz's genre vocabulary for the exact artist."""
    tagged = payload.get("tag")
    tags = tagged.get("artist") if isinstance(tagged, dict) else None
    if not isinstance(tags, list):
        return []
    ordered = []
    for tag in tags:
        if not isinstance(tag, dict):
            continue
        name, votes = tag.get("tag"), count(tag.get("count"))
        if (
            tag.get("artist_mbid", identifier) == identifier
            and mbid(tag.get("genre_mbid"))
            and isinstance(name, str)
            and name.strip()
            and votes
        ):
            ordered.append((votes, name.strip()))
    ordered.sort(key=lambda vote: (-vote[0], fold(vote[1])))
    return [name for _, name in ordered[:12]]


def claim_values(entity: dict, property_id: str) -> list:
    rows = (entity.get("claims") or {}).get(property_id) or []
    ranked = [row for row in rows if isinstance(row, dict) and row.get("rank") != "deprecated"]
    preferred = [row for row in ranked if row.get("rank") == "preferred"]
    return [
        (row.get("mainsnak", {}).get("datavalue") or {}).get("value") for row in preferred or ranked
    ]


def wikidata_genre_ids(entity: dict, identifier: str) -> list[str]:
    """Use genre statements from the item linked to the artist by MusicBrainz."""
    musicbrainz_ids = {
        matched for value in claim_values(entity, "P434") if (matched := mbid(value))
    }
    if musicbrainz_ids and musicbrainz_ids != {identifier}:
        return []
    return list(
        dict.fromkeys(
            qid
            for value in claim_values(entity, "P136")
            if isinstance(value, dict)
            and isinstance(qid := value.get("id"), str)
            and QID.fullmatch(qid)
        )
    )[:12]


def merge_genres(row: NicheArtist, names: list[str], source: str) -> bool:
    if not names:
        return False
    previous = row.genres.copy(), {key: value.copy() for key, value in row.genre_sources.items()}
    if not row.genres and row.artist.genre:
        row.genres.append(row.artist.genre)
    known = {fold(name): name for name in row.genres}
    for raw in names:
        name = " ".join(raw.split())
        if not name or len(name) > 100:
            continue
        key = fold(name)
        if key not in known:
            known[key] = name
            row.genres.append(name)
        sources = row.genre_sources.setdefault(known[key], [])
        if source not in sources:
            sources.append(source)
    row.artist.genre = row.genres[0] if row.genres else None
    return previous != (row.genres, row.genre_sources)


def visibility(payload: dict | None, now: datetime) -> CommunityVisibility | None:
    listeners = count((payload or {}).get("total_user_count"))
    listens = count((payload or {}).get("total_listen_count"))
    if listeners is not None and listeners > 1000:
        return None
    tier = "visibility_unverified"
    if listeners:
        tier = (
            "ultra_niche" if listeners <= 50 else "micro_niche" if listeners <= 250 else "emerging"
        )
    return CommunityVisibility(
        tier=tier,
        total_listens=listens,
        unique_listeners=listeners,
        measured_at=now if payload is not None else None,
    )


def platform_link(
    url: str, relation: str, source: str, now: datetime
) -> tuple[str, PlatformLink] | None:
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme not in {"https", "http"}
            or parsed.username
            or parsed.password
            or parsed.port
        ):
            return None
    except ValueError:
        return None
    host = parsed.hostname or ""
    host = host.removeprefix("www.")
    path = parsed.path.rstrip("/")
    platform = identifier = None
    if host == "open.spotify.com" and (match := re.fullmatch(r"/artist/([A-Za-z0-9]{22})", path)):
        platform, identifier = "spotify", match[1]
    elif host == "instagram.com" and (match := re.fullmatch(r"/([\w.]{1,30})", path, re.ASCII)):
        if match[1].casefold() not in {
            "p",
            "reel",
            "reels",
            "explore",
            "accounts",
            "stories",
            "direct",
        }:
            platform, identifier = "instagram", match[1].lower()
    elif host in {"youtube.com", "music.youtube.com"}:
        if re.fullmatch(r"/(?:channel/UC[A-Za-z0-9_-]{22}|user/[\w.-]+|c/[\w.-]+|@[\w.-]+)", path):
            platform, identifier = "youtube", path.rsplit("/", 1)[-1]
    elif host == "soundcloud.com" and re.fullmatch(r"/[\w-]+", path):
        if path not in {"/discover", "/stream", "/charts", "/search", "/you", "/terms", "/pages"}:
            platform, identifier = "soundcloud", path[1:]
    elif (
        re.fullmatch(r"[a-z0-9-]+\.bandcamp\.com", host)
        and not path
        and host != "daily.bandcamp.com"
    ):
        platform, identifier = "bandcamp", host.split(".")[0]
    elif relation == "official homepage" and "." in host and parsed.scheme == "https":
        platform = "website"
    if platform:
        return platform, PlatformLink(
            url=urlunsplit(("https", parsed.netloc, path or "/", "", "")),
            provider_id=identifier,
            source=source,
            verified_at=now,
        )
    return None


def links(
    relations: list[tuple[str, str]], source: str, now: datetime
) -> tuple[dict, str | None, str | None]:
    result = dict.fromkeys(CORE_PLATFORMS)
    qids, titles = set(), set()
    for relation, url in relations:
        if link := platform_link(url, relation, source, now):
            platform, item = link
            if not result.get(platform):
                result[platform] = item
        if relation == "wikidata" and (
            qid := re.fullmatch(
                r"https?://(?:www\.)?wikidata\.org/(?:wiki|entity)/(Q[1-9]\d{0,15})/?",
                url,
            )
        ):
            qids.add(qid[1])
        if relation == "wikipedia" and (title := wikipedia_title(url)):
            titles.add(title)
    return (
        result,
        qids.pop() if len(qids) == 1 else None,
        titles.pop() if len(titles) == 1 else None,
    )


def release_groups(payload: dict, identifier: str, today: date) -> list[VerifiedRelease]:
    result = []
    for row in payload.get("release_group") or []:
        group, title, first = mbid(row.get("mbid")), row.get("name"), row.get("date")
        if (
            not group
            or not title
            or row.get("type") not in {"Album", "Single", "EP", "Broadcast", "Other"}
        ):
            continue
        if not isinstance(first, str) or not re.fullmatch(r"\d{4}(?:-\d\d(?:-\d\d)?)?", first):
            continue
        try:
            released = date.fromisoformat(first + ("-01" * (2 - first.count("-"))))
        except ValueError:
            continue
        if released > today or not any(
            a.get("artist_mbid") == identifier for a in row.get("artists", [])
        ):
            continue
        result.append(
            VerifiedRelease(
                mbid=group,
                title=title,
                date=first,
                source="MusicBrainz release group via ListenBrainz",
            )
        )
    return sorted(result, key=lambda row: (row.date, row.mbid), reverse=True)[:5]


def verify_music(source: MusicBrainz, rows: list[NicheArtist]) -> list[NicheArtist]:
    identifiers = list(dict.fromkeys(release.mbid for row in rows for release in row.releases[:2]))
    if not identifiers:
        return []
    status, payload = source.musical_release_groups(identifiers)
    if status != "available" or not payload:
        raise ProviderFailure(f"musicbrainz_release_review_{status}")
    releases = {item["id"]: item for item in payload.get("release-groups", [])}
    confirmed = []
    for row in rows:
        musical = []
        for release in row.releases:
            evidence = releases.get(release.mbid)
            if not evidence or evidence.get("primary-type") not in {"Album", "Single", "EP"}:
                continue
            secondary_types = {item.casefold() for item in evidence.get("secondary-types") or []}
            identifiers = {
                credit.get("artist", {}).get("id") for credit in evidence.get("artist-credit", [])
            }
            official = next(
                (
                    item["id"]
                    for item in evidence.get("releases", [])
                    if item.get("status", "").casefold() == "official" and mbid(item.get("id"))
                ),
                None,
            )
            if (
                not official
                or secondary_types & NON_MUSIC_TYPES
                or row.artist.provider_ids["musicbrainz"] not in identifiers
            ):
                continue
            musical.append(
                release.model_copy(
                    update={
                        "music_verified": True,
                        "release_mbid": official,
                        "source": "MusicBrainz official release with verified artist credit",
                    }
                )
            )
        if musical:
            confirmed.append(row.model_copy(update={"releases": musical}))
    return confirmed


def utc_now() -> datetime:
    return datetime.now(UTC)

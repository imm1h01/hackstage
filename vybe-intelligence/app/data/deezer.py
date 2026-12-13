"""Rate-bounded client for the public Deezer API, which needs no key.

The catalog status script uses it for artist follower counts, release dates, labels and genres, and
for the "Top <country>" playlists that the official Deezer Charts account publishes.
"""

import unicodedata
from threading import Lock
from time import monotonic, sleep

import httpx

from app.data.niche_sources import ProviderFailure

API = "https://api.deezer.com"
USER_AGENT = "VYBE-Intelligence/0.1 (https://github.com/imm1h01/hackstage)"
# Deezer allows 50 requests per 5 seconds for each client address.
INTERVAL_SECONDS = 0.14
# The official "Deezer Charts" account. Its "Top <country>" playlists are the country charts.
CHART_ACCOUNT = 637006841
WORLDWIDE = "Top Worldwide"
# English titles of the Deezer Charts country playlists and their ISO 3166-1 alpha-2 codes, as
# listed by GET /user/637006841/playlists. Yearly and editorial variants such as
# "Top France 2025" are not country charts.
CHART_COUNTRIES = {
    "Top Algeria": "DZ",
    "Top Argentina": "AR",
    "Top Australia": "AU",
    "Top Austria": "AT",
    "Top Belgium": "BE",
    "Top Bolivia": "BO",
    "Top Brazil": "BR",
    "Top Bulgaria": "BG",
    "Top Canada": "CA",
    "Top Chile": "CL",
    "Top Colombia": "CO",
    "Top Costa Rica": "CR",
    "Top Croatia": "HR",
    "Top Czech Republic": "CZ",
    "Top Denmark": "DK",
    "Top Ecuador": "EC",
    "Top Egypt": "EG",
    "Top El Salvador": "SV",
    "Top Estonia": "EE",
    "Top Finland": "FI",
    "Top France": "FR",
    "Top Germany": "DE",
    "Top Guatemala": "GT",
    "Top Honduras": "HN",
    "Top Hungary": "HU",
    "Top Indonesia": "ID",
    "Top Ireland": "IE",
    "Top Israel": "IL",
    "Top Italy": "IT",
    "Top Ivory Coast": "CI",
    "Top Jamaica": "JM",
    "Top Japan": "JP",
    "Top Jordan": "JO",
    "Top Kenya": "KE",
    "Top Latvia": "LV",
    "Top Lebanon": "LB",
    "Top Lithuania": "LT",
    "Top Malaysia": "MY",
    "Top Mexico": "MX",
    "Top Morocco": "MA",
    "Top Netherlands": "NL",
    "Top Nigeria": "NG",
    "Top Norway": "NO",
    "Top Paraguay": "PY",
    "Top Peru": "PE",
    "Top Philippines": "PH",
    "Top Poland": "PL",
    "Top Portugal": "PT",
    "Top Romania": "RO",
    "Top Saudi Arabia": "SA",
    "Top Senegal": "SN",
    "Top Serbia": "RS",
    "Top Singapore": "SG",
    "Top Slovakia": "SK",
    "Top Slovenia": "SI",
    "Top South Africa": "ZA",
    "Top South Korea": "KR",
    "Top Spain": "ES",
    "Top Sweden": "SE",
    "Top Switzerland": "CH",
    "Top Thailand": "TH",
    "Top Tunisia": "TN",
    "Top Turkey": "TR",
    "Top UK": "GB",
    "Top USA": "US",
    "Top Ukraine": "UA",
    "Top United Arab Emirates": "AE",
    "Top Venezuela": "VE",
}
# Deezer genre IDs from GET /genre with their English names. The API localizes names by the caller's
# country, so names are taken from this table. The Next.js chart adapter uses the same table.
GENRES = {
    132: "Pop",
    116: "Rap/Hip Hop",
    152: "Rock",
    113: "Dance",
    165: "R&B",
    85: "Alternative",
    106: "Electro",
    466: "Folk",
    144: "Reggae",
    129: "Jazz",
    98: "Classical",
    173: "Films/Games",
    464: "Metal",
    169: "Soul & Funk",
    153: "Blues",
    95: "Kids",
    197: "Latin Music",
    2: "African Music",
    16: "Asian Music",
    75: "Brazilian Music",
    81: "Indian Music",
}
QUOTA = 4
BUSY = 700
NO_DATA = 800


def name_key(value: str) -> str:
    """Case, accent and punctuation-insensitive name: "Ștefan Bănică, Jr." -> "stefanbanicajr"."""
    folded = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in folded if char.isalnum() and not unicodedata.combining(char))


class Deezer:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        interval: float = INTERVAL_SECONDS,
        attempts: int = 4,
    ) -> None:
        self.client = client or httpx.Client(
            timeout=15, headers={"User-Agent": USER_AGENT}, follow_redirects=False
        )
        self.interval = interval
        self.attempts = attempts
        self.requests = 0
        self._lock = Lock()
        self._last = 0.0

    def _pace(self) -> None:
        with self._lock:
            wait = self._last + self.interval - monotonic()
            if wait > 0:
                sleep(wait)
            self._last = monotonic()

    def get(self, path: str, params: dict | None = None) -> dict:
        for attempt in range(self.attempts):
            self._pace()
            self.requests += 1
            try:
                response = self.client.get(API + path, params=params)
                response.raise_for_status()
                body = response.json()
            except (httpx.HTTPError, ValueError) as error:
                if attempt + 1 == self.attempts:
                    raise ProviderFailure(f"deezer_{type(error).__name__}") from error
                sleep(1 + attempt)
                continue
            if not isinstance(body, dict):
                raise ProviderFailure("deezer_unexpected_payload")
            error = body.get("error")
            if not error:
                return body
            code = error.get("code") if isinstance(error, dict) else None
            if code == NO_DATA:
                return {}
            if code in {QUOTA, BUSY} and attempt + 1 < self.attempts:
                sleep(5)
                continue
            raise ProviderFailure(f"deezer_error_{code}")
        raise ProviderFailure("deezer_retries_exhausted")

    def chart_playlists(self) -> dict[str, tuple[int, str]]:
        """Country code (or WORLDWIDE) -> (playlist ID, title) of the Deezer Charts playlists."""
        body = self.get(f"/user/{CHART_ACCOUNT}/playlists", {"limit": 300})
        charts = {}
        for item in body.get("data") or []:
            title = item.get("title") if isinstance(item, dict) else None
            identifier = item.get("id") if isinstance(item, dict) else None
            if not isinstance(identifier, int):
                continue
            if title == WORLDWIDE:
                charts[WORLDWIDE] = (identifier, title)
            elif title in CHART_COUNTRIES:
                charts[CHART_COUNTRIES[title]] = (identifier, title)
        return charts

    def playlist_artists(self, playlist_id: int) -> list[int]:
        """Distinct main artists of a playlist's tracks, in playlist order."""
        body = self.get(f"/playlist/{playlist_id}/tracks", {"limit": 100})
        artists = [
            (track.get("artist") or {}).get("id")
            for track in body.get("data") or []
            if isinstance(track, dict)
        ]
        return list(dict.fromkeys(item for item in artists if isinstance(item, int)))

    def followers(self, artist_id: int) -> int | None:
        value = self.get(f"/artist/{artist_id}").get("nb_fan")
        return value if isinstance(value, int) and value >= 0 else None

    def search_artists(self, name: str) -> list[dict]:
        body = self.get("/search/artist", {"q": name, "limit": 10})
        return [item for item in body.get("data") or [] if isinstance(item, dict)]

    def albums(self, artist_id: int) -> list[dict]:
        body = self.get(f"/artist/{artist_id}/albums", {"limit": 500})
        return [item for item in body.get("data") or [] if isinstance(item, dict)]

    def album_label(self, album_id: int) -> str | None:
        label = self.get(f"/album/{album_id}").get("label")
        return label.strip() if isinstance(label, str) and label.strip() else None

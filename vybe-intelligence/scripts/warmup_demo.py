"""Warm selected latest-date HTTP routes in an already running VYBE instance."""

import argparse
import os
from time import perf_counter
from urllib.parse import urlsplit

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000/api/v1/intelligence"
CORE_ROUTES = (
    "/dataset/summary",
    "/artists?limit=10",
    "/catalog/overview",
    "/market/opportunities?limit=3",
    "/artists/vybe-076/intelligence?include=full",
    "/artists/vybe-012/intelligence?include=activity&include=lifecycle&include=recommendations",
    "/artists/vybe-016/intelligence?include=activity&include=lifecycle&include=forecast&include=recommendations",
)
EXTENDED_ROUTES = (
    "/rankings/breakout?limit=10",
    "/rankings/predictive-breakout?horizon_days=14&limit=10",
    "/lifecycle/summary?limit=5",
    "/similarity/map",
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url", default=os.environ.get("INTELLIGENCE_API_BASE_URL", DEFAULT_BASE_URL)
    )
    parser.add_argument("--timeout", type=float, default=60, help="Per-request timeout in seconds")
    parser.add_argument(
        "--extended", action="store_true", help="Also warm potentially slow catalog routes"
    )
    args = parser.parse_args()
    try:
        base = urlsplit(args.base_url)
    except ValueError:
        parser.error("--base-url must be a versioned HTTP(S) API base URL")
    if (
        base.scheme not in {"http", "https"}
        or not base.hostname
        or not base.path.strip("/")
        or base.username is not None
        or base.query
        or base.fragment
    ):
        parser.error("--base-url must be a versioned HTTP(S) API base URL without credentials")
    if not 0 < args.timeout <= 300:
        parser.error("--timeout must be greater than 0 and at most 300 seconds")

    routes = CORE_ROUTES + EXTENDED_ROUTES if args.extended else CORE_ROUTES
    failed = 0
    with httpx.Client(
        base_url=args.base_url.rstrip("/"), timeout=args.timeout, trust_env=False
    ) as client:
        for route in routes:
            start = perf_counter()
            try:
                status = client.get(route).status_code
                label = str(status)
                ok = 200 <= status < 300
            except httpx.RequestError as error:
                label, ok = type(error).__name__, False
            failed += not ok
            elapsed_ms = (perf_counter() - start) * 1000
            print(
                f"{'OK' if ok else 'FAIL'} {label} {elapsed_ms:.1f} ms {route}",
                flush=True,
            )
    print(f"{len(routes) - failed}/{len(routes)} successful, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

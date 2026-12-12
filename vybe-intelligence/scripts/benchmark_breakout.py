import argparse
import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from statistics import median, quantiles

import httpx

from scripts.generate_integration_kit import EXAMPLES, INTEGRATION, PREFIX, ROOT

BREAKOUT_TYPES = {
    "breakout.json": "BreakoutProfile",
    "breakout_rankings.json": "Ranking",
    "momentum_rankings.json": "Ranking",
    "breakout_history.json": "BreakoutHistory",
    "breakout_sensitivity.json": "Sensitivity",
    "artist_comparison.json": "ArtistComparison",
    "scoring_definitions.json": "ScoringDefinitions",
    "telemetry_summary.json": "TelemetrySummary",
}


def choose_port() -> int:
    for candidate in (8000, 0):
        with socket.socket() as test:
            if sys.platform == "win32":
                test.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                test.bind(("127.0.0.1", candidate))
                return test.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No loopback port available")


def verify(client: httpx.Client, typecheck_dir: Path | None) -> None:
    declarations = ['import type * as API from "./task03_types.js";']
    for index, (name, path) in enumerate(EXAMPLES.items()):
        response = client.get(path).raise_for_status()
        payload = response.json()
        expected = json.loads((INTEGRATION / "examples" / name).read_bytes())
        if payload != expected:
            raise RuntimeError(f"Live response diverged from {name}")
        if name in BREAKOUT_TYPES:
            declarations.append(
                f"const response{index}: API.{BREAKOUT_TYPES[name]} = "
                f"{json.dumps(payload, allow_nan=False)};"
            )
        print(f"200 {path}")
    for path in (
        "/docs",
        "/redoc",
        "/openapi.json",
        f"{PREFIX}/health",
        f"{PREFIX}/system/info",
        f"{PREFIX}/exports/artists.json",
        f"{PREFIX}/exports/metrics.csv",
    ):
        response = client.get(path).raise_for_status()
        if path == "/openapi.json" and response.json() != json.loads(
            (INTEGRATION / "openapi.json").read_bytes()
        ):
            raise RuntimeError("Live OpenAPI diverged from the integration contract")
        print(f"200 {path}")
    telemetry = client.get(f"{PREFIX}/telemetry/summary").raise_for_status().json()
    if (
        telemetry["request_count"] <= 0
        or telemetry["dataset_status"] != "validated_public_snapshot"
    ):
        raise RuntimeError("Telemetry did not report measured requests and the validated snapshot")
    print(f"200 {PREFIX}/telemetry/summary")
    if typecheck_dir is not None:
        declarations.append(f"const telemetry: API.TelemetrySummary = {json.dumps(telemetry)};")
        typecheck_dir.mkdir(parents=True, exist_ok=True)
        (typecheck_dir / "task03_types.ts").write_bytes((INTEGRATION / "types.ts").read_bytes())
        (typecheck_dir / "task03_typecheck.ts").write_text(
            "\n".join(declarations), encoding="utf-8"
        )


def measure(client: httpx.Client, name: str, paths: list[str]) -> None:
    samples = []
    for path in paths:
        start = time.perf_counter()
        client.get(path).raise_for_status()
        samples.append((time.perf_counter() - start) * 1000)
    p95 = quantiles(samples, n=20, method="inclusive")[18]
    print(f"{name}, n={len(samples)}: median {median(samples):.2f} ms, p95 {p95:.2f} ms")


def bench(client: httpx.Client, count: int) -> None:
    artist = f"{PREFIX}/artists/vybe-003/breakout"
    ranking = f"{PREFIX}/rankings/breakout"
    cutoff = date(2025, 6, 25)
    dates = [cutoff - timedelta(days=offset) for offset in range(count)]
    measure(client, "Cold individual breakout", [f"{artist}?as_of={day}" for day in dates])
    measure(client, "Warm individual breakout", [f"{artist}?as_of={cutoff}"] * count)
    measure(
        client,
        "Cold full 120-artist ordering with 10 returned",
        [f"{ranking}?as_of={day}&window_days=60" for day in dates],
    )
    measure(
        client,
        "Warm ranking page (offset 20, limit 10)",
        [f"{ranking}?as_of={dates[-1]}&window_days=60&offset=20"] * count,
    )
    measure(
        client,
        "Cold five-point history",
        [
            f"{artist}/history?window_days=14&interval_days=14"
            f"&start_date={date(2025, 3, 10) + timedelta(days=offset)}"
            f"&end_date={date(2025, 5, 5) + timedelta(days=offset)}"
            for offset in range(count)
        ],
    )
    measure(
        client,
        "Sensitivity on warm features",
        [f"{artist}/sensitivity?as_of={cutoff}&perturbation=10"] * count,
    )


@contextmanager
def loopback_api() -> Iterator[httpx.Client]:
    """Run a local verification server and close only the process started here."""
    port = choose_port()
    environment = os.environ | {
        "HOST": "127.0.0.1",
        "PORT": str(port),
        "DATASET_DIR": str(ROOT / "data/synthetic"),
        "API_PREFIX": PREFIX,
        "APP_NAME": "VYBE Intelligence Core",
        "APP_VERSION": "0.1.0",
        "APP_ENV": "development",
        "LOG_LEVEL": "WARNING",
        "TELEMETRY_ENABLED": "true",
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "app"],
        cwd=ROOT,
        env=environment,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=120
        ) as client:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Temporary server failed during startup")
                try:
                    client.get(f"{PREFIX}/health").raise_for_status()
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                raise TimeoutError("Temporary HTTP server did not start")
            print(f"Temporary HTTP server on port {port}")
            yield client
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        print(f"Stopped temporary HTTP server on port {port}")


def main() -> None:
    """Verify live HTTP contracts and time bounded local requests."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--samples", type=int, choices=range(2, 15), default=10)
    parser.add_argument("--typecheck-dir", type=Path)
    args = parser.parse_args()
    with loopback_api() as client:
        verify(client, args.typecheck_dir)
        bench(client, args.samples)


if __name__ == "__main__":
    main()

"""Collect raw roadworks snapshots from the Autobahn API (bronze layer)."""

from __future__ import annotations

import gzip
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from roadworks_lifecycle.config import DATA_DIR

BASE_URL = "https://verkehr.autobahn.de/o/autobahn"
USER_AGENT = (
    "roadworks-lifecycle/0.1 (https://github.com/auenuev1/autobahn-roadworks-lifecycle)"
)
REQUEST_PAUSE_SECONDS = 0.3
MAX_RETRIES = 3
RAW_DIR = DATA_DIR / "raw" / "roadworks"


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def fetch_json(client: httpx.Client, url: str, max_retries: int = MAX_RETRIES) -> dict:
    """GET a URL and return parsed JSON, retrying transient errors with backoff."""
    for attempt in range(1, max_retries + 1):
        try:
            response = client.get(url, timeout=30)
            response.raise_for_status()
            if response.status_code == 204:  # API uses 204 for "nothing here"
                return {}
            return response.json()
        except (httpx.HTTPError, ValueError):
            if attempt == max_retries:
                raise
            time.sleep(2**attempt)  # 2s, 4s, ...
    raise RuntimeError("unreachable")


def write_gzip_json(path: Path, payload: dict) -> None:
    """Write compressed JSON atomically (temp file, then rename)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    tmp.replace(path)


def collect_snapshot(
    client: httpx.Client,
    base_dir: Path = RAW_DIR,
    pause: float = REQUEST_PAUSE_SECONDS,
    max_retries: int = MAX_RETRIES,
) -> Path:
    """Fetch roadworks for every motorway and store them as one snapshot folder."""
    started = utc_now()
    snapshot_dir = base_dir / f"snapshot_ts={started:%Y-%m-%dT%H-%M-%SZ}"
    snapshot_dir.mkdir(parents=True, exist_ok=False)

    roads = fetch_json(client, f"{BASE_URL}/", max_retries)["roads"]
    results: dict[str, str] = {}
    for road in roads:
        try:
            payload = fetch_json(
                client, f"{BASE_URL}/{road}/services/roadworks", max_retries
            )
            write_gzip_json(snapshot_dir / f"{road}.json.gz", payload)
            results[road] = "ok"
        except (httpx.HTTPError, ValueError) as exc:
            results[road] = f"error: {type(exc).__name__}"
        time.sleep(pause)

    manifest = {
        "started_at": started.isoformat(),
        "finished_at": utc_now().isoformat(),
        "roads": results,
    }
    # Written last: a snapshot without a manifest is incomplete.
    (snapshot_dir / "_manifest.json").write_text(json.dumps(manifest, indent=2))
    return snapshot_dir


def main() -> None:
    with httpx.Client(headers={"User-Agent": USER_AGENT}) as client:
        snapshot = collect_snapshot(client)
    print(f"Snapshot written to {snapshot}")


if __name__ == "__main__":
    main()

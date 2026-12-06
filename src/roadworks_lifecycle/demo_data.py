"""Create a small synthetic dataset so the dashboard can run without real data."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from roadworks_lifecycle.checks import CHECKS
from roadworks_lifecycle.config import DATA_DIR

DEMO_DIR = DATA_DIR / "demo_serving"
ROADS = ["A1", "A3", "A7", "A8", "A40"]


def _write(con: duckdb.DuckDBPyConnection, df: pd.DataFrame, path: Path) -> None:
    con.register("tmp_df", df)
    con.execute(f"COPY tmp_df TO '{path}' (FORMAT parquet)")
    con.unregister("tmp_df")


def build_demo(out_dir: Path = DEMO_DIR, seed: int = 42) -> dict[str, int]:
    """Write synthetic serving tables with the same columns the dashboard expects."""
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    snaps = [now - timedelta(hours=3 * i) for i in range(14 * 8)][::-1]
    last = snaps[-1]

    measures, phases, versions, latest = [], [], [], []
    for n in range(40):
        measure_id = f"DEMO-{n:04d}"
        identifier = f"{measure_id}--demo"
        road = rng.choice(ROADS)
        first = rng.choice(snaps[:-20])
        end_first = first + timedelta(days=rng.randint(10, 120))
        shift = rng.choice([0] * 6 + [7, 14, 21, -5])
        end_latest = end_first + timedelta(days=shift)
        listed = rng.random() > 0.1
        last_seen = last if listed else last - timedelta(days=rng.randint(1, 5))
        change_at = first + (last_seen - first) / 2

        measures.append(
            {
                "measure_id": measure_id,
                "first_seen": first,
                "last_seen": last_seen,
                "project_end_first": end_first.date(),
                "project_end_latest": end_latest.date(),
                "project_end_shift_days": shift,
                "still_in_feed": listed,
            }
        )
        phases.append(
            {
                "identifier": identifier,
                "measure_id": measure_id,
                "road_id": road,
                "first_seen": first,
                "last_seen": last_seen,
                "announced_end_first": end_first,
                "announced_end_latest": end_latest,
                "end_shift_days": shift,
                "still_in_feed": listed,
            }
        )
        spans = [(first, change_at if shift else last_seen, end_first)]
        if shift:
            spans.append((change_at, last_seen, end_latest))
        for valid_from, valid_to, phase_end in spans:
            versions.append(
                {
                    "identifier": identifier,
                    "measure_id": measure_id,
                    "road_id": road,
                    "valid_from": valid_from,
                    "valid_to": valid_to,
                    "phase_end_utc": phase_end,
                }
            )
        if listed:
            latest.append(
                {
                    "snapshot_ts": last,
                    "road_id": road,
                    "identifier": identifier,
                    "measure_id": measure_id,
                    "future": rng.random() < 0.15,
                    "title": f"{road} | Demo section {n}",
                    "lat": rng.uniform(47.8, 54.5),
                    "lon": rng.uniform(7.0, 13.5),
                    "phase_start_utc": first,
                    "phase_end_utc": end_latest,
                    "project_end": end_latest.date(),
                }
            )

    tables = {
        "snapshot_log": pd.DataFrame({"snapshot_ts": snaps, "n_rows": 100}),
        "fct_measure_lifecycle": pd.DataFrame(measures),
        "fct_phase_lifecycle": pd.DataFrame(phases),
        "phase_versions": pd.DataFrame(versions),
        "latest_roadworks": pd.DataFrame(latest),
        "quality_checks": pd.DataFrame(
            {"check_name": list(CHECKS), "violations": 0, "checked_at": now}
        ),
    }
    con = duckdb.connect()
    try:
        for name, df in tables.items():
            _write(con, df, out_dir / f"{name}.parquet")
    finally:
        con.close()
    return {name: len(df) for name, df in tables.items()}


if __name__ == "__main__":
    print(build_demo())

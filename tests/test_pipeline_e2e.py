"""End-to-end test: fake raw snapshots -> bronze -> silver -> dbt -> assertions."""

import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb

from roadworks_lifecycle.load_bronze import load_bronze
from roadworks_lifecycle.silver import build_silver

DBT_DIR = Path(__file__).resolve().parents[1] / "dbt"
IDENTIFIER = "2026-000001--vi-bs.2026-09-08_00-00-00-000.de0"


def _record(end_date: str) -> dict:
    """A long-term roadwork shaped like the real API response."""
    return {
        "identifier": IDENTIFIER,
        "display_type": "ROADWORKS",
        "future": False,
        "isBlocked": "false",
        "title": "A1 | Test - Test",
        "subtitle": " A -> B",
        "startTimestamp": "2026-09-08T00:00:00+02:00",
        "description": [
            "Zeitraum dieser Bauphase:",
            "Beginn: 08.09.26 um 00:00 Uhr",
            f"Ende: {end_date} um 00:00 Uhr",
            f"(Ende der Gesamtmaßnahme: {end_date})",
            "",
            "Länge: 1.5 km | Max. 80 km/h | Maximale Durchfahrtsbreite: 3.75 m",
        ],
        "coordinate": {"lat": 50.0, "long": 7.0},
    }


def _write_snapshot(raw_dir: Path, ts: str, end_date: str) -> None:
    folder = raw_dir / f"snapshot_ts={ts}"
    folder.mkdir(parents=True)
    with gzip.open(folder / "A1.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"roadworks": [_record(end_date)]}, f)


def test_pipeline_detects_end_date_extension(tmp_path):
    raw = tmp_path / "raw"
    _write_snapshot(raw, "2026-11-01T00-00-00Z", "19.12.26")
    _write_snapshot(raw, "2026-11-02T00-00-00Z", "26.12.26")  # extended by 7 days
    db = tmp_path / "e2e.duckdb"

    load_bronze(raw, db)
    build_silver(db)

    result = subprocess.run(
        [str(Path(sys.executable).parent / "dbt"), "build", "--profiles-dir", "."],
        cwd=DBT_DIR,
        env={**os.environ, "DUCKDB_PATH": str(db)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout[-2000:]

    con = duckdb.connect(str(db), read_only=True)
    phase = con.execute(
        "SELECT n_phase_end_changes, end_shift_days FROM fct_phase_lifecycle"
    ).fetchone()
    measure = con.execute("SELECT project_end_shift_days FROM fct_measure_lifecycle").fetchone()
    assert phase == (1, 7)
    assert measure == (7,)

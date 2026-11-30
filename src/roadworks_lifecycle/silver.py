"""Build the silver snapshot table: typed columns plus values parsed from the text."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb

from roadworks_lifecycle.load_bronze import DB_PATH
from roadworks_lifecycle.parsing import parse_description

SILVER_SQL = r"""
CREATE OR REPLACE TABLE silver_roadworks_snapshot AS
SELECT
    b.snapshot_ts, b.road_id, b.identifier,
    NULLIF(regexp_extract(b.identifier, '^(\d{4}-\d+)', 1), '') AS measure_id,
    b.display_type = 'ROADWORKS'                                 AS is_long_term,
    b.future,
    b.is_blocked = 'true'                                        AS is_blocked,
    b.title, b.subtitle, b.lat, b.lon,
    b.start_timestamp AT TIME ZONE 'UTC'                         AS start_ts_utc,
    p.phase_start_utc, p.phase_end_utc, p.project_end,
    p.length_km, p.max_speed_kmh, p.max_width_m
FROM bronze_roadworks b
LEFT JOIN desc_parsed p ON b.description = p.description
"""


def _utc_naive(value: datetime | None) -> datetime | None:
    """Store timestamps as UTC (naive); convert to local time only for display."""
    return value.astimezone(UTC).replace(tzinfo=None) if value else None


def build_silver(db_path: Path = DB_PATH) -> int:
    """Rebuild the silver table from bronze; return its row count."""
    con = duckdb.connect(str(db_path))
    try:
        descriptions = [
            row[0]
            for row in con.execute(
                "SELECT DISTINCT description FROM bronze_roadworks WHERE description IS NOT NULL"
            ).fetchall()
        ]
        con.execute(
            "CREATE OR REPLACE TABLE desc_parsed (description VARCHAR, "
            "phase_start_utc TIMESTAMP, phase_end_utc TIMESTAMP, project_end DATE, "
            "length_km DOUBLE, max_speed_kmh INTEGER, max_width_m DOUBLE)"
        )
        rows = []
        for text in descriptions:  # parse each distinct text only once
            p = parse_description(text)
            rows.append(
                (
                    text,
                    _utc_naive(p.phase_start),
                    _utc_naive(p.phase_end),
                    p.project_end,
                    p.length_km,
                    p.max_speed_kmh,
                    p.max_width_m,
                )
            )
        con.executemany("INSERT INTO desc_parsed VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        con.execute(SILVER_SQL)
        return con.execute("SELECT count(*) FROM silver_roadworks_snapshot").fetchone()[0]
    finally:
        con.close()


if __name__ == "__main__":
    print(f"silver_roadworks_snapshot rows: {build_silver()}")

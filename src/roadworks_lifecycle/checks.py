"""Data quality checks on the silver table; each returns the number of violations."""

from __future__ import annotations

import duckdb

from roadworks_lifecycle.load_bronze import DB_PATH

T = "silver_roadworks_snapshot"
CHECKS = {
    "long-term rows without parsed phase end": f"SELECT count(*) FROM {T} WHERE is_long_term AND phase_end_utc IS NULL",  # noqa: E501
    "phase end before phase start": f"SELECT count(*) FROM {T} WHERE phase_end_utc < phase_start_utc",  # noqa: E501
    "coordinates missing or outside Germany": f"SELECT count(*) FROM {T} WHERE lat IS NULL OR lon IS NULL "  # noqa: E501
    "OR lat NOT BETWEEN 47 AND 55.5 OR lon NOT BETWEEN 5.5 AND 15.5",
    "missing measure_id": f"SELECT count(*) FROM {T} WHERE measure_id IS NULL",
    "duplicate (snapshot, road, identifier)": f"SELECT count(*) FROM (SELECT 1 FROM {T} "
    "GROUP BY snapshot_ts, road_id, identifier HAVING count(*) > 1)",
}


def run_checks(db_path=DB_PATH) -> dict[str, int]:
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return {name: con.execute(sql).fetchone()[0] for name, sql in CHECKS.items()}
    finally:
        con.close()


if __name__ == "__main__":
    for name, violations in run_checks().items():
        print(f"{'PASS' if violations == 0 else 'FAIL'}  {violations:>6}  {name}")

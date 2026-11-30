"""Export serving tables to Parquet so the dashboard never touches the DuckDB file."""

from __future__ import annotations

from pathlib import Path

import duckdb

from roadworks_lifecycle.config import DATA_DIR
from roadworks_lifecycle.load_bronze import DB_PATH

SERVING_DIR = DATA_DIR / "serving"

EXPORTS = {
    "fct_phase_lifecycle": "SELECT * FROM fct_phase_lifecycle",
    "fct_measure_lifecycle": "SELECT * FROM fct_measure_lifecycle",
    "latest_roadworks": (
        "SELECT * FROM silver_roadworks_snapshot WHERE is_long_term "
        "AND snapshot_ts = (SELECT max(snapshot_ts) FROM silver_roadworks_snapshot)"
    ),
    "snapshot_log": (
        "SELECT snapshot_ts, count(*) AS n_rows FROM silver_roadworks_snapshot "
        "GROUP BY snapshot_ts ORDER BY snapshot_ts"
    ),
}


def export_serving(db_path: Path = DB_PATH, out_dir: Path = SERVING_DIR) -> dict[str, int]:
    """Write each serving table atomically (temp file, then rename); return row counts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        counts = {}
        for name, sql in EXPORTS.items():
            tmp = out_dir / f"{name}.parquet.tmp"
            con.execute(f"COPY ({sql}) TO '{tmp}' (FORMAT parquet)")
            tmp.replace(out_dir / f"{name}.parquet")
            counts[name] = con.execute(f"SELECT count(*) FROM ({sql})").fetchone()[0]
        return counts
    finally:
        con.close()


if __name__ == "__main__":
    print(export_serving())

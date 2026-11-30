"""Load raw roadworks snapshots into a DuckDB bronze table."""

from pathlib import Path

import duckdb

from roadworks_lifecycle.config import DATA_DIR

DB_PATH = DATA_DIR / "roadworks.duckdb"
RAW_DIR = DATA_DIR / "raw" / "roadworks"

BRONZE_SQL = r"""
CREATE OR REPLACE TABLE bronze_roadworks AS
SELECT
    strptime(regexp_extract(filename, 'snapshot_ts=([^/]+)/', 1),
             '%Y-%m-%dT%H-%M-%SZ')                         AS snapshot_ts,
    regexp_extract(filename, '([^/]+)\.json\.gz$', 1)      AS road_id,
    r.identifier                                           AS identifier,
    r.display_type                                         AS display_type,
    r.future                                               AS future,
    r.isBlocked                                            AS is_blocked,
    r.title                                                AS title,
    r.subtitle                                             AS subtitle,
    TRY_CAST(r.startTimestamp AS TIMESTAMPTZ)              AS start_timestamp,
    array_to_string(r.description, chr(10))                AS description,
    r.coordinate.lat                                       AS lat,
    r.coordinate."long"                                    AS lon
FROM (
    SELECT filename, unnest(roadworks) AS r
    FROM read_json_auto('{glob}', filename = true, union_by_name = true)
)
"""


def load_bronze(raw_dir: Path = RAW_DIR, db_path: Path = DB_PATH) -> int:
    """Rebuild the bronze table from all raw snapshots; return the row count."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        con.execute(BRONZE_SQL.format(glob=f"{raw_dir}/*/*.json.gz"))
        return con.execute("SELECT count(*) FROM bronze_roadworks").fetchone()[0]
    finally:
        con.close()


if __name__ == "__main__":
    print(f"bronze_roadworks rows: {load_bronze()}")

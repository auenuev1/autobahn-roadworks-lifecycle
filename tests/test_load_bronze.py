import gzip
import json

import duckdb

from roadworks_lifecycle.load_bronze import load_bronze


def test_load_bronze_flattens_one_roadwork(tmp_path):
    snap = tmp_path / "raw" / "snapshot_ts=2026-01-01T00-00-00Z"
    snap.mkdir(parents=True)
    record = {
        "identifier": "id1",
        "display_type": "ROADWORKS",
        "future": False,
        "isBlocked": "false",
        "title": "A1 | x",
        "subtitle": "s",
        "startTimestamp": "2026-09-08T00:00:00+02:00",
        "description": ["a", "b"],
        "coordinate": {"lat": 50.0, "long": 7.0},
    }
    with gzip.open(snap / "A1.json.gz", "wt") as f:
        json.dump({"roadworks": [record]}, f)

    db = tmp_path / "test.duckdb"
    assert load_bronze(tmp_path / "raw", db) == 1

    con = duckdb.connect(str(db))
    row = con.execute(
        "SELECT road_id, identifier, description, lat FROM bronze_roadworks"
    ).fetchone()
    assert row == ("A1", "id1", "a\nb", 50.0)

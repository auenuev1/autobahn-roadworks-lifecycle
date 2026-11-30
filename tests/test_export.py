import duckdb

from roadworks_lifecycle.export import export_serving


def test_export_serving_writes_parquet(tmp_path):
    db = tmp_path / "t.duckdb"
    con = duckdb.connect(str(db))
    con.execute("CREATE TABLE fct_phase_lifecycle AS SELECT 'a' AS identifier")
    con.execute("CREATE TABLE fct_measure_lifecycle AS SELECT 'm' AS measure_id")
    con.execute(
        "CREATE TABLE silver_roadworks_snapshot AS "
        "SELECT TIMESTAMP '2026-01-01 00:00:00' AS snapshot_ts, true AS is_long_term"
    )
    con.close()

    counts = export_serving(db, tmp_path / "out")

    assert counts == {
        "fct_phase_lifecycle": 1,
        "fct_measure_lifecycle": 1,
        "latest_roadworks": 1,
        "snapshot_log": 1,
    }
    assert (tmp_path / "out" / "snapshot_log.parquet").exists()

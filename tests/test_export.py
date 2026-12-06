import duckdb

from roadworks_lifecycle.export import export_quality, export_serving


def test_export_serving_writes_parquet(tmp_path):
    db = tmp_path / "t.duckdb"
    con = duckdb.connect(str(db))
    con.execute("CREATE TABLE fct_phase_lifecycle AS SELECT 'a' AS identifier")
    con.execute("CREATE TABLE fct_measure_lifecycle AS SELECT 'm' AS measure_id")
    con.execute("CREATE TABLE int_phase_versions AS SELECT 'a' AS identifier, 1 AS version_no")
    con.execute(
        "CREATE TABLE silver_roadworks_snapshot AS "
        "SELECT TIMESTAMP '2026-01-01 00:00:00' AS snapshot_ts, true AS is_long_term"
    )
    con.close()

    counts = export_serving(db, tmp_path / "out")

    assert counts == {
        "fct_phase_lifecycle": 1,
        "fct_measure_lifecycle": 1,
        "phase_versions": 1,
        "latest_roadworks": 1,
        "snapshot_log": 1,
    }
    assert (tmp_path / "out" / "phase_versions.parquet").exists()


def _silver_db(path, phase_end_sql: str):
    con = duckdb.connect(str(path))
    con.execute(
        "CREATE TABLE silver_roadworks_snapshot AS SELECT "
        "TIMESTAMP '2026-01-01 00:00:00' AS snapshot_ts, 'A1' AS road_id, "
        "'id1' AS identifier, '2026-000001' AS measure_id, true AS is_long_term, "
        f"TIMESTAMP '2026-01-01 00:00:00' AS phase_start_utc, {phase_end_sql} AS phase_end_utc, "
        "50.0 AS lat, 7.0 AS lon"
    )
    con.close()


def _read_quality(out_dir):
    return dict(
        duckdb.sql(
            f"SELECT check_name, violations FROM read_parquet('{out_dir}/quality_checks.parquet')"
        ).fetchall()
    )


def test_export_quality_all_pass(tmp_path):
    db = tmp_path / "ok.duckdb"
    _silver_db(db, "TIMESTAMP '2026-02-01 00:00:00'")

    results = export_quality(db, tmp_path / "out")

    assert all(v == 0 for v in results.values())
    assert _read_quality(tmp_path / "out") == results


def test_export_quality_reports_missing_phase_end(tmp_path):
    db = tmp_path / "bad.duckdb"
    _silver_db(db, "CAST(NULL AS TIMESTAMP)")

    export_quality(db, tmp_path / "out")

    quality = _read_quality(tmp_path / "out")
    assert quality["long-term rows without parsed phase end"] == 1

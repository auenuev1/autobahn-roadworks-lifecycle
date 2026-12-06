import duckdb

from roadworks_lifecycle.demo_data import build_demo


def test_build_demo_writes_consistent_tables(tmp_path):
    counts = build_demo(tmp_path, seed=1)

    assert counts["fct_measure_lifecycle"] == 40
    assert (tmp_path / "snapshot_log.parquet").exists()

    con = duckdb.connect()
    bad = con.execute(
        f"SELECT count(*) FROM read_parquet('{tmp_path}/fct_measure_lifecycle.parquet') "
        "WHERE project_end_shift_days <> date_diff('day', project_end_first, project_end_latest)"
    ).fetchone()[0]
    con.close()
    assert bad == 0

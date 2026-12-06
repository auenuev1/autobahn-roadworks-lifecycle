"""Dagster definitions: hourly pipeline from raw snapshot to dbt marts."""

import json
import subprocess
from pathlib import Path

import dagster as dg
import httpx

from roadworks_lifecycle.checks import run_checks
from roadworks_lifecycle.collector import USER_AGENT, collect_snapshot
from roadworks_lifecycle.export import export_quality, export_serving
from roadworks_lifecycle.load_bronze import load_bronze
from roadworks_lifecycle.silver import build_silver

DBT_DIR = Path(__file__).resolve().parents[2] / "dbt"
MAX_FAILED_ROAD_SHARE = 0.10


@dg.asset
def raw_roadworks_snapshot() -> dg.MaterializeResult:
    """Fetch one raw snapshot of all motorways (bronze files on disk)."""
    with httpx.Client(headers={"User-Agent": USER_AGENT}) as client:
        snapshot = collect_snapshot(client)
    roads = json.loads((snapshot / "_manifest.json").read_text())["roads"]
    failed = [road for road, status in roads.items() if status != "ok"]
    if len(failed) > MAX_FAILED_ROAD_SHARE * len(roads):
        raise dg.Failure(description=f"{len(failed)} of {len(roads)} roads failed")
    return dg.MaterializeResult(
        metadata={"snapshot": str(snapshot), "roads": len(roads), "failed": len(failed)}
    )


@dg.asset(deps=[raw_roadworks_snapshot])
def bronze_roadworks() -> dg.MaterializeResult:
    """Rebuild the DuckDB bronze table from all raw snapshots."""
    return dg.MaterializeResult(metadata={"rows": load_bronze()})


@dg.asset(deps=[bronze_roadworks])
def silver_roadworks_snapshot() -> dg.MaterializeResult:
    """Parse and type the bronze rows."""
    return dg.MaterializeResult(metadata={"rows": build_silver()})


@dg.asset_check(asset=silver_roadworks_snapshot)
def silver_quality_checks() -> dg.AssetCheckResult:
    """Run the data quality checks; fail if any check has violations."""
    results = run_checks()
    return dg.AssetCheckResult(
        passed=not any(results.values()),
        metadata={"violations": dg.MetadataValue.json(results)},
    )


@dg.asset(deps=[silver_roadworks_snapshot])
def dbt_marts() -> dg.MaterializeResult:
    """Run dbt build (models and tests) on top of the silver table."""
    result = subprocess.run(
        ["dbt", "build", "--profiles-dir", "."],
        cwd=DBT_DIR,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise dg.Failure(description=result.stdout[-2000:])
    return dg.MaterializeResult(metadata={"dbt_output_tail": result.stdout[-500:]})


@dg.asset(deps=[dbt_marts])
def serving_layer() -> dg.MaterializeResult:
    """Export final tables and the quality report to Parquet for the dashboard."""
    counts = export_serving()
    checks = export_quality()
    failing = sum(1 for violations in checks.values() if violations)
    return dg.MaterializeResult(metadata={**counts, "failing_checks": failing})


hourly_job = dg.define_asset_job("hourly_pipeline", selection=dg.AssetSelection.all())
hourly_schedule = dg.ScheduleDefinition(
    job=hourly_job,
    cron_schedule="5 * * * *",
    execution_timezone="UTC",
    default_status=dg.DefaultScheduleStatus.RUNNING,
)

defs = dg.Definitions(
    assets=[
        raw_roadworks_snapshot,
        bronze_roadworks,
        silver_roadworks_snapshot,
        dbt_marts,
        serving_layer,
    ],
    asset_checks=[silver_quality_checks],
    jobs=[hourly_job],
    schedules=[hourly_schedule],
)

# Autobahn Roadworks Lifecycle

Do announced Autobahn roadworks end on time? The official Autobahn API only shows
the *current* state, so this project collects regular snapshots and builds the
history that the API does not provide: when roadworks appear, how their announced
end dates move, and when they leave the feed.

![Dashboard](docs/dashboard.png)

## Early findings
These are early indicators from a short observation window, not statistics.

- Observation window: <first date> to <last date> (<N> snapshots; data in <X>% of the hourly slots)
- <P> projects tracked: <a> with a later announced end, <b> with an earlier one, the rest unchanged so far
- Phases (parts of a project) change their end dates more often (<c> of <Q>) than whole projects
- Limits: a roadwork leaving the feed does not prove it was finished, and collection has gaps (see the coverage chart in the dashboard)

## Architecture
```mermaid
flowchart LR
    API[Autobahn API] --> RAW[Raw snapshots .json.gz]
    GHA[GitHub Actions, every 3 h] -.-> RAW
    RAW --> BRONZE[(DuckDB bronze)]
    BRONZE --> SILVER[(Silver + quality checks)]
    SILVER --> DBT[dbt marts]
    DBT --> PQ[Parquet serving layer]
    PQ --> APP[Streamlit dashboard]
    DAG[Dagster] -.-> BRONZE
```

## Quickstart
```bash
uv sync --dev
export DAGSTER_HOME="$PWD/.dagster_home" && mkdir -p "$DAGSTER_HOME"
uv run dagster dev                    # materialize all assets; the schedule runs hourly
uv run streamlit run app/dashboard.py
uv run pytest                         # unit, dbt and end-to-end tests
```

## Design decisions
- **Raw data is kept unchanged.** The API returns only the current state, so each response is stored as received. Every later step can be rebuilt from it.
- **Project vs phase.** The identifier changes with each phase, while its first part identifies the project (`measure_id`). Overrun questions are answered per project.
- **History from window functions, not `dbt snapshot`.** Every snapshot is already stored, so versions are computed reproducibly from the data.
- **Free text becomes columns.** End dates exist only in German text, so a unit-tested parser extracts them. Unparsable values become NULL and are counted by a quality check instead of stopping the pipeline.
- **Serving layer as Parquet.** DuckDB allows one writer, so the dashboard reads exported files.
- **All timestamps in UTC;** local time is only used for display.
- **Polite collection.** Pauses between requests, retries with backoff, an identifying User-Agent, and a loud failure when more than 10% of roads fail.

## Data quality and tests
- Quality checks on the silver table: parsing gaps, impossible dates, coordinates, duplicates
- dbt tests on every mart
- An end-to-end test with fake snapshots and known expected results, run in CI

## Limitations
- Leaving the feed does not prove completion.
- Collection gaps occur when the scheduler does not run. They are visible in the dashboard and are not filled in afterwards.
- Short observation window. A survival analysis and an overrun model are planned for when enough data exists.


## Data source and terms
Data: Die Autobahn GmbH des Bundes, Autobahn App API
(https://verkehr.autobahn.de/o/autobahn), openly accessible without authentication.
As of December 2026 I found no license or terms of use published for it, so this
repository does **not** contain or republish any of its data. It holds code, tests and
aggregate results only. The collector rebuilds the dataset from the API at a low request
rate with an identifying User-Agent.

To try the dashboard without any real data, run it in demo mode with synthetic data:
`uv run python -m roadworks_lifecycle.demo_data && DASHBOARD_DEMO=1 uv run streamlit run src/app/dashboard.py`

If you represent the data provider and want anything changed or removed, please open an issue.
"""Streamlit dashboard: do announced Autobahn roadworks end on time?"""

from datetime import datetime, timezone
from pathlib import Path

import duckdb
import streamlit as st


def project_root() -> Path:
    """Find the project root by walking up to the folder containing pyproject.toml."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").exists():
            return parent
    raise RuntimeError("pyproject.toml not found above the dashboard file")


SERVING = project_root() / "data" / "serving"


@st.cache_data(ttl=300)
def load(name: str):
    path = SERVING / f"{name}.parquet"
    return duckdb.sql(f"SELECT * FROM read_parquet('{path}')").df()


st.set_page_config(page_title="Autobahn Roadworks Lifecycle", layout="wide")
st.title("Do Autobahn roadworks end on time?")
st.caption(
    "Source: Autobahn GmbH open API; hourly snapshots collected by this project. "
    "All times UTC."
)

snapshots = load("snapshot_log")
measures = load("fct_measure_lifecycle")
phases = load("fct_phase_lifecycle")
latest = load("latest_roadworks")

now = datetime.now(timezone.utc).replace(tzinfo=None)
hours_since = (
    now - snapshots["snapshot_ts"].max().to_pydatetime()
).total_seconds() / 3600

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Snapshots", len(snapshots))
c2.metric("Observed since", str(snapshots["snapshot_ts"].min().date()))
c3.metric("Hours since last snapshot", f"{hours_since:.1f}")
c4.metric("Projects tracked", len(measures))
extended = measures["project_end_shift_days"] > 0
shortened = measures["project_end_shift_days"] < 0
c5.metric("Extended / shortened", f"{int(extended.sum())} / {int(shortened.sum())}")

st.subheader("Long-term roadworks in the latest snapshot")
extended_ids = set(measures.loc[extended, "measure_id"])
shortened_ids = set(measures.loc[shortened, "measure_id"])


def color(measure_id: str) -> str:
    if measure_id in extended_ids:
        return "#d62728"  # red: project end date moved later
    if measure_id in shortened_ids:
        return "#2ca02c"  # green: project end date moved earlier
    return "#1f77b4"  # blue: unchanged so far


points = latest.dropna(subset=["lat", "lon"]).copy()
points["color"] = points["measure_id"].map(color)
st.map(points, latitude="lat", longitude="lon", color="color", size=400)
st.caption("Red: project end extended. Green: shortened. Blue: unchanged so far.")

st.subheader("Largest changes of announced phase end dates")
shifts = phases[phases["end_shift_days"].fillna(0) != 0].sort_values(
    "end_shift_days", ascending=False
)
st.dataframe(
    shifts[
        [
            "identifier",
            "measure_id",
            "road_id",
            "announced_end_first",
            "announced_end_latest",
            "end_shift_days",
            "still_in_feed",
        ]
    ]
)

st.subheader("Collection coverage")
per_day = snapshots.assign(day=snapshots["snapshot_ts"].dt.date).groupby("day").size()
st.bar_chart(per_day)
st.caption("Snapshots per day (hourly collection should give 24). Gaps mean no data.")

with st.expander("Method and limits"):
    st.markdown(
        "- A roadwork leaving the feed does not prove it was finished.\n"
        "- Phases change more often than projects; projects (measures) are the unit "
        "for overrun questions.\n"
        "- Observation window is short, so these numbers are early indicators, not rates."
    )

"""Streamlit dashboard: do announced Autobahn roadworks finish on time?"""

import os
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

LOCAL_TZ = "Europe/Berlin"
STALE_AFTER_HOURS = 6

STATUS_COLORS = {
    "Finish date pushed back": "#d62728",
    "Finish date moved earlier": "#2ca02c",
    "No change seen so far": "#1f77b4",
}

CHECK_EXPLANATIONS = {
    "long-term rows without parsed phase end": "Every long-term roadwork should have a finish date that we could read.",
    "phase end before phase start": "A stage cannot end before it starts.",
    "coordinates missing or outside Germany": "Every roadwork needs a location inside Germany.",
    "missing measure_id": "Every stage must belong to a project.",
    "duplicate (snapshot, road, identifier)": "A stage may appear only once in each copy of the list.",
}


def project_root() -> Path:
    """Find the project root by walking up to the folder containing pyproject.toml."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").exists():
            return parent
    raise RuntimeError("pyproject.toml not found above the dashboard file")


DEMO = bool(os.environ.get("DASHBOARD_DEMO"))
SERVING = project_root() / "data" / ("demo_serving" if DEMO else "serving")
if DEMO and not (SERVING / "snapshot_log.parquet").exists():
    from roadworks_lifecycle.demo_data import build_demo

    build_demo(SERVING)


@st.cache_data(ttl=300)
def load(name: str) -> pd.DataFrame:
    path = SERVING / f"{name}.parquet"
    return duckdb.sql(f"SELECT * FROM read_parquet('{path}')").df()


def load_optional(name: str) -> pd.DataFrame | None:
    """Load a serving table, or None if it has not been exported yet."""
    try:
        return load(name)
    except duckdb.IOException:
        return None


def to_local(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Convert UTC timestamp columns to German local time for display."""
    out = df.copy()
    for col in columns:
        if col in out and pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].dt.tz_localize("UTC").dt.tz_convert(LOCAL_TZ).dt.tz_localize(None)
    return out


def fmt(value, with_time: bool = False) -> str:
    """Format a date for display; 'unknown' if missing."""
    if pd.isna(value):
        return "unknown"
    return pd.Timestamp(value).strftime("%d %b %Y %H:%M" if with_time else "%d %b %Y")


def status_label(shift_days) -> str:
    if pd.notna(shift_days) and shift_days > 0:
        return "Finish date pushed back"
    if pd.notna(shift_days) and shift_days < 0:
        return "Finish date moved earlier"
    return "No change seen so far"


def promise_history(versions: pd.DataFrame) -> pd.DataFrame:
    """Step-chart points of announced stage end dates, one series per distinct history."""
    versions = versions.sort_values(["identifier", "valid_from"])
    changed = versions.groupby("identifier")["phase_end_utc"].transform(lambda s: s.ne(s.shift()))
    steps = versions[changed][["identifier", "valid_from", "phase_end_utc"]].rename(
        columns={"valid_from": "checked_at"}
    )
    last = (
        versions.groupby("identifier")
        .tail(1)[["identifier", "valid_to", "phase_end_utc"]]
        .rename(columns={"valid_to": "checked_at"})
    )
    points = pd.concat([steps, last]).drop_duplicates().sort_values(["identifier", "checked_at"])

    signatures = {
        identifier: tuple(zip(group["checked_at"], group["phase_end_utc"], strict=True))
        for identifier, group in points.groupby("identifier")
    }
    groups: dict[tuple, list[str]] = {}
    for identifier, signature in signatures.items():
        groups.setdefault(signature, []).append(identifier)

    label_of, count_of = {}, {}
    for number, ids in enumerate(groups.values(), start=1):
        for identifier in ids:
            label_of[identifier] = f"Group {number} ({len(ids)} stage{'s' if len(ids) > 1 else ''})"
            count_of[identifier] = len(ids)
    points["series"] = points["identifier"].map(label_of)
    points["n_stages"] = points["identifier"].map(count_of)
    return points.drop_duplicates(["series", "checked_at"])


# =============================================================================
st.set_page_config(page_title="Do motorway roadworks finish on time?", layout="wide")
if DEMO:
    st.warning(
        "DEMO MODE: all data on this page is synthetic and invented for demonstration. "
        "It does not describe real roadworks."
    )

snapshots = to_local(load("snapshot_log"), ["snapshot_ts"])
measures = to_local(load("fct_measure_lifecycle"), ["first_seen", "last_seen"])
phases = to_local(
    load("fct_phase_lifecycle"),
    ["first_seen", "last_seen", "announced_end_first", "announced_end_latest"],
)
latest = to_local(load("latest_roadworks"), ["snapshot_ts", "phase_start_utc", "phase_end_utc"])
versions = load_optional("phase_versions")
if versions is not None:
    versions = to_local(versions, ["valid_from", "valid_to", "phase_end_utc"])

first_snapshot = snapshots["snapshot_ts"].min()
last_snapshot = snapshots["snapshot_ts"].max()
now_local = pd.Timestamp.now(tz=LOCAL_TZ).tz_localize(None)
hours_since = (now_local - last_snapshot).total_seconds() / 3600
period_days = (last_snapshot - first_snapshot).total_seconds() / 86400

# --- Title and intro ---------------------------------------------------------
st.title("Do motorway roadworks in Germany finish on time?")
st.markdown(
    "Germany's motorway operator (*Die Autobahn GmbH des Bundes*) publishes a list of "
    "roadworks, each with an announced finish date. The list only shows **today's** "
    "situation, so nobody can see whether those dates hold. This project saves a copy of "
    "the list several times a day and compares the copies. **This page shows what "
    "changed.**"
)
st.info(
    "**Key terms**\n\n"
    "- **Long-term roadwork:** a construction site that lasts days, weeks or months "
    "(one-day sites are ignored).\n"
    "- **Project:** one construction undertaking. It is often split into several "
    "**stages**, and each stage has its own announced finish date.\n"
    "- **Announced finish date:** the end date published on the list. It can change.\n"
    "- **Copy of the list:** a saved version of the roadworks list at one point in time.\n"
    "- **Left the list:** a stage no longer appears. It may be finished, replaced by the "
    "next stage, or just removed. We cannot tell which.\n\n"
    "All times on this page are German time."
)

if hours_since > STALE_AFTER_HOURS:
    st.warning(
        f"The newest copy of the list is {hours_since:.0f} hours old "
        f"({fmt(last_snapshot, True)}). Saving copies may have stopped, so the numbers "
        "below may be out of date."
    )
else:
    st.success(f"The data is up to date: the newest copy is {hours_since:.1f} hours old.")

# --- 1. The short answer -----------------------------------------------------
st.header("1. The short answer")

shift = measures["project_end_shift_days"].fillna(0)
n_projects = len(measures)
n_later = int((shift > 0).sum())
n_earlier = int((shift < 0).sum())
n_same = n_projects - n_later - n_earlier

c1, c2, c3, c4 = st.columns(4)
c1.metric(
    "Days watched",
    f"{period_days:.1f}",
    help="Time between our first and our newest copy of the list.",
)
c2.metric(
    "Projects tracked",
    n_projects,
    help="Construction projects with at least one long-term roadwork.",
)
c3.metric(
    "Finish date pushed back",
    n_later,
    help="Projects whose announced finish is later than when we first saw it.",
)
c4.metric(
    "Finish date moved earlier",
    n_earlier,
    help="Projects whose announced finish is earlier than when we first saw it.",
)

st.markdown(
    f"- We have watched **{n_projects} construction projects** for **{period_days:.1f} days** "
    f"(since {fmt(first_snapshot)}).\n"
    f"- **{n_later}** now announce a **later** finish date than at first sight, "
    f"**{n_earlier}** an **earlier** one, and **{n_same}** have not changed so far."
)
if n_later:
    top = measures.loc[shift.idxmax()]
    top_road = ", ".join(
        sorted(set(phases.loc[phases["measure_id"] == top["measure_id"], "road_id"]))
    )
    st.markdown(
        f"- The biggest postponement so far: **{int(top['project_end_shift_days'])} days** "
        f"(project {top['measure_id']} on {top_road})."
    )
st.caption(
    'Please read this carefully: "no change seen so far" does **not** mean "on time". '
    "It only means that the announced date has not changed while we were watching, and "
    "we have only been watching for a short time."
)

# --- 2. Map ------------------------------------------------------------------
st.header("2. Where are the roadworks?")
st.markdown(
    "Each dot is one long-term roadwork stage on the newest copy of the list. The "
    "**color** shows what happened to the finish date of the whole project. "
    "**Hover over a dot** for details. Use the filters on the left."
)

points = latest.dropna(subset=["lat", "lon"]).merge(
    measures[["measure_id", "project_end_shift_days"]], on="measure_id", how="left"
)
points["Finish date status"] = points["project_end_shift_days"].map(status_label)
points["Change so far (days)"] = points["project_end_shift_days"].fillna(0).astype(int)
points["Motorway"] = points["road_id"]
points["Status"] = points["future"].map({True: "Not started yet", False: "Under way"})
points["Stage ends"] = points["phase_end_utc"].map(lambda x: fmt(x, True))
points["Project finish"] = points["project_end"].map(fmt)

st.sidebar.header("Filters for the map")
road_choice = st.sidebar.multiselect("Motorway (empty = all)", sorted(points["road_id"].unique()))
status_choice = st.sidebar.multiselect(
    "Finish date status", list(STATUS_COLORS), default=list(STATUS_COLORS)
)
include_future = st.sidebar.checkbox("Include roadworks that have not started yet", value=True)

view = points[points["Finish date status"].isin(status_choice)]
if road_choice:
    view = view[view["road_id"].isin(road_choice)]
if not include_future:
    view = view[~view["future"]]

st.caption(f"Showing {len(view)} of {len(points)} roadwork stages.")
if view.empty:
    st.info("No roadworks match the filters.")
else:
    fig = px.scatter_map(
        view,
        lat="lat",
        lon="lon",
        color="Finish date status",
        color_discrete_map=STATUS_COLORS,
        category_orders={"Finish date status": list(STATUS_COLORS)},
        hover_name="title",
        hover_data={
            "Motorway": True,
            "Status": True,
            "Stage ends": True,
            "Project finish": True,
            "Change so far (days)": True,
            "lat": False,
            "lon": False,
            "Finish date status": False,
        },
        center={"lat": 51.2, "lon": 10.4},
        zoom=5,
        height=600,
        map_style="open-street-map",
    )
    fig.update_traces(marker={"size": 9})
    fig.update_layout(
        legend_title_text="What happened to the project's finish date?",
        legend={"orientation": "h", "y": 1.02, "x": 0},
        margin={"l": 0, "r": 0, "t": 30, "b": 0},
    )
    st.plotly_chart(fig, use_container_width=True)

# --- 3. Projects that changed ------------------------------------------------
st.header("3. Which projects changed their finish date?")
st.markdown(
    "Every project whose announced finish date is different from when we first saw it. "
    "A **positive** number of days means the finish was **pushed back**, a **negative** "
    "number means it moved **earlier**."
)
road_of = phases.groupby("measure_id")["road_id"].agg(lambda s: ", ".join(sorted(set(s))))
changed_projects = measures[shift != 0].copy()
changed_projects["Motorway"] = changed_projects["measure_id"].map(road_of)
changed_projects["Still on the list"] = changed_projects["still_in_feed"].map(
    {True: "Yes", False: "No"}
)
changed_projects["Finish date first seen"] = changed_projects["project_end_first"].map(fmt)
changed_projects["Finish date now"] = changed_projects["project_end_latest"].map(fmt)
changed_projects = changed_projects.sort_values(
    "project_end_shift_days", key=lambda s: s.abs(), ascending=False
)
if changed_projects.empty:
    st.info("No project has changed its finish date yet.")
else:
    st.dataframe(
        changed_projects[
            [
                "Motorway",
                "measure_id",
                "Finish date first seen",
                "Finish date now",
                "project_end_shift_days",
                "Still on the list",
            ]
        ].rename(
            columns={
                "measure_id": "Project ID",
                "project_end_shift_days": "Change (days)",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )

# --- 4. One project in detail ------------------------------------------------
st.header("4. Look at one project in detail")
st.markdown("Pick a project to see, in short, what changed and when.")
summary = phases.groupby("measure_id").agg(
    road=("road_id", "first"),
    n_stages=("identifier", "count"),
    n_changed=("end_shift_days", lambda s: int((s.fillna(0) != 0).sum())),
    max_shift=("end_shift_days", lambda s: float(s.fillna(0).abs().max())),
)
summary = summary[summary["n_changed"] > 0].sort_values("max_shift", ascending=False)

if versions is None:
    st.info("The change history has not been prepared yet. It appears after the next pipeline run.")
elif summary.empty:
    st.info("No project has changed a stage finish date yet.")
else:
    chosen = st.selectbox(
        "Project",
        list(summary.index),
        format_func=lambda m: (
            f"Project {m} on {summary.loc[m, 'road']}: "
            f"{summary.loc[m, 'n_changed']} of {summary.loc[m, 'n_stages']} stages changed, "
            f"by up to {summary.loc[m, 'max_shift']:.0f} days"
        ),
    )
    project = measures.set_index("measure_id").loc[chosen]
    row = summary.loc[chosen]
    st.markdown(
        f"- Project **{chosen}** is on **{row['road']}** and has **{row['n_stages']} stages**. "
        f"**{row['n_changed']}** of them changed their announced finish date.\n"
        f"- Finish date of the whole project: **{fmt(project['project_end_first'])}** when "
        f"first seen, **{fmt(project['project_end_latest'])}** now."
    )

    stage_history = (
        versions[versions["measure_id"] == chosen].sort_values(["identifier", "valid_from"]).copy()
    )
    stage_history["old_end"] = stage_history.groupby("identifier")["phase_end_utc"].shift()
    events = stage_history[
        stage_history["old_end"].notna()
        & (stage_history["phase_end_utc"] != stage_history["old_end"])
    ]
    if events.empty:
        st.info("No stage finish date change could be read for this project.")
    else:
        changes = (
            events.groupby(["valid_from", "old_end", "phase_end_utc"])
            .size()
            .rename("stages")
            .reset_index()
            .sort_values("valid_from")
        )
        st.markdown("**What changed:**")
        st.dataframe(
            pd.DataFrame(
                {
                    "Noticed on": changes["valid_from"].map(lambda x: fmt(x, True)),
                    "Old finish date": changes["old_end"].map(lambda x: fmt(x, True)),
                    "New finish date": changes["phase_end_utc"].map(lambda x: fmt(x, True)),
                    "Change (days)": (changes["phase_end_utc"] - changes["old_end"]).dt.days,
                    "Stages affected": changes["stages"],
                }
            ),
            use_container_width=True,
            hide_index=True,
        )
        st.caption(
            '"Noticed on" is the first copy of the list that showed the new date. It is '
            "not necessarily the day the operator decided on it. Stages that changed in "
            "exactly the same way are counted together in one row."
        )

# --- 5. Left the list early --------------------------------------------------
st.header("5. Stages that left the list before their announced finish")
st.markdown(
    "These stages disappeared from the list although their announced finish date was "
    "still in the future. **This is not proof that something went wrong:** the work may "
    "have finished early, a new stage may have replaced the old one, or the entry may "
    "have been removed."
)
project_status = measures[["measure_id", "still_in_feed"]].rename(
    columns={"still_in_feed": "project_listed"}
)
left_early = phases[
    (~phases["still_in_feed"]) & (phases["announced_end_latest"] > last_snapshot)
].merge(project_status, on="measure_id", how="left")
left_early["days_early"] = (left_early["announced_end_latest"] - left_early["last_seen"]).dt.days
only_project_gone = st.checkbox("Only show stages whose whole project also left the list")
if only_project_gone:
    left_early = left_early[~left_early["project_listed"].fillna(False).astype(bool)]

st.caption(f"{len(left_early)} stages.")
left_early = left_early.assign(
    **{
        "Last on the list": left_early["last_seen"].map(lambda x: fmt(x, True)),
        "Announced finish": left_early["announced_end_latest"].map(lambda x: fmt(x, True)),
        "Project still listed": left_early["project_listed"].map({True: "Yes", False: "No"}),
    }
)
st.dataframe(
    left_early.sort_values("days_early", ascending=False)[
        [
            "road_id",
            "measure_id",
            "Last on the list",
            "Announced finish",
            "days_early",
            "Project still listed",
        ]
    ].rename(
        columns={
            "road_id": "Motorway",
            "measure_id": "Project ID",
            "days_early": "Days before announced finish",
        }
    ),
    use_container_width=True,
    hide_index=True,
)

# --- 6. Reliability ----------------------------------------------------------
st.header("6. How complete and reliable is this data?")
with st.expander("Show details (for the technically curious)", expanded=False):
    st.markdown(
        "**Completeness.** Copies of the list are saved automatically, but sometimes the "
        "computer or the scheduler is not running. Days with fewer copies are gaps, and "
        "gaps limit what we can claim."
    )
    per_day = (
        snapshots.assign(day=snapshots["snapshot_ts"].dt.date)
        .groupby("day")
        .size()
        .rename("copies")
        .reset_index()
    )
    bar = px.bar(
        per_day,
        x="day",
        y="copies",
        labels={"day": "Day", "copies": "Copies of the list saved"},
    )
    st.plotly_chart(bar, use_container_width=True)

    st.markdown(
        "**Automatic checks.** Each time new data arrives, these checks test whether the "
        'data makes sense. "Problem" means some rows break the rule, and the numbers above '
        "may be affected."
    )
    quality = load_optional("quality_checks")
    if quality is None:
        st.info("The check results have not been prepared yet.")
    else:
        quality = to_local(quality, ["checked_at"])
        table = pd.DataFrame(
            {
                "Result": quality["violations"].map(lambda v: "OK" if v == 0 else "Problem"),
                "What is tested": quality["check_name"].map(lambda n: CHECK_EXPLANATIONS.get(n, n)),
                "Rows affected": quality["violations"],
            }
        )
        st.dataframe(table, use_container_width=True, hide_index=True)
        st.caption(f"Last check: {fmt(quality['checked_at'].max(), True)} (German time).")

    st.markdown(
        "**Limits.**\n"
        "- A stage leaving the list does not prove the work is finished.\n"
        "- We compare only the first and the newest announced finish date of a project.\n"
        "- The watching period is short, so these are early indications, not statistics."
    )

st.divider()
st.caption(
    "Data: Die Autobahn GmbH des Bundes (Autobahn App API). Copies of the list are saved "
    "and analyzed by this project."
)

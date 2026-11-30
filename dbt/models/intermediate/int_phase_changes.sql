select
    identifier,
    measure_id,
    snapshot_ts,
    phase_end_utc,
    lag(phase_end_utc) over w as prev_phase_end,
    project_end,
    lag(project_end)   over w as prev_project_end,
    future,
    lag(future)        over w as prev_future
from {{ ref('stg_roadworks_snapshot') }}
window w as (partition by identifier order by snapshot_ts)
with per_snapshot as (
    select measure_id, snapshot_ts,
           max(project_end) as project_end,
           count(distinct identifier) as n_phases
    from {{ ref('stg_roadworks_snapshot') }}
    group by measure_id, snapshot_ts
)

select
    measure_id,
    min(snapshot_ts)                              as first_seen,
    max(snapshot_ts)                              as last_seen,
    max(n_phases)                                 as max_phases,
    arg_min(project_end, snapshot_ts)             as project_end_first,
    arg_max(project_end, snapshot_ts)             as project_end_latest,
    date_diff('day', arg_min(project_end, snapshot_ts),
                     arg_max(project_end, snapshot_ts)) as project_end_shift_days,
    max(snapshot_ts) = (select max(snapshot_ts) from {{ ref('stg_roadworks_snapshot') }})
                                                  as still_in_feed
from per_snapshot
group by measure_id
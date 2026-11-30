with tracked as (
    select
        *,
        lag(phase_end_utc) over w as prev_phase_end,
        lag(project_end)   over w as prev_project_end,
        lag(future)        over w as prev_future,
        row_number()       over w as rn
    from {{ ref('stg_roadworks_snapshot') }}
    window w as (partition by identifier order by snapshot_ts)
),

flagged as (
    select
        *,
        case
            when rn = 1
              or phase_end_utc is distinct from prev_phase_end
              or project_end   is distinct from prev_project_end
              or future        is distinct from prev_future
            then 1 else 0
        end as is_new_version
    from tracked
),

numbered as (
    select
        *,
        sum(is_new_version) over (partition by identifier order by snapshot_ts) as version_no
    from flagged
)

select
    identifier,
    version_no,
    any_value(measure_id)   as measure_id,
    any_value(road_id)      as road_id,
    min(snapshot_ts)        as valid_from,
    max(snapshot_ts)        as valid_to,
    any_value(phase_end_utc) as phase_end_utc,
    any_value(project_end)  as project_end,
    any_value(future)       as future,
    count(*)                as n_snapshots
from numbered
group by identifier, version_no
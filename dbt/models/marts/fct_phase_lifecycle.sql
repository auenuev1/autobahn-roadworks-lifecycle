with versions as (
    select * from {{ ref('int_phase_versions') }}
),

latest_snapshot as (
    select max(snapshot_ts) as ts from {{ ref('stg_roadworks_snapshot') }}
)

select
    identifier,
    any_value(measure_id)                      as measure_id,
    any_value(road_id)                         as road_id,
    min(valid_from)                            as first_seen,
    max(valid_to)                              as last_seen,
    count(*) - 1                               as n_end_date_changes,
    arg_min(phase_end_utc, valid_from)         as announced_end_first,
    arg_max(phase_end_utc, valid_from)         as announced_end_latest,
    date_diff('day', arg_min(phase_end_utc, valid_from),
                     arg_max(phase_end_utc, valid_from)) as end_shift_days,
    max(valid_to) = (select ts from latest_snapshot)     as still_in_feed
from versions
group by identifier
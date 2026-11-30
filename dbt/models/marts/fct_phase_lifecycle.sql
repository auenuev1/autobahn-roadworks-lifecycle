with versions as (
    select * from {{ ref('int_phase_versions') }}
),

latest_snapshot as (
    select max(snapshot_ts) as ts from {{ ref('stg_roadworks_snapshot') }}
),

changes as (
    select
        identifier,
        count(*) filter (
            where prev_phase_end is not null
              and phase_end_utc is distinct from prev_phase_end
        ) as n_phase_end_changes,
        count(*) filter (where prev_future and not future) as n_activations
    from {{ ref('int_phase_changes') }}
    group by identifier
),

lifecycle as (
    select
        identifier,
        any_value(measure_id)                        as measure_id,
        any_value(road_id)                           as road_id,
        min(valid_from)                              as first_seen,
        max(valid_to)                                as last_seen,
        arg_min(phase_end_utc, valid_from)           as announced_end_first,
        arg_max(phase_end_utc, valid_from)           as announced_end_latest,
        date_diff('day', arg_min(phase_end_utc, valid_from),
                         arg_max(phase_end_utc, valid_from)) as end_shift_days,
        max(valid_to) = (select ts from latest_snapshot)     as still_in_feed
    from versions
    group by identifier
)

select
    l.*,
    c.n_phase_end_changes,
    c.n_activations
from lifecycle l
left join changes c using (identifier)
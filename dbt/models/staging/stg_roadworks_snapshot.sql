-- One row per (snapshot, identifier); keep long-term roadworks only.
select *
from {{ source('silver', 'silver_roadworks_snapshot') }}
where is_long_term
qualify row_number() over (partition by snapshot_ts, identifier order by road_id) = 1
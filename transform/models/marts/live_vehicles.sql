{{ config(materialized='view') }}
-- The latest snapshot of every feed (last 30 minutes): each running trip at its next stop.
with latest as (
    select feed_id, max(snapshot_ts) as snapshot_ts
    from {{ ref('stg_observations') }}
    where snapshot_ts >= now() - interval 30 minute
    group by feed_id
)
select e.city, e.feed_id, e.mode, e.route_id, e.route_name, e.route_color, e.trip_id, e.headsign,
       e.stop_id, e.stop_name, e.lat, e.lon, e.delay_s, e.predicted_ts, e.snapshot_ts
from {{ ref('int_observations_enriched') }} e
join latest l on l.feed_id = e.feed_id and l.snapshot_ts = e.snapshot_ts
where e.snapshot_ts >= now() - interval 30 minute      -- lets the filter reach the raw table
  and not e.is_cancelled and e.lat is not null
  and coalesce(e.delay_s, 0) between {{ var('valid_delay_min_s') }} and {{ var('valid_delay_max_s') }}

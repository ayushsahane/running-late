-- Typed, de-duplicated live observations with a service date and local time.
with src as (
    select * from {{ source('raw', 'trip_observations') }}
    where trip_id is not null
    {% if var('obs_since_days', none) is not none %}
      and snapshot_ts >= now() - interval '{{ var("obs_since_days") }} days'
    {% endif %}
),

dedup as (
    select *
    from src
    -- the same feed snapshot stored twice (e.g. two overlapping runs) counts once
    qualify row_number() over (
        partition by feed_id, trip_id, coalesce(start_date, ''), snapshot_ts order by fetched_at
    ) = 1
)

select
    d.city,
    d.feed_id,
    d.mode                                         as feed_mode,
    d.trip_id,
    d.route_id                                     as live_route_id,
    d.direction_id,
    d.vehicle_id,
    d.stop_id,
    d.stop_sequence,
    d.trip_status = 'CANCELED'                     as is_cancelled,
    d.snapshot_ts,
    d.predicted_ts,
    d.delay_s                                      as feed_delay_s,
    -- the trip's service day: from the feed when given, otherwise the local date
    -- (minus 3 h so trips just after midnight belong to the previous day)
    coalesce(
        try_strptime(d.start_date, '%Y%m%d')::date,
        ((d.snapshot_ts - interval 3 hour) at time zone c.timezone)::date
    )                                              as service_date,
    c.timezone
from dedup d
join {{ ref('cities') }} c on c.city = d.city

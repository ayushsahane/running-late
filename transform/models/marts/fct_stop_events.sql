{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='service_date',
    on_schema_change='append_new_columns'
) }}
-- One row per trip arriving at a stop, using the observation taken closest to the
-- arrival (the most accurate prediction). Rebuilds the last few service days each run.

with obs as (
    select * from {{ ref('int_observations_enriched') }}
    where not is_cancelled
      and stop_id is not null
      -- empty positioning runs (Sydney labels them "Non Revenue") aren't passenger services
      and coalesce(route_name, '') not ilike 'non revenue%'
    {% if is_incremental() %}
      and service_date >= (select max(service_date) from {{ this }}) - {{ var('reprocess_days') - 1 }}
    {% endif %}
),

best as (
    select *
    from obs
    qualify row_number() over (
        partition by city, feed_id, service_date, trip_id, stop_id, coalesce(stop_sequence, -1)
        order by abs(epoch(coalesce(predicted_ts, snapshot_ts)) - epoch(snapshot_ts)), snapshot_ts desc
    ) = 1
)

select
    city,
    feed_id,
    mode,
    route_id,
    route_name,
    route_long_name,
    route_color,
    trip_id,
    direction_id,
    headsign,
    stop_id,
    stop_sequence,
    stop_name,
    lat,
    lon,
    service_date,
    coalesce(predicted_ts, snapshot_ts)                                    as event_ts,
    hour(coalesce(predicted_ts, snapshot_ts) at time zone timezone)        as local_hour,
    isodow(coalesce(predicted_ts, snapshot_ts) at time zone timezone)      as local_isodow,
    case when isodow(coalesce(predicted_ts, snapshot_ts) at time zone timezone) <= 5 then 'weekday'
         when isodow(coalesce(predicted_ts, snapshot_ts) at time zone timezone) = 6 then 'saturday'
         else 'sunday' end                                                 as day_type,
    snapshot_ts                                                            as observed_at,
    delay_s,
    delay_source,
    delay_s between {{ var('valid_delay_min_s') }} and {{ var('valid_delay_max_s') }} as is_valid_delay,
    delay_s between -{{ var('on_time_early_s') }} and {{ var('on_time_late_s') }} - 1  as is_on_time,
    delay_s >= {{ var('on_time_late_s') }}                                 as is_late,
    delay_s < -{{ var('on_time_early_s') }}                                as is_early,
    trip_in_timetable,
    route_in_timetable
from best
where delay_s is not null

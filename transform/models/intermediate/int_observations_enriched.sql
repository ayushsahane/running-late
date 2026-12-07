-- Adds route/stop names and mode, and computes delay where the feed gives only a
-- predicted time (Adelaide): delay = predicted time - timetabled time.
with obs as (
    select * from {{ ref('stg_observations') }}
),

with_trip as (
    select
        o.*,
        -- route: from the timetable trip when it matches (Melbourne buses' live route ids
        -- don't match the timetable), otherwise the live route id (Sydney Metro's trip ids don't)
        coalesce(t.route_id, o.live_route_id)          as route_id,
        t.headsign,
        coalesce(o.direction_id, t.direction_id)       as trip_direction_id,
        t.trip_id is not null                          as trip_in_timetable
    from obs o
    left join {{ ref('stg_trips') }} t
           on t.city = o.city and t.trip_id = o.trip_id
),

with_schedule as (
    select
        w.*,
        st.arrival_s,
        st.departure_s,
        case when coalesce(st.arrival_s, st.departure_s) is not null
             then timezone(w.timezone, w.service_date::timestamp
                           + to_seconds(coalesce(st.arrival_s, st.departure_s)))
        end                                            as scheduled_ts
    from with_trip w
    left join {{ ref('stg_stop_times') }} st
           on st.city = w.city
          and st.trip_id = w.trip_id
          and st.stop_id = w.stop_id
          and (w.stop_sequence is null or st.stop_sequence = w.stop_sequence)
)

select
    s.city,
    s.feed_id,
    coalesce(r.route_mode, {{ feed_mode_label('s.feed_mode') }}, 'other') as mode,
    s.route_id,
    coalesce(r.route_short_name, r.route_long_name, s.route_id)          as route_name,
    r.route_long_name,
    r.route_color,
    s.trip_id,
    s.trip_direction_id                                                  as direction_id,
    s.headsign,
    s.trip_in_timetable,
    r.route_id is not null                                               as route_in_timetable,
    s.stop_id,
    s.stop_sequence,
    sp.stop_name,
    sp.lat,
    sp.lon,
    s.vehicle_id,
    s.is_cancelled,
    s.service_date,
    s.timezone,
    s.snapshot_ts,
    s.predicted_ts,
    s.scheduled_ts,
    case
        when s.feed_delay_s is not null then s.feed_delay_s
        when s.predicted_ts is not null and s.scheduled_ts is not null
            then cast(epoch(s.predicted_ts) - epoch(s.scheduled_ts) as integer)
    end                                                                  as delay_s,
    case
        when s.feed_delay_s is not null then 'feed'
        when s.predicted_ts is not null and s.scheduled_ts is not null then 'timetable'
        else 'none'
    end                                                                  as delay_source
from with_schedule s
left join {{ ref('stg_routes') }} r on r.city = s.city and r.route_id = s.route_id
left join {{ ref('stg_stops') }}  sp on sp.city = s.city and sp.stop_id = s.stop_id

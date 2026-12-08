{{ config(materialized='table', schema='intermediate') }}
-- Adelaide timetable trips with their stopping pattern (the ordered list of stops) and
-- first departure time. Trips that stop at the same stops in the same order share a pattern.
with st as (
    select trip_id, stop_id, stop_sequence,
           coalesce(departure_s, arrival_s) as dep_s
    from {{ ref('stg_stop_times') }}
    where city = 'adelaide'
),

trip_seq as (
    select trip_id,
           string_agg(stop_id, '>' order by stop_sequence) as stop_list,
           min_by(dep_s, stop_sequence)                    as start_s,
           count(*)                                        as n_stops
    from st
    group by trip_id
)

select
    t.trip_id,
    tr.route_id,
    tr.service_id,
    tr.direction_id,
    tr.headsign,
    md5(tr.route_id || '|' || t.stop_list) as pattern_id,
    t.start_s,
    t.n_stops
from trip_seq t
join {{ ref('stg_trips') }} tr on tr.city = 'adelaide' and tr.trip_id = t.trip_id
where t.start_s is not null and t.n_stops >= 2

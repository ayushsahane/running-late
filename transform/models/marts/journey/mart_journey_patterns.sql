-- One row per stopping pattern: which route, which direction, how often it runs.
select
    t.pattern_id,
    t.route_id,
    coalesce(r.route_short_name, r.route_long_name, t.route_id) as route_name,
    r.route_long_name,
    coalesce(r.route_mode, 'bus')         as mode,
    r.route_color,
    any_value(t.direction_id)             as direction_id,
    mode(t.headsign)                      as headsign,
    any_value(t.n_stops)                  as n_stops,
    count(*)                              as timetable_trips
from {{ ref('int_journey_trips') }} t
left join {{ ref('stg_routes') }} r on r.city = 'adelaide' and r.route_id = t.route_id
group by t.pattern_id, t.route_id, r.route_short_name, r.route_long_name, r.route_mode, r.route_color

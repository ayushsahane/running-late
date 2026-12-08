-- Adelaide stops that have timetabled services, with the routes that call there (for search).
with served as (
    select distinct ps.stop_id, p.route_name
    from {{ ref('mart_journey_pattern_stops') }} ps
    join {{ ref('mart_journey_patterns') }} p using (pattern_id)
)

select
    s.stop_id,
    s.stop_code,
    s.stop_name,
    s.lat,
    s.lon,
    string_agg(distinct sv.route_name, ', ' order by sv.route_name) as routes,
    count(distinct sv.route_name)                                    as n_routes
from {{ ref('stg_stops') }} s
join served sv using (stop_id)
where s.city = 'adelaide' and s.lat is not null
group by s.stop_id, s.stop_code, s.stop_name, s.lat, s.lon

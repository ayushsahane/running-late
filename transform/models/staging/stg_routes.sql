select
    city,
    route_id,
    nullif(trim(route_short_name), '')            as route_short_name,
    nullif(trim(route_long_name), '')             as route_long_name,
    try_cast(route_type as integer)               as route_type,
    {{ route_type_to_mode('try_cast(route_type as integer)') }} as route_mode,
    nullif(trim(route_color), '')                 as route_color
from {{ source('raw', 'gtfs_routes') }}
where route_id is not null
-- Sydney's timetable comes from several zips; keep one row per route
qualify row_number() over (partition by city, route_id order by source) = 1

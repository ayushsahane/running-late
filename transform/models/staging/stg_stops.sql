select
    city,
    stop_id,
    nullif(trim(stop_code), '')                   as stop_code,
    trim(stop_name)                               as stop_name,
    try_cast(stop_lat as double)                  as lat,
    try_cast(stop_lon as double)                  as lon,
    nullif(trim(parent_station), '')              as parent_station
from {{ source('raw', 'gtfs_stops') }}
where stop_id is not null
qualify row_number() over (partition by city, stop_id order by source) = 1

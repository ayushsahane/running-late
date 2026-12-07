select
    city,
    trip_id,
    route_id,
    service_id,
    nullif(trim(trip_headsign), '')               as headsign,
    try_cast(direction_id as integer)             as direction_id
from {{ source('raw', 'gtfs_trips') }}
where trip_id is not null
qualify row_number() over (partition by city, trip_id order by source) = 1

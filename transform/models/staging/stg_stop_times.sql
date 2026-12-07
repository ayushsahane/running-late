-- Scheduled times as seconds after the service day's midnight (only Adelaide is loaded).
select
    city,
    trip_id,
    stop_id,
    try_cast(stop_sequence as integer)            as stop_sequence,
    {{ gtfs_seconds('arrival_time') }}            as arrival_s,
    {{ gtfs_seconds('departure_time') }}          as departure_s
from {{ source('raw', 'gtfs_stop_times') }}
where trip_id is not null and stop_id is not null

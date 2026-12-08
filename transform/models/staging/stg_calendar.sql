-- Which weekdays each timetable service runs, and between which dates.
select
    city,
    service_id,
    trim(monday) = '1'    as monday,
    trim(tuesday) = '1'   as tuesday,
    trim(wednesday) = '1' as wednesday,
    trim(thursday) = '1'  as thursday,
    trim(friday) = '1'    as friday,
    trim(saturday) = '1'  as saturday,
    trim(sunday) = '1'    as sunday,
    try_strptime(trim(start_date), '%Y%m%d')::date as start_date,
    try_strptime(trim(end_date), '%Y%m%d')::date   as end_date
from {{ source('raw', 'gtfs_calendar') }}
where service_id is not null
qualify row_number() over (partition by city, service_id order by source) = 1

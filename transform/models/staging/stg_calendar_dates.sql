-- One-off changes to the calendar (1 = extra service that day, 2 = no service that day).
select distinct
    city,
    service_id,
    try_strptime(trim(date), '%Y%m%d')::date as service_date,
    try_cast(exception_type as integer)        as exception_type
from {{ source('raw', 'gtfs_calendar_dates') }}
where service_id is not null and date is not null

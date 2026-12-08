-- When each pattern's trips start, by day type, for services running in the next two weeks.
with dates as (
    select (current_date + cast(i as integer))::date as d
    from range(0, 14) as r(i)
),

regular as (
    select c.service_id, dates.d
    from {{ ref('stg_calendar') }} c
    join dates on dates.d between c.start_date and c.end_date
    where c.city = 'adelaide'
      and case isodow(dates.d)
            when 1 then c.monday when 2 then c.tuesday when 3 then c.wednesday
            when 4 then c.thursday when 5 then c.friday when 6 then c.saturday
            else c.sunday end
),

exceptions as (
    select service_id, service_date as d, exception_type
    from {{ ref('stg_calendar_dates') }}
    where city = 'adelaide' and service_date in (select d from dates)
),

active as (
    select r.service_id, r.d from regular r
    anti join (select * from exceptions where exception_type = 2) x
        on x.service_id = r.service_id and x.d = r.d
    union
    select service_id, d from exceptions where exception_type = 1
),

service_day_types as (
    select distinct service_id,
           case when isodow(d) <= 5 then 'weekday' when isodow(d) = 6 then 'saturday' else 'sunday' end as day_type
    from active
)

select distinct t.pattern_id, s.day_type, t.start_s
from {{ ref('int_journey_trips') }} t
join service_day_types s using (service_id)

{{ config(severity='warn') }}
-- Warns if the Adelaide timetable has trips but none run in the next two weeks
-- (an out-of-date timetable: run the static workflow with "force").
select count(*) as trips
from {{ ref('int_journey_trips') }}
having count(*) > 0 and (select count(*) from {{ ref('mart_journey_departures') }}) = 0

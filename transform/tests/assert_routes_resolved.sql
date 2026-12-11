{{ config(severity='warn') }}
-- At least 95% of each feed's stop events must match a timetable route (else names are missing).
select feed_id, round(100.0 * avg(case when route_in_timetable then 1 else 0 end), 1) as matched_pct
from {{ ref('fct_stop_events') }}
where service_date >= current_date - 2
group by feed_id
having count(*) >= 200 and avg(case when route_in_timetable then 1 else 0 end) < 0.95

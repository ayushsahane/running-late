-- Adelaide delays come from the timetable: at least 90% of its observations must get one.
select round(100.0 * avg(case when delay_s is not null then 1 else 0 end), 1) as computed_pct
from {{ ref('int_observations_enriched') }}
where city = 'adelaide' and not is_cancelled and stop_id is not null
  and service_date >= current_date - 2
having count(*) >= 200 and avg(case when delay_s is not null then 1 else 0 end) < 0.9

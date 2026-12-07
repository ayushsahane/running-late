-- Data quality per feed per day (last 14 days): coverage, matching and suspect values.
select city, feed_id, service_date,
       count(*)                                                        as observations,
       round(100.0 * avg(case when delay_s is not null then 1 else 0 end), 1)  as delay_known_pct,
       round(100.0 * avg(case when trip_in_timetable then 1 else 0 end), 1)    as trip_match_pct,
       round(100.0 * avg(case when route_in_timetable then 1 else 0 end), 1)   as route_match_pct,
       count(*) filter (where delay_s not between {{ var('valid_delay_min_s') }} and {{ var('valid_delay_max_s') }}) as suspect_delays,
       count(*) filter (where is_cancelled)                            as cancelled_observations
from {{ ref('int_observations_enriched') }}
where service_date >= current_date - 14
group by all

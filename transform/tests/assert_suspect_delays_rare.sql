-- Fails if more than 2% of a feed's delays on a day are outside -30..+120 min (feed or logic error).
{{ config(severity='warn') }}
select feed_id, service_date, round(100.0 * avg(case when not is_valid_delay then 1 else 0 end), 2) as suspect_pct
from {{ ref('fct_stop_events') }}
group by all
having count(*) >= 200 and avg(case when not is_valid_delay then 1 else 0 end) > 0.02

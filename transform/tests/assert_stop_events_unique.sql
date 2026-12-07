-- Each trip arrives at each stop at most once per service day.
select city, feed_id, service_date, trip_id, stop_id, stop_sequence, count(*) as n
from {{ ref('fct_stop_events') }}
group by all
having count(*) > 1

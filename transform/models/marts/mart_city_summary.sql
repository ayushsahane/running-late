-- Headline numbers per city over the last 7 days, for every mode and for all modes together.
with ev as (
    select * from {{ ref('fct_stop_events') }}
    where is_valid_delay and service_date >= current_date - 7
)
select city, mode, {{ delay_metrics() }}, min(service_date) as since, max(event_ts) as latest_event
from ev group by city, mode
union all
select city, 'all' as mode, {{ delay_metrics() }}, min(service_date), max(event_ts)
from ev group by city

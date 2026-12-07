-- When is each route late? Punctuality by day type and hour over the report window.
select city, route_id, any_value(mode) as mode, any_value(route_name) as route_name,
       day_type, local_hour, {{ delay_metrics() }}
from {{ ref('fct_stop_events') }}
where is_valid_delay
  and service_date >= current_date - {{ var('report_window_days') }}
group by city, route_id, day_type, local_hour

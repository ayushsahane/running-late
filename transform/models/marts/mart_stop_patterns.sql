-- Adelaide only: punctuality per route at each stop by day type and hour (trip reliability).
select city, route_id, stop_id, any_value(stop_name) as stop_name, day_type, local_hour,
       {{ delay_metrics() }}
from {{ ref('fct_stop_events') }}
where is_valid_delay and city = 'adelaide'
  and service_date >= current_date - {{ var('report_window_days') }}
group by city, route_id, stop_id, day_type, local_hour

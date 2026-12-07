-- Punctuality by hour of day per city and mode over the report window.
select city, mode, day_type, local_hour, {{ delay_metrics() }}
from {{ ref('fct_stop_events') }}
where is_valid_delay
  and service_date >= current_date - {{ var('report_window_days') }}
group by all

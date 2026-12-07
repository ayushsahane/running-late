-- Valid stop events can't be more than 1 day in the future (timezone/service-date bug guard).
select * from {{ ref('fct_stop_events') }} where is_valid_delay and event_ts > now() + interval 1 day

{{ config(materialized='incremental', incremental_strategy='delete+insert', unique_key='service_date') }}
-- Punctuality per route per service day. Keeps full history (stop events are pruned).
with ev as (
    select * from {{ ref('fct_stop_events') }}
    where is_valid_delay
    {% if is_incremental() %}
      and service_date >= (select max(service_date) from {{ this }}) - {{ var('reprocess_days') - 1 }}
    {% endif %}
),
trips as (
    select city, route_id, service_date,
           count(*) filter (where seen_running)       as trips_seen,
           count(*) filter (where reported_cancelled) as trips_reported_cancelled
    from {{ ref('fct_trip_status') }}
    {% if is_incremental() %}
    where service_date >= (select max(service_date) from {{ this }}) - {{ var('reprocess_days') - 1 }}
    {% endif %}
    group by all
)
select
    ev.city, ev.route_id, ev.service_date,
    any_value(ev.mode) as mode, any_value(ev.route_name) as route_name,
    any_value(ev.route_long_name) as route_long_name, any_value(ev.route_color) as route_color,
    {{ delay_metrics() }},
    any_value(t.trips_seen) as trips_seen,
    any_value(t.trips_reported_cancelled) as trips_reported_cancelled
from ev
left join trips t on t.city = ev.city and t.route_id = ev.route_id and t.service_date = ev.service_date
group by ev.city, ev.route_id, ev.service_date

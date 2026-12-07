-- Route league table for the last 7 days. Routes need enough observations to be ranked.
with r as (
    select city, route_id, any_value(mode) as mode, any_value(route_name) as route_name,
           any_value(route_long_name) as route_long_name, any_value(route_color) as route_color,
           {{ delay_metrics() }}
    from {{ ref('fct_stop_events') }}
    where is_valid_delay and service_date >= current_date - 7
    group by city, route_id
)
select *,
       events >= 30                                                    as is_ranked,
       rank() over (partition by city, events >= 30 order by on_time_pct desc, median_delay_min) as city_rank
from r

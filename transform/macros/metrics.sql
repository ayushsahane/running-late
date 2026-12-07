{# Standard punctuality metrics over valid stop events. #}
{% macro delay_metrics() -%}
    count(*)                                                as events,
    round(avg(case when is_on_time then 1.0 else 0 end) * 100, 1) as on_time_pct,
    round(avg(case when is_late then 1.0 else 0 end) * 100, 1)    as late_pct,
    round(avg(case when is_early then 1.0 else 0 end) * 100, 1)   as early_pct,
    round(median(delay_s) / 60.0, 2)                        as median_delay_min,
    round(quantile_cont(delay_s, 0.9) / 60.0, 2)            as p90_delay_min,
    round(avg(delay_s) / 60.0, 2)                           as avg_delay_min
{%- endmacro %}

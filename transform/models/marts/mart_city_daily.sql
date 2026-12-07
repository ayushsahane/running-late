{{ config(materialized='incremental', incremental_strategy='delete+insert', unique_key='service_date') }}
-- Punctuality per city and mode per service day (full history).
select city, mode, service_date, {{ delay_metrics() }}
from {{ ref('fct_stop_events') }}
where is_valid_delay
{% if is_incremental() %}
  and service_date >= (select max(service_date) from {{ this }}) - {{ var('reprocess_days') - 1 }}
{% endif %}
group by all

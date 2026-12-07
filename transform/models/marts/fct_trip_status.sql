{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='service_date'
) }}
-- One row per trip per service day: was it seen running, and was it reported cancelled?
select
    city,
    feed_id,
    any_value(mode)                     as mode,
    any_value(route_id)                 as route_id,
    any_value(route_name)               as route_name,
    service_date,
    trip_id,
    bool_or(is_cancelled)               as reported_cancelled,
    bool_or(not is_cancelled)           as seen_running,
    min(snapshot_ts)                    as first_seen,
    max(snapshot_ts)                    as last_seen
from {{ ref('int_observations_enriched') }}
{% if is_incremental() %}
where service_date >= (select max(service_date) from {{ this }}) - {{ var('reprocess_days') - 1 }}
{% endif %}
group by city, feed_id, service_date, trip_id

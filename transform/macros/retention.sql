{#
  Keeps storage inside the free tier forever:
    dbt run-operation prune_old_data
  Raw observations and per-stop events are pruned; daily marts keep full history.
#}
{% macro prune_old_data() %}
    {% set raw_days = var('raw_retention_days') %}
    {% set fct_days = var('fct_retention_days') %}
    {% do run_query("delete from raw.trip_observations where snapshot_ts < now() - interval '" ~ raw_days ~ " days'") %}
    {% do run_query("delete from raw.ingest_runs where fetched_at < now() - interval '400 days'") %}
    {% if adapter.get_relation(database=target.database, schema='marts', identifier='fct_stop_events') %}
        {% do run_query("delete from marts.fct_stop_events where service_date < current_date - " ~ fct_days) %}
    {% endif %}
    {% do log("Pruned raw > " ~ raw_days ~ " days, stop events > " ~ fct_days ~ " days", info=True) %}
{% endmacro %}

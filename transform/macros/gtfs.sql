{# "25:10:00" -> 90600 seconds after the service day's midnight (GTFS times can exceed 24:00). #}
{% macro gtfs_seconds(col) -%}
    case when {{ col }} is null or trim({{ col }}) = '' then null
         else try_cast(split_part(trim({{ col }}), ':', 1) as integer) * 3600
            + try_cast(split_part(trim({{ col }}), ':', 2) as integer) * 60
            + try_cast(split_part(trim({{ col }}), ':', 3) as integer)
    end
{%- endmacro %}

{# GTFS route_type (basic + extended codes) -> a simple mode label. #}
{% macro route_type_to_mode(col) -%}
    case
        when {{ col }} in (0, 900) or {{ col }} between 900 and 999 then 'tram'
        when {{ col }} in (1, 401) or {{ col }} between 500 and 599 then 'metro'
        when {{ col }} in (2, 400) or {{ col }} between 100 and 199 then 'train'
        when {{ col }} = 3 or {{ col }} between 200 and 299 or {{ col }} between 700 and 799 then 'bus'
        when {{ col }} = 4 or {{ col }} between 1000 and 1299 then 'ferry'
        else null
    end
{%- endmacro %}

{# Feed-level mode names -> the same labels. #}
{% macro feed_mode_label(col) -%}
    case {{ col }} when 'lightrail' then 'tram' when 'mixed' then null else {{ col }} end
{%- endmacro %}

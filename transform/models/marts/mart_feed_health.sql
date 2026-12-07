-- Pipeline status per feed: freshness and reliability of the collector.
with runs as (select * from {{ ref('stg_ingest_runs') }}),
last24 as (
    select feed_id,
           count(*)                                   as fetches_24h,
           count(*) filter (where is_success)         as successes_24h,
           round(avg(latency_ms) filter (where is_success)) as avg_latency_ms_24h,
           round(avg(rows_written) filter (where is_success and not skipped_duplicate)) as avg_rows_24h
    from runs where fetched_at >= now() - interval 24 hour
    group by feed_id
),
latest as (
    select feed_id, city,
           max(fetched_at)                            as last_fetch,
           max(fetched_at) filter (where is_success)  as last_success,
           arg_max(error, fetched_at)                 as last_error,
           arg_max(http_status, fetched_at)           as last_http_status
    from runs group by feed_id, city
)
select l.city, l.feed_id, l.last_fetch, l.last_success, l.last_http_status,
       case when l.last_error is not null then l.last_error end as last_error,
       round(epoch(now() - l.last_success) / 60.0, 1)           as minutes_since_success,
       coalesce(a.fetches_24h, 0) as fetches_24h, coalesce(a.successes_24h, 0) as successes_24h,
       round(100.0 * coalesce(a.successes_24h, 0) / nullif(a.fetches_24h, 0), 1) as success_pct_24h,
       a.avg_latency_ms_24h, a.avg_rows_24h,
       case when l.last_success is null or now() - l.last_success > interval 3 hour then 'down'
            when now() - l.last_success > interval 40 minute
              or coalesce(a.successes_24h, 0) < 0.9 * coalesce(a.fetches_24h, 0) then 'degraded'
            else 'ok' end                                       as status,
       now()                                                    as checked_at
from latest l left join last24 a using (feed_id)

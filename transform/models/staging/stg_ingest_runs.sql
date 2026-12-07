select
    run_id, city, feed_id, fetched_at, feed_ts, http_status, n_bytes, latency_ms,
    entities, trip_updates, rows_written, skipped_duplicate, error,
    error is null                                 as is_success
from {{ source('raw', 'ingest_runs') }}

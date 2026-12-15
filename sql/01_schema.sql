CREATE DATABASE IF NOT EXISTS market;

CREATE TABLE IF NOT EXISTS market.events
(
    event_id UUID,
    event_time DateTime('UTC'),
    event_name LowCardinality(String),
    anonymous_id String,
    user_id Nullable(String),
    session_id UUID,
    device LowCardinality(String),
    search_id UUID,
    search_query String,
    results_count UInt16,
    product_id Nullable(String),
    category LowCardinality(String),
    brand LowCardinality(String),
    source LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(event_time)
ORDER BY (event_name, event_time, search_id, event_id);

-- Одна строка на поиск. Несколько просмотров не увеличивают конверсию.
CREATE VIEW IF NOT EXISTS market.search_funnel AS
SELECT
    s.search_id AS search_id,
    s.event_time AS search_time,
    s.anonymous_id AS anonymous_id,
    s.device AS device,
    s.category AS category,
    s.brand AS brand,
    max(if(v.event_name = 'product_viewed'
        AND v.source = 'search'
        AND v.anonymous_id = s.anonymous_id
        AND v.session_id = s.session_id
        AND v.event_time >= s.event_time
        AND v.event_time <= s.event_time + INTERVAL 30 MINUTE, 1, 0)) AS converted
FROM market.events AS s
LEFT JOIN market.events AS v ON s.search_id = v.search_id AND v.event_name = 'product_viewed'
WHERE s.event_name = 'search_performed'
GROUP BY s.search_id, s.event_time, s.anonymous_id, s.device, s.category, s.brand;

CREATE USER IF NOT EXISTS grafana_reader IDENTIFIED WITH sha256_password BY 'reader_local';
GRANT SELECT ON market.* TO grafana_reader;
ALTER USER grafana_reader SETTINGS readonly = 1, max_execution_time = 60 CHANGEABLE_IN_READONLY;

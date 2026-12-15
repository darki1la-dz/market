-- Конверсия в процентах по дате поиска (UTC).
SELECT
    toDate(search_time) AS day,
    count() AS searches,
    sum(converted) AS successful_searches,
    round(100.0 * sum(converted) / nullIf(count(), 0), 2) AS conversion_pct
FROM market.search_funnel
GROUP BY day
ORDER BY day;

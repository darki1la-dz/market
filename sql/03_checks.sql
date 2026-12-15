-- Каждый запрос возвращает число нарушений. Ожидается 0.
SELECT 'timestamps' AS check_name, count() AS violations
FROM market.events
WHERE event_time < toDateTime('2026-11-01 00:00:00', 'UTC')
   OR event_time >= toDateTime('2026-12-01 00:00:00', 'UTC')
   OR event_time > now();

SELECT 'required_fields' AS check_name, count() AS violations
FROM market.events
WHERE empty(anonymous_id) OR empty(device) OR empty(category) OR empty(brand)
   OR event_id = toUUID('00000000-0000-0000-0000-000000000000')
   OR session_id = toUUID('00000000-0000-0000-0000-000000000000')
   OR search_id = toUUID('00000000-0000-0000-0000-000000000000')
   OR event_name NOT IN ('search_performed', 'product_viewed')
   OR (event_name = 'search_performed' AND empty(search_query))
   OR (event_name = 'product_viewed' AND (product_id IS NULL OR product_id = ''));

SELECT 'duplicate_events' AS check_name, count() - uniqExact(event_id) AS violations
FROM market.events;

SELECT 'duplicate_searches' AS check_name, count() - uniqExact(search_id) AS violations
FROM market.events WHERE event_name = 'search_performed';

SELECT 'invalid_views' AS check_name, count() AS violations
FROM market.events AS v
LEFT JOIN market.events AS s ON v.search_id = s.search_id AND s.event_name = 'search_performed'
WHERE v.event_name = 'product_viewed'
  AND (s.event_name != 'search_performed' OR v.anonymous_id != s.anonymous_id
    OR v.session_id != s.session_id OR v.event_time < s.event_time
    OR v.event_time > s.event_time + INTERVAL 30 MINUTE
    OR s.results_count = 0 OR v.source != 'search');

SELECT 'funnel_size' AS check_name,
    abs((SELECT count() FROM market.search_funnel) -
        (SELECT count() FROM market.events WHERE event_name = 'search_performed')) AS violations;

SELECT 'conversion_bounds' AS check_name, count() AS violations
FROM market.search_funnel WHERE converted NOT IN (0, 1);

SELECT 'coverage' AS check_name,
    if(uniqExact(toDate(event_time)) >= 30 AND uniqExact(anonymous_id) > 1, 0, 1) AS violations
FROM market.events;

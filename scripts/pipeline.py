"""Генерация, проверка, загрузка и сверка SQL с исходным JSONL."""
import base64
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen
from uuid import UUID

from generate import ROOT, START, generate


def query(sql):
    auth = base64.b64encode((os.getenv('CLICKHOUSE_USER', 'student') + ':' +
                            os.getenv('CLICKHOUSE_PASSWORD', 'student_local')).encode()).decode()
    req = Request(os.getenv('CLICKHOUSE_URL', 'http://localhost:8123'),
                  data=sql.encode('utf-8'), headers={'Authorization': 'Basic ' + auth})
    with urlopen(req, timeout=60) as response:
        return response.read().decode('utf-8')


def sql_statements(path):
    # В учебных SQL нет точек с запятой внутри строк.
    text = '\n'.join(line for line in path.read_text(encoding='utf-8').splitlines()
                     if not line.lstrip().startswith('--'))
    return [s.strip() for s in text.split(';') if s.strip()]


def validate(events):
    seen = {}
    clean = []
    for e in events:
        for key in ('event_id', 'event_time', 'event_name', 'anonymous_id', 'session_id',
                    'device', 'search_id', 'search_query', 'category', 'brand', 'source'):
            if not e.get(key):
                raise ValueError(f'Отсутствует обязательное поле {key}')
        for key in ('event_id', 'session_id', 'search_id'):
            if UUID(e[key]).int == 0:
                raise ValueError(f'Пустой UUID: {key}')
        when = datetime.strptime(e['event_time'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
        if not START <= when < START + timedelta(days=30) or when > datetime.now(timezone.utc):
            raise ValueError('Некорректное время')
        if e['event_name'] not in ('search_performed', 'product_viewed'):
            raise ValueError('Неизвестное событие')
        if e['device'] not in ('mobile', 'desktop') or e['source'] != 'search':
            raise ValueError('Некорректный источник или устройство')
        if type(e.get('results_count')) is not int or not 0 <= e['results_count'] <= 65535:
            raise ValueError('Некорректное число результатов')
        if 'user_id' not in e or (e['user_id'] is not None and not e['user_id']):
            raise ValueError('Некорректный user_id')
        if e['event_name'] == 'product_viewed' and not e.get('product_id'):
            raise ValueError('У просмотра нет товара')
        if e['event_id'] in seen:
            if seen[e['event_id']] != e:
                raise ValueError('Разные события с одинаковым event_id')
            continue
        seen[e['event_id']] = e
        clean.append(e)
    return clean


def python_daily(events):
    # Считаем поиски и переходы по исходному файлу.
    searches = {}
    for e in events:
        if e['event_name'] == 'search_performed':
            if e['search_id'] in searches:
                raise ValueError('Повторный search_id')
            searches[e['search_id']] = e
    successful = set()
    for e in events:
        if e['event_name'] != 'product_viewed':
            continue
        s = searches.get(e['search_id'])
        if s is None:
            raise ValueError('Просмотр без поиска')
        delta = datetime.fromisoformat(e['event_time']) - datetime.fromisoformat(s['event_time'])
        if (s['anonymous_id'] != e['anonymous_id'] or s['session_id'] != e['session_id']
                or not timedelta(0) <= delta <= timedelta(minutes=30) or not s['results_count']):
            raise ValueError('Нарушена связь поиска и просмотра')
        successful.add(e['search_id'])
    daily = defaultdict(lambda: [0, 0])
    for search_id, e in searches.items():
        daily[e['event_time'][:10]][0] += 1
        daily[e['event_time'][:10]][1] += int(search_id in successful)
    return dict(sorted(daily.items()))


def check(events):
    for sql in sql_statements(ROOT / 'sql/03_checks.sql'):
        row = json.loads(query(sql + ' FORMAT JSONEachRow'))
        print(f"Проверка {row['check_name']}: {row['violations']}")
        if int(row['violations']) != 0:
            raise AssertionError(row)
    # Сравниваем число поисков и переходов за каждый день.
    sql = sql_statements(ROOT / 'sql/02_metric.sql')[0]
    rows = [json.loads(line) for line in query(sql + ' FORMAT JSONEachRow').splitlines()]
    expected = python_daily(events)
    actual = {r['day']: [int(r['searches']), int(r['successful_searches'])] for r in rows}
    if expected != actual:
        raise AssertionError('SQL не совпадает с исходными логами')
    if int(query('SELECT count() FROM market.events').strip()) != len(events):
        raise AssertionError('Количество загруженных строк не совпадает с файлом')
    for r in rows:
        rate = 100 * int(r['successful_searches']) / int(r['searches'])
        if abs(float(r['conversion_pct']) - rate) > 0.006:
            raise AssertionError('Неверный процент')
    periods = {}
    for title, start, end in [('Начало', 1, 10), ('Рост', 11, 17), ('Падение', 18, 22), ('Восстановление', 23, 30)]:
        selected = [r for r in rows if start <= int(r['day'][-2:]) <= end]
        total = sum(int(r['searches']) for r in selected)
        converted = sum(int(r['successful_searches']) for r in selected)
        periods[title] = dict(searches=total, successful_searches=converted,
                              conversion_pct=round(100 * converted / total, 2),
                              searches_per_day=round(total / len(selected), 1))
    summary = dict(events=len(events), users=len({e['anonymous_id'] for e in events}),
                   daily=rows, periods=periods)
    (ROOT / 'data/summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(periods, ensure_ascii=False, indent=2))
    print('Все проверки пройдены. SQL совпадает с исходными логами за 30 дней.')


def main():
    if '--check-only' in sys.argv:
        events = [json.loads(line) for line in (ROOT / 'data/events.jsonl').read_text(encoding='utf-8').splitlines()]
        events = validate(events)
    else:
        events = validate(generate())
        python_daily(events)
        for sql in sql_statements(ROOT / 'sql/01_schema.sql'):
            query(sql)
        # Учебный набор полностью заменяется при повторном запуске.
        query('TRUNCATE TABLE market.events')
        body = '\n'.join(json.dumps(e, ensure_ascii=False) for e in events)
        query('INSERT INTO market.events FORMAT JSONEachRow\n' + body)
    check(events)


if __name__ == '__main__':
    main()

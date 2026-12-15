"""Тестовые события поиска и просмотра товаров за ноябрь 2026 года."""
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
START = datetime(2026, 11, 1, tzinfo=timezone.utc)
BRANDS = ['Stone Island', 'C.P. Company', 'Balenciaga']
CATEGORIES = ['Футболки', 'Худи', 'Куртки']


def generate():
    rng = random.Random(42)
    uid = lambda: str(UUID(int=rng.getrandbits(128), version=4))
    # Одни пользователи заходят чаще, другие реже.
    users = [dict(anonymous_id=f'visitor_{i}',
                  user_id=f'user_{i}' if rng.random() < 0.6 else None,
                  device=rng.choices(['mobile', 'desktop'], [0.7, 0.3])[0],
                  activity=rng.uniform(0.06, 0.38),
                  interest=rng.uniform(-0.12, 0.12)) for i in range(600)]
    events = []
    for day in range(30):
        date = START + timedelta(days=day)
        weekend = 1.3 if date.weekday() >= 5 else 1.0
        # С 11 ноября растет аудитория, 18-22 ноября хуже работает поиск.
        available = 400 if day < 10 else 600
        for user in users[:available]:
            if rng.random() > user['activity'] * weekend:
                continue
            session = uid()
            base_time = date + timedelta(hours=rng.choices([10, 14, 18, 21], [1, 2, 4, 3])[0],
                                         minutes=rng.randrange(50))
            for attempt in range(rng.randint(1, 3)):
                search_time = base_time + timedelta(minutes=attempt * 6)
                brand = rng.choice(BRANDS)
                category = rng.choice(CATEGORIES)
                incident = 17 <= day <= 21
                results = 0 if rng.random() < (0.25 if incident else 0.07) else rng.randint(3, 60)
                common = dict(anonymous_id=user['anonymous_id'], user_id=user['user_id'],
                              session_id=session, device=user['device'], search_id=uid(),
                              search_query=f'{category} {brand}', results_count=results,
                              category=category, brand=brand, source='search')
                def event(name, when, product=None):
                    return dict(common, event_id=uid(), event_time=when.strftime('%Y-%m-%d %H:%M:%S'),
                                event_name=name, product_id=product)
                events.append(event('search_performed', search_time))
                probability = (0.32 if incident else 0.65) + user['interest']
                if user['device'] == 'mobile':
                    probability -= 0.05
                if results and rng.random() < probability:
                    # Один поиск может привести к нескольким просмотрам.
                    for view in range(rng.randint(1, 3)):
                        when = search_time + timedelta(seconds=20 + view * 50 + rng.randrange(25))
                        product = f'{BRANDS.index(brand)}_{CATEGORIES.index(category)}_{rng.randrange(80)}'
                        events.append(event('product_viewed', when, product))
    events.sort(key=lambda e: (e['event_time'], e['event_id']))
    path = ROOT / 'data/events.jsonl'
    path.parent.mkdir(exist_ok=True)
    path.write_text(''.join(json.dumps(e, ensure_ascii=False) + '\n' for e in events), encoding='utf-8')
    print(f'Создано событий: {len(events)}. Файл: {path}')
    return events


if __name__ == '__main__':
    generate()

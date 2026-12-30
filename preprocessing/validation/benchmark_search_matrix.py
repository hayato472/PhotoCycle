"""Offline before/after ranking snapshots and cache-cold vs warm wall times."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient
from src.main import app


def stable(value):
    if isinstance(value, dict):
        return {k: stable(v) for k, v in value.items() if not k.endswith('elapsed_ms')}
    if isinstance(value, list):
        return [stable(v) for v in value]
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--measure', action='store_true')
    parser.add_argument('--relief', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    base = dict(latitude=35.45, longitude=139.635, radius_m=2000, limit=50,
                body='sun', datetime_value='2026-12-29T16:00:00+09:00')
    cases = {
        'plain': {},
        'terrain': dict(include_terrain=True),
        'framed': dict(include_framing=True, framing_limit=3),
        'fast': dict(radius_m=1200, quality='fast'),
        'high': dict(radius_m=1600, quality='high', include_terrain=True),
        'moon': dict(body='moon', datetime_value='2026-12-29T22:00:00+09:00'),
        'morning': dict(datetime_value='2026-12-29T07:00:00+09:00', include_terrain=True),
        'moon_low': dict(body='moon', datetime_value='2026-12-12T18:30:00+09:00'),
    }
    with TestClient(app) as client:
        service = client.app.state.shooting_service
        if (client.app.state.dem_repository._relief is not None) != args.relief:
            raise RuntimeError('Unexpected relief state')
        with patch.object(service, 'weather', None):
            for name, changes in cases.items():
                if args.relief and not changes.get('include_terrain'):
                    continue
                query = base | changes
                measure = args.measure and name in ('plain', 'terrain')
                timings = []
                for i in range(13 if measure else 1):
                    if measure and i < 3:
                        service.clear_visibility_caches()
                        service.astronomy.clear_position_cache()
                    start = perf_counter()
                    response = client.post('/api/shooting/search', json=query)
                    timings.append(round(1000 * (perf_counter() - start), 3))
                    response.raise_for_status()
                    data = stable(response.json())
                    if i == 0:
                        expected = data
                        (args.output / f'{name}.json').write_text(
                            json.dumps([query, data], sort_keys=True, allow_nan=False))
                    elif data != expected:
                        raise RuntimeError(f'Unstable output for {name} on run {i}')
                print(name, data['eligible_count'], timings, flush=True)
                if measure:
                    warm = timings[3:]
                    print('cold median, warm mean/median/p95', median(timings[:3]),
                          mean(warm), median(warm), sorted(warm)[math.ceil(.95 * len(warm)) - 1])


if __name__ == '__main__':
    main()

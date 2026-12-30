"""Offline real-data search benchmark. Run from root with PYTHONPATH=backend."""
import json
import sys
from pathlib import Path
from time import perf_counter
from collections import Counter
from functools import wraps
from unittest.mock import patch
from contextlib import ExitStack

from fastapi.testclient import TestClient
from src.main import app


def timed(func, totals, calls, label=None):
    @wraps(func)
    def measure(*args, **kwargs):
        start = perf_counter()
        result = func(*args, **kwargs)
        totals[label or func.__name__] += 1000 * (perf_counter() - start)
        calls[label or func.__name__] += 1
        return result
    return measure


def main(path, include_terrain=False):
    totals, calls = Counter(), Counter()
    with TestClient(app) as client, ExitStack() as stack:
        service = client.app.state.shooting_service
        stack.enter_context(patch.object(service, 'weather', None))
        for name in ('_get_position','_get_positions_batch', '_get_origin', '_get_grid_azimuth',
                     '_get_composition', '_get_celestial_visibility', '_evaluate_pair'):
            stack.enter_context(patch.object(service, name, timed(getattr(service, name), totals, calls)))
        import src.service.shooting_search_service as module
        import src.algorithm.visibility.terrain_occlusion as terrain
        for owner, name in ((module, 'sample_disk'),
                            (service.candidates, 'search_nearby'),
                            (module, 'conservative_composition_mask'),
                            (terrain, 'apply_terrain'),
                            (module, 'apply_terrain'),
                            (module, 'calculate_shooting_score'),
                            (module, 'calculate_location_score'),
                            (module, 'calculate_weather_score'),
                            (service.celestial.ray_coverage, 'evaluate'),
                            (service.celestial_engine, 'evaluate_samples'),
                            (service.composite_engine, 'intersects_any')):
            stack.enter_context(patch.object(owner, name, timed(getattr(owner, name), totals, calls)))
        query = dict(latitude=35.45, longitude=139.635, radius_m=2000.0,
                     body='sun', datetime_value='2026-12-29T16:00:00+09:00', limit=50)
        if include_terrain:
            query['include_terrain'] = True
        response = client.post('/api/shooting/search', json=query)
        response.raise_for_status()
        data = response.json()
        print('ms', data['elapsed_ms'], 'eligible', data['eligible_count'])
        for name, ms in totals.most_common():
            print(name, calls[name], round(ms, 2))
        if not data['results'] or data['eligible_count'] != len(data['results']):
            raise RuntimeError('Expected a nonempty, complete ranking')
        snapshot = json.dumps([query, {k: v for k, v in data.items() if not k.endswith('elapsed_ms')}], sort_keys=True, allow_nan=False)
        if path.exists():
            if path.read_text() != snapshot:
                raise RuntimeError('Search result changed')
            print('Exact match')
        else:
            with path.open('x') as stream:
                stream.write(snapshot)
            print('Baseline saved', path)


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != '--include-terrain'):
        raise SystemExit('Usage: benchmark_search_stages.py SNAPSHOT [--include-terrain]')
    main(Path(sys.argv[1]), include_terrain=len(sys.argv) == 3)

"""Compare cold and warm offline searches against a saved full ranking."""
from datetime import timezone
from functools import lru_cache
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from src.main import app


def main(path):
    query, expected = json.loads(path.read_text())
    with TestClient(app) as client:
        service = client.app.state.shooting_service
        position = lru_cache(maxsize=1024)(service._get_position)
        original = service._get_celestial_visibility

        # Benchmark-only: repository data must remain unchanged during this run.
        @lru_cache(maxsize=1024)
        def visibility(candidate, xyz, pos, azimuth, quality, terrain_repository, search_only):
            return original(candidate, np.array(xyz), pos, azimuth, quality, terrain_repository=terrain_repository, search_only=search_only)

        def lookup(candidate, origin, pos, azimuth, quality, terrain_repository=None, search_only=False):
            return visibility(candidate, tuple(origin), pos, azimuth, quality, terrain_repository, search_only)

        def locate(candidate, body, dt):
            return position(candidate, body, dt.astimezone(timezone.utc))

        with (patch.object(service, 'weather', None),
              patch.object(service, '_get_position', locate),
              patch.object(service, '_get_celestial_visibility', lookup)):
            for label in ('cold', 'warm', 'warm2'):
                response = client.post('/api/shooting/search', json=query)
                response.raise_for_status()
                data = response.json()
                actual = {k: v for k, v in data.items() if not k.endswith('elapsed_ms')}
                if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
                    raise RuntimeError('Ranking or output changed')
                print(label, data['elapsed_ms'], 'ms exact', len(data['results']), flush=True)
            print(position.cache_info(), visibility.cache_info())


if __name__ == '__main__':
    main(Path(sys.argv[1]))

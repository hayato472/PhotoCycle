"""Replay top shooting API results with full framing, without changing ranking."""
from time import perf_counter

from fastapi.testclient import TestClient

from src.main import app
from src.algorithm.composition.framed_composition import evaluate_framed_composition
from src.algorithm.visibility.celestial_disk import CelestialDisk


def replay(service, row):
    candidate = service.candidates.get_candidate(row['candidate']['candidate_id'])
    landmark = service.landmarks.get_landmark(row['landmark']['landmark_id'])
    pos = row['position']
    grid = service.converter.true_to_grid_azimuth(
        candidate.latitude, candidate.longitude, pos['azimuth_deg'])
    disk = CelestialDisk(grid,
                         pos['altitude_deg'], pos['angular_diameter_deg'])
    result = evaluate_framed_composition(service._get_origin(candidate), landmark, disk)
    if not result.framing_verified:
        raise RuntimeError('Unverified framing')
    print(candidate.candidate_id, landmark.landmark_id, 'verified',
          'fixed', round(result.ranking_score, 6), 'framed', round(result.framed_score, 6),
          'ms', round(result.elapsed_ms, 2), flush=True)


def main():
    with TestClient(app) as client:
        service = client.app.state.shooting_service
        if not service or not service.is_ready:
            raise RuntimeError('Shooting service unavailable')
        service.weather = None  # Offline validation in this process only.
        query = dict(latitude=35.45, longitude=139.635, radius_m=2000.0,
                     body='sun', datetime_value='2026-12-29T16:00:00+09:00', limit=3)
        response = client.post('/api/shooting/search', json=query)
        response.raise_for_status()
        data = response.json()
        print('Candidates', data['candidate_count'], 'eligible', data['eligible_count'],
              'search ms', data['elapsed_ms'], flush=True)
        if not data['results']:
            raise RuntimeError('No eligible results')
        start = perf_counter()
        for row in data['results']:
            replay(service, row)
        print('PASS', len(data['results']), 'extra ms', round((perf_counter()-start)*1000, 2))


if __name__ == '__main__':
    main()

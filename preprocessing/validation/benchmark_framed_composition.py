"""Record and replay full framed-composition results on 11 x 12 real scenes.

Run from the repository root with PYTHONPATH=backend. The default captures
an immutable, resumable baseline. --compare NAME uses a separate store and
requires every non-timing field to match. --profile repeats the sixth scene
of each landmark with cProfile, separate from ordinary wall-clock timings.
"""

import argparse
import base64
from contextlib import ExitStack
import cProfile
from dataclasses import fields, is_dataclass
from enum import Enum
from functools import wraps
import math
from pathlib import Path
import pstats
from time import perf_counter_ns
from unittest.mock import patch
import warnings

from fastapi.testclient import TestClient
import numpy as np
from shapely.geometry.base import BaseGeometry
from shapely.strtree import STRtree

from src.main import app
import src.algorithm.composition.framed_composition as pipeline
from framing_validation_store import (
    ValidationStore, collect_source_hashes, get_environment, hash_array,
    hash_json, read_json, validate_case_id,
)
from real_framing_selection import select_reference_cases

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'data/visualization/framed_composition'
BASE = 'baseline_v1'
STAGES = (
    'ranking_preparation', 'ranking_evaluation', 'optimization',
    'framed_silhouette', 'framed_preparation', 'framed_evaluation', 'verification',
)
FUNCTIONS = (
    'prepare_composition_scene', 'evaluate_prepared_composition',
    'optimize_camera_framing', 'build_landmark_silhouette',
    'prepare_landmark_geometry', 'evaluate_prepared_composition',
    'verify_framed_composition',
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def encode(value):
    """Preserve exact coordinates, array layout metadata and geometry order."""
    if isinstance(value, Enum):
        return {'enum': type(value).__name__, 'name': value.name, 'value': value.value}
    if is_dataclass(value):
        return {f.name: encode(getattr(value, f.name))
                for f in fields(value) if f.name != 'elapsed_ms'}
    if isinstance(value, BaseGeometry):
        return {'wkb': base64.b64encode(value.wkb).decode('ascii')}
    if isinstance(value, STRtree):
        return {'tree_entries': [encode(g) for g in value.geometries]}
    if isinstance(value, np.ndarray):
        require(not value.dtype.hasobject, 'Unexpected object array')
        return {'dtype': value.dtype.str, 'shape': list(value.shape),
                'writeable': value.flags.writeable,
                'data': base64.b64encode(value.tobytes()).decode('ascii')}
    if isinstance(value, np.generic):
        return encode(value.item())
    if isinstance(value, (tuple, list)):
        return [encode(v) for v in value]
    if isinstance(value, dict):
        return {k: encode(v) for k, v in value.items()}
    if value is None or isinstance(value, (bool, int, str, float)):
        return value
    raise TypeError(f'Unsupported result type: {type(value)}')


def inputs(landmark, selected):
    c = selected.case
    return encode({
        'case_id': c.case_id, 'landmark_id': landmark.landmark_id,
        'condition_index': selected.condition_index,
        'requested_distance_m': selected.requested_distance_m,
        'distance_substituted': selected.distance_substituted,
        'distance_m': c.distance_m, 'observer_azimuth_deg': c.observer_azimuth_deg,
        'placement': c.placement, 'origin': c.origin.tolist(), 'disk': c.disk,
        'image_x': c.image_x, 'image_y': c.image_y, 'options': c.options,
    })


def mesh(landmark):
    return {'vertices': hash_array(landmark.vertices), 'faces': hash_array(landmark.faces),
            'bounds': [landmark.bounds_min.tolist(), landmark.bounds_max.tolist()],
            'source': landmark.geometry_source, 'verified': bool(landmark.geometry_verified)}


def sources():
    return collect_source_hashes(ROOT, [
        'backend/src', 'backend/requirements.txt', Path(__file__),
        *(Path(__file__).with_name(name + '.py') for name in (
            'real_framing_cases', 'real_framing_selection', 'framing_validation_store')),
    ])


def measure(landmark, case, profiler=None):
    times = {}
    saved = {}

    def wrap(name):
        original = getattr(pipeline, name)

        @wraps(original)
        def measured(*args, **kwargs):
            index = len(times)
            require(index < len(STAGES) and FUNCTIONS[index] == name,
                    f'Unexpected pipeline call {name} at {index}')
            stage = STAGES[index]
            start = perf_counter_ns()
            value = original(*args, **kwargs)
            times[stage] = (perf_counter_ns() - start) / 1e6
            if stage in ('ranking_preparation', 'framed_preparation'):
                saved[stage] = value
            return value

        return measured

    with ExitStack() as stack:
        for name in dict.fromkeys(FUNCTIONS):
            stack.enter_context(patch.object(pipeline, name, wrap(name)))
        stack.enter_context(warnings.catch_warnings())
        warnings.simplefilter('error', RuntimeWarning)
        if profiler is not None:
            stack.enter_context(profiler)
        start = perf_counter_ns()
        result = pipeline.evaluate_framed_composition(
            observer=case.origin, landmark=landmark, disk=case.disk, **case.options)
        total_ms = (perf_counter_ns() - start) / 1e6

    require(tuple(times) == STAGES, 'Missing evaluation stage')
    opt = result.framing_optimization
    check = result.verification
    require(result.landmark_id == case.landmark_id, 'Incorrect landmark')
    require(result.framing_verified and check.observer_origin_matched
            and check.landmark_containment.verified and check.celestial_containment.verified
            and not check.near_plane_clipped, 'Incomplete framing verification')
    require(not result.visibility_verified and not result.global_optimum_verified,
            'Unexpected verification claim')
    require(0 < opt.final_objective <= opt.initial_objective < math.inf,
            'Invalid optimization result')
    for ev in (result.ranking_evaluation, result.framed_evaluation):
        require(ev.celestial_projection.boundary.shape == (2048, 2), 'Boundary size')
        require(0 <= ev.score.score <= 1, 'Score out of range')
    saved['result'] = result
    saved['scores'] = [result.ranking_score, result.framed_score, result.score_difference]
    saved['type_changed'] = result.composition_type_changed
    return encode(saved), {'total': total_ms, **times}


def summarize(records):
    rows = [r['elapsed_ms'] for r in records.values()]
    metrics = {}
    for name in ('total', *STAGES):
        values = np.array([r[name] for r in rows])
        metrics[name] = dict(sum=float(values.sum()), mean=float(values.mean()),
                             median=float(np.median(values)), p95=float(np.percentile(values, 95)))
    return {
        'elapsed_ms': metrics,
        'changed_types': sum(r['snapshot']['type_changed'] for r in records.values()),
        'digest': hash_json({k: v['digest'] for k, v in records.items()}),
    }


def read_reference(manifest):
    store = ValidationStore(OUTPUT / BASE)
    require(store.summary_path.exists(), 'Complete the baseline first')
    with store.locked():
        prior = read_json(store.manifest_path)
        for key in ('conditions', 'meshes', 'environment', 'case_ids', 'validation'):
            require(prior[key] == manifest[key], f'Incompatible baseline: {key}')
        store.initialize(prior)
        summary = read_json(store.summary_path)
        records = store.load_all()
        require(set(records) == store.expected_case_ids and summary['passed']
                and summary['manifest_hash'] == store.manifest_hash, 'Invalid baseline')
        for name, record in records.items():
            require(record['passed'] and hash_json(record) == summary['record_hashes'][name]
                    and hash_json(record['snapshot']) == record['digest'], name)
        return records, hash_json(summary)


def compare(name, actual, expected):
    if hash_json(actual) != hash_json(expected):
        if isinstance(expected, dict) and isinstance(actual, dict) and actual.keys() == expected.keys():
            for key in expected:
                compare(f'{name}.{key}', actual[key], expected[key])
        if isinstance(expected, list) and isinstance(actual, list) and len(actual) == len(expected):
            for index, value in enumerate(expected):
                compare(f'{name}[{index}]', actual[index], value)
        raise RuntimeError(f'Exact comparison failed at {name}')


def profile(scenes, store):
    stats = cProfile.Profile()
    count = 0
    for landmark, selected in scenes:
        if selected.condition_index == 6:
            case = selected.case
            actual, _ = measure(landmark, case, stats)
            compare(case.case_id, actual, store.load_case(case.case_id)['snapshot'])
            count += 1
    require(count == 11, 'Missing profile scenes')
    stats.dump_stats(str(store.directory / 'stages.prof'))
    with (store.directory / 'profile.txt').open('w', encoding='utf-8') as report:
        table = pstats.Stats(stats, stream=report).strip_dirs()
        table.sort_stats('cumulative').print_stats(50)
        table.sort_stats('tottime').print_stats(50)
    print(f'Profile exact matches: {count}/11')


def benchmark(args, landmarks):
    scenes = [(landmark, item) for landmark in landmarks
              for item in select_reference_cases(landmark)]
    ids = [item.case.case_id for _, item in scenes]
    meshes = {obj.landmark_id: mesh(obj) for obj in landmarks}
    require(len(meshes) == 11 and len(scenes) == len(set(ids)) == 132, 'Unexpected cases')
    manifest = {
        'validation': 'framed_composition_v1', 'case_ids': ids,
        'conditions': [inputs(obj, item) for obj, item in scenes],
        'meshes': meshes, 'environment': get_environment(), 'sources': sources(),
    }
    reference = None
    if args.compare:
        validate_case_id(args.compare)
        require(args.compare != BASE, 'Use a separate comparison directory')
        reference, manifest['baseline_hash'] = read_reference(manifest)
    store = ValidationStore(OUTPUT / (args.compare or BASE))
    with store.locked():
        store.initialize(manifest)
        completed = store.load_all()
        print(store.directory, store.manifest_hash, flush=True)
        print('Already completed:', len(completed), flush=True)
        for name, record in completed.items():
            require(record['passed'] and hash_json(record['snapshot']) == record['digest'], name)
            if reference:
                compare(name, record['snapshot'], reference[name]['snapshot'])
        new = 0
        for i, (obj, item) in enumerate(scenes):
            case = item.case
            name = case.case_id
            if name in completed:
                continue
            if new == args.max_new_cases:
                break
            print(f'[{i+1}/132] {name}', end=' ', flush=True)
            snapshot, times = measure(obj, case)
            require(inputs(obj, item) == manifest['conditions'][i] and mesh(obj) == meshes[obj.landmark_id],
                    'Inputs changed during evaluation')
            if reference:
                compare(name, snapshot, reference[name]['snapshot'])
            store.save_case(name, {'case_id': name, 'passed': True, 'elapsed_ms': times,
                                   'snapshot': snapshot, 'digest': hash_json(snapshot)})
            new += 1
            print(f"OK {times['total']:.2f} ms", flush=True)
        require(sources() == manifest['sources'], 'Sources changed during benchmark')
        print('New:', new, 'Total:', len(completed) + new)
        if len(completed) + new != len(scenes):
            require(not store.summary_path.exists(), 'Unexpected partial summary')
            print('PARTIAL: run again to resume')
            return
        del completed
        records = store.load_all()
        summary = summarize(records)
        if store.summary_path.exists():
            old = read_json(store.summary_path)
            require(all(old[k] == v for k, v in summary.items()) and old['passed']
                    and old['manifest_hash'] == store.manifest_hash
                    and old['record_hashes'] == {k: hash_json(v) for k, v in records.items()},
                    'Saved summary differs from records')
        else:
            require(store.save_summary(summary)['passed'], 'Incomplete validation')
        print('Result digest:', summary['digest'])
        for stage, metrics in summary['elapsed_ms'].items():
            print(f"{stage:24} mean={metrics['mean']:.3f} ms  p95={metrics['p95']:.3f} ms")
        if reference:
            before = sum(r['elapsed_ms']['total'] for r in reference.values())
            print('Exact matches: 132/132, time ratio:', before / summary['elapsed_ms']['total']['sum'])
        if args.profile:
            profile(scenes, store)
        print('PASS: 132 framed compositions')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-new-cases', type=int)
    parser.add_argument('--compare', metavar='NAME')
    parser.add_argument('--profile', action='store_true')
    args = parser.parse_args()
    if args.max_new_cases is not None and args.max_new_cases < 0:
        parser.error('--max-new-cases must be non-negative')
    with TestClient(app) as client:
        service = client.app.state.shooting_service
        require(service is not None and service.is_ready, 'Shooting service unavailable')
        benchmark(args, service.landmarks.get_all())


if __name__ == '__main__':
    main()

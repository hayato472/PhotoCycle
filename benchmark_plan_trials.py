"""Offline shooting-plan experiments. Run from the project root, one process at a time."""
import argparse
from collections import Counter
from contextlib import ExitStack
from datetime import timedelta
from functools import lru_cache, wraps
import hashlib
import json
from pathlib import Path
import resource
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient
import validate_integrated_routing as data
from src.main import app
from src.dto.routing_dto import RouteView
from src.algorithm.routing import road_network as roads, routing_trees as trees
from src.service import routing_service as routes, shooting_search_service as search
from src.controller import shooting_controller as controller


def cases(now):
    sunset = now + timedelta(hours=19.5)
    shot = dict(body="sun", datetime_value=sunset.isoformat(), latitude=35.45,
                longitude=139.635, radius_m=2000, quality="fast", limit=20)
    base = dict(origin=dict(latitude=35.45, longitude=139.63),
                departure_at_utc=now.isoformat(), shooting=shot, max_locations=5)
    return {
        "regular": base,
        "short_slack": base | {"departure_at_utc": (sunset - timedelta(minutes=6)).isoformat()},
        "landmark": base | {"shooting": shot | {"landmark_ids": ["red_brick_warehouse_1"]}},
        "moon_dawn": base | {"shooting": shot | dict(body="moon", datetime_value="2026-12-31T07:00:00+09:00")},
        "north": base | {"origin": dict(latitude=35.454, longitude=139.63)},
        "noon": base | {"shooting": shot | dict(datetime_value="2026-12-31T12:00:00+09:00"),
                        "origin": dict(latitude=35.448, longitude=139.638)},
    }


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


class Diagnostic:
    """Instrument only a serial benchmark process. A zero-size LRU still calls the same function."""
    def __init__(self, mode, stack):
        self.trace = []
        self.alternative_capacity = 10 if mode == "T32F10" else 0
        self.sources = set()
        self.stats = Counter()
        for mod, name, size in [(routes, "segment", 0 if mode in ("B", "D") else 256),
                                (trees, "tree", 0 if mode in ("C", "D") else
                                 int(mode[1:].split("F")[0]) if mode.startswith("T") else 8)]:
            stack.enter_context(patch.object(mod, "lru_cache", self.factory(name, size)))
        for mod, name, label in [(trees, "dijkstra", "nearest"), (roads, "dijkstra", "fallback"),
                                 (roads.RoadNetwork, "_alternative_route", "local")]:
            stack.enter_context(patch.object(mod, name, self.counted(getattr(mod, name), label)))
        original = routes.RoutingService.search

        @wraps(original)
        def timed(service, *args, **kwargs):
            self.stats = Counter()
            start = perf_counter()
            result = original(service, *args, **kwargs)
            ms = (perf_counter() - start) * 1000
            self.trace.append(dict(destination=repr(kwargs["destination"]), ms=ms,
                                   best=digest(RouteView.model_validate(result.best_route).model_dump(
                                       mode="json") if result.best_route else None), **self.stats))
            return result

        stack.enter_context(patch.object(routes.RoutingService, "search", timed))

    def counted(self, fn, label):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            self.stats[label] += 1
            return fn(*args, **kwargs)
        return wrapper

    def factory(self, name, size):
        def decorate(fn):
            # Preserve the original controls when profiling the newer code.
            if name == "tree" and fn.__name__ == "alternative":
                return self.factory("alternative", self.alternative_capacity)(0)(fn)
            cached = lru_cache(maxsize=size)(fn)

            @wraps(fn)
            def probe(*key):
                before = cached.cache_info()
                start = perf_counter()
                try:
                    return cached(*key)
                finally:
                    elapsed = (perf_counter() - start) * 1000
                    after = cached.cache_info()
                    tag = name + ("_hit" if after.hits > before.hits else "_miss")
                    self.stats[tag] += 1
                    self.stats[tag + "_ms"] += elapsed
                    self.stats[name + "_size"] = after.currsize
                    if name == "tree":
                        self.sources.add(key)
                        self.stats["sources"] = len(self.sources)
            probe.cache_clear = cached.cache_clear
            probe.cache_info = cached.cache_info
            return probe
        return lambda maxsize: decorate


def run(args):
    print("backend", Path(routes.__file__).resolve(), flush=True)
    now = data.get_reference_time()
    inputs = cases(now)
    with ExitStack() as stack:
        env = data.BenchmarkEnvironment(data.load_payloads(), now)
        stack.callback(env.close)
        stack.enter_context(patch.object(search.ShootingSearchService, "_get_weather", lambda *_: None))
        diag = Diagnostic(args.cache, stack) if args.cache else None
        if args.mmr:
            from functools import partial
            from src.service.shooting_diversity import rerank
            fn = partial(rerank, quality_weight=args.mmr[0], scale_m=args.mmr[1])
            for mod in (search, controller):
                stack.enter_context(patch.object(mod, "rerank", fn))
        client = stack.enter_context(TestClient(app))
        app.state.bikeshare_service = env.service
        with args.output.open("x") as out:
            for i in range(args.warm + 1):
                for name in args.cases:
                    if diag:
                        diag.sources.clear()
                        diag.trace.clear()
                    start = perf_counter()
                    reply = client.post("/api/shooting/plan", json=inputs[name])
                    elapsed = (perf_counter() - start) * 1000
                    reply.raise_for_status()
                    body = reply.json()
                    record = dict(case=name, iteration=i, ms=elapsed, rss=resource.getrusage(
                        resource.RUSAGE_SELF).ru_maxrss, request=inputs[name], sha=digest(body),
                        cache=args.cache, mmr=args.mmr, routes=diag.trace if diag else None)
                    if not i:
                        record["response"] = body
                    print(json.dumps(record, allow_nan=False), file=out, flush=True)
                    print(args.output.name, name, i, round(elapsed, 1), record["rss"],
                          record["sha"][:10], len(body["results"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cases", nargs="+", default=["regular"])
    parser.add_argument("--cache", choices=["A", "B", "C", "D", "T16", "T32", "T32F10"])
    parser.add_argument("--mmr", nargs=2, type=float)
    parser.add_argument("--warm", type=int, default=5)
    run(parser.parse_args())

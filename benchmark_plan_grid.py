"""Replay actual eligible pools, including both selection passes; no routing."""
from itertools import combinations, product
from fastapi.encoders import jsonable_encoder
import json
import math
from pathlib import Path
from statistics import mean
import sys
from unittest.mock import patch

from benchmark_plan_trials import TestClient, app, cases, data, digest, search
from src.service.shooting_diversity import rerank


def metrics(rows, reference):
    scores = [r["score"]["total_score"] for r in rows]
    points = [(r["candidate"]["projected_east_m"], r["candidate"]["projected_north_m"]) for r in rows]
    distances = [math.dist(a, b) for a, b in combinations(points, 2)]
    def ids(items):
        return {(r["candidate"]["candidate_id"], r["landmark"]["landmark_id"]) for r in items}
    top = ids(reference)
    return dict(n=len(rows), avg=mean(scores) if scores else None, low=min(scores, default=None),
                retained=len(top & ids(rows)) / len(top) if top else None,
                nearest=min(distances, default=None), pair=mean(distances) if distances else None,
                landmarks=len({r["landmark"]["landmark_id"] for r in rows}),
                compositions=len({r["composition"]["composition_type"] for r in rows} - {None}))


def choose(pool, weight, scale):
    def select(items, k):
        return rerank(items, k, quality_weight=weight, scale_m=scale)
    selected = select(pool, 20)
    checked = set()
    planned = []
    for row in select(selected, len(selected)):
        c = row["candidate"]
        point = c["latitude"], c["longitude"]
        if point in checked or len(checked) < 5:
            checked.add(point)
            planned.append(row)
    return planned


def main(output):
    pool = []
    def capture(rows, limit):
        pool[:] = rows
        return rerank(rows, limit)
    with patch.object(search.ShootingSearchService, "_get_weather", lambda *_: None), \
            patch.object(search, "rerank", capture), TestClient(app) as client, output.open("x") as out:
        for name, body in cases(data.get_reference_time()).items():
            if name in ("short_slack", "north"):
                continue  # exact same search input as regular
            pool.clear()
            reply = client.post("/api/shooting/search", json=body["shooting"])
            reply.raise_for_status()
            assert reply.json()["eligible_count"] == len(pool)
            fingerprint = digest(jsonable_encoder(pool))
            top = choose(pool, 1, 50)
            print(name, len(pool), fingerprint, flush=True)
            for weight, scale in product((.8, .85, .9, .95, .98, 1.), (25, 50, 100, 200)):
                rows = choose(pool, weight, scale)
                record = dict(case=name, pool=fingerprint, eligible=len(pool), weight=weight,
                              scale=scale, **metrics(rows, top))
                print(json.dumps(record), file=out, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

"""Run from the PhotoCycle root with the backend Python on Linux."""
import hashlib
import importlib.util
import json
from pathlib import Path
import resource
import subprocess
import sys
import tempfile

ROOT = Path.cwd()
PERF = ROOT / "data/cache/routing/performance"
ROAD = "backend/src/algorithm/routing/road_network.py"
BASE = "0dd75628524a5450ebb815b2432d702ca7806aea"


def worker(mode, folder):
    sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "preprocessing/validation")]
    if mode == "before":
        source = subprocess.check_output(["git", "show", BASE + ":" + ROAD])
        path = folder / "before.py"
        path.write_bytes(source)
        name = "src.algorithm.routing.road_network"
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)

    import validate_integrated_routing as check
    road = sys.modules["src.algorithm.routing.road_network"]
    cls = road.RoadNetwork
    if hasattr(cls, "_csr_route") != (mode == "after"):
        raise RuntimeError("Unexpected road implementation: " + mode)

    counts = {}
    def count_calls(key, method):
        counts[key] = 0
        def wrapper(*args, **kwargs):
            counts[key] += 1
            return method(*args, **kwargs)
        return wrapper

    for key in ("route", "_alternative_route", "_csr_route"):
        if hasattr(cls, key):
            setattr(cls, key, count_calls(key, getattr(cls, key)))

    original = check.route_signature
    signatures = []
    def capture(route):
        signature = original(route)
        # Capture outside the timed search. Ignore insignificant duration noise.
        if route is None:
            signatures.append(None)
        else:
            segments = []
            for s in route.segments:
                points = [(p.latitude, p.longitude) for p in s.network_path]
                digest = hashlib.sha256(json.dumps(points).encode()).hexdigest()
                segments.append([s.mode.value, digest, round(s.network_distance_m, 6),
                                 round(s.origin_snap_distance_m, 6),
                                 round(s.destination_snap_distance_m, 6),
                                 s.snap_strategy, round(s.estimated_duration_seconds, 6)])
            signatures.append([route.mode.value, round(route.estimated_duration_seconds, 6),
                               str(signature[2]), str(signature[3]), segments])
        return signature

    check.route_signature = capture
    check.OUTPUT = folder / (mode + ".json")
    check.main()
    report = json.loads(check.OUTPUT.read_text())
    report.update(signatures=signatures, calls=counts,
                  peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    check.OUTPUT.write_text(json.dumps(report))


def compare(a, b):
    import numpy as np
    for report in (a, b):
        records = report["records"]
        if (len(records) != 40 or report["query_count"] != 20 or report["repeats"] != 2
                or len(report["signatures"]) != sum(1+r["bikeshare_route_count"] for r in records)
                or not report["calls"]["route"] or not report["route_validation_passed"]
                or not report["repeat_results_identical"]):
            raise ValueError("Incomplete run or incompatible validator")
    def stats(report):
        values = [r["elapsed_ms"] for r in report["records"][1:]]
        return dict(mean_ms=float(np.mean(values)), median_ms=float(np.median(values)),
                    p95_ms=float(np.percentile(values, 95)), cold_ms=report["cold_search_ms"],
                    load_ms=report["road_network_load_ms"], peak_rss_mib=report["peak_rss_mib"],
                    calls=report["calls"])
    def normalize(row):
        return {k: round(v, 6) if isinstance(v, float) else v
                for k, v in row.items() if k != "elapsed_ms"}
    changes = [i for i, (x, y) in enumerate(zip(a["records"], b["records"]))
               if normalize(x) != normalize(y)]
    left, right = stats(a), stats(b)
    same = (a["reference_time_utc"] == b["reference_time_utc"]
            and a["signatures"] == b["signatures"] and not changes)
    return dict(before=left, after=right, equivalent=same, changed_record_indices=changes,
                same_reference_time=a["reference_time_utc"] == b["reference_time_utc"],
                same_route_signatures=a["signatures"] == b["signatures"],
                csr_used=b["calls"]["_csr_route"] > 0,
                p95_change_percent=100*(right["p95_ms"]/left["p95_ms"]-1)
                if same and left["p95_ms"] else None)


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    if len(sys.argv) == 3 and sys.argv[1] in ("before", "after"):
        worker(sys.argv[1], Path(sys.argv[2]))
        return
    if not Path("preprocessing/validation/validate_integrated_routing.py").is_file():
        raise SystemExit("Run from PhotoCycle root with validate_integrated_routing.py present")
    PERF.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="csr-", dir=PERF))
    print("Reports:", folder, flush=True)
    for mode in ("before", "after"):
        subprocess.run([sys.executable, str(Path(__file__).resolve()), mode, str(folder)], check=True)
    result = compare(*(json.loads((folder / (m+".json")).read_text()) for m in ("before","after")))
    summary = json.dumps(result, indent=2)
    (folder / "comparison.json").write_text(summary)
    print(summary)
    if not result["equivalent"]:
        raise SystemExit("Results differ. Inspect reports before committing.")


if __name__ == "__main__":
    main()

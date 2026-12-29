import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import zipfile

from pathlib import Path
from time import perf_counter

from preprocessing.runtime.manifest import (
    ROOT_DIR,
    RUNTIME_FILES,
)

from preprocessing.runtime.verify_package import (
    verify_package,
)


SEARCH_REQUEST = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "datetime_value": "2026-12-29T16:00:00+09:00",
    "body": "sun",
    "radius_m": 2000,
    "quality": "standard",
    "limit": 5,
}


EXPECTED_CANDIDATE_COUNT = 6692

EXPECTED_LANDMARK_COUNT = 11


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def extract_package(package_path, destination):

    with zipfile.ZipFile(package_path, "r") as archive:

        for relative_path in RUNTIME_FILES:

            target = destination / relative_path

            target.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with (
                archive.open(relative_path) as source,
                target.open("xb") as output,
            ):

                while chunk := source.read(1024 * 1024):
                    output.write(chunk)

    return destination / "data"


def run_isolated_validation(data_dir):

    environment = os.environ.copy()

    environment["DATA_DIR"] = str(
        data_dir.resolve()
    )

    environment["PYTHONPATH"] = os.pathsep.join([
        str(ROOT_DIR),
        str(ROOT_DIR / "backend"),
    ])

    subprocess.run(
        [
            sys.executable,
            "-m",
            "preprocessing.runtime.verify_runtime",
            "--worker",
            str(data_dir),
        ],
        cwd=ROOT_DIR / "backend",
        env=environment,
        check=True,
    )


def run_worker(expected_data_dir):

    # Import backend modules only after DATA_DIR
    # has been configured in the new process.
    from fastapi.testclient import TestClient

    from src.config.settings import get_settings
    from src.main import app

    settings = get_settings()

    expected_data_dir = expected_data_dir.resolve()

    passed = []

    def success(test_id, message):

        passed.append(test_id)

        print(
            f"PASS [{test_id}]: {message}",
            flush=True,
        )

    def request(client, method, path, payload=None):

        started = perf_counter()

        if method == "GET":

            response = client.get(path)

        else:

            response = client.post(
                path,
                json=payload,
            )

        elapsed_ms = (
            perf_counter() - started
        ) * 1000

        require(
            response.status_code == 200,
            f"{path}: HTTP {response.status_code}\n"
            f"{response.text[:2000]}",
        )

        print(
            f"HTTP 200: {path}"
            f" ({elapsed_ms:.3f} ms)",
            flush=True,
        )

        return response.json()

    # R01: Verify isolated data directory.

    require(
        settings.resolved_data_dir == expected_data_dir,
        "Backend is using an unexpected data directory.",
    )

    require(
        expected_data_dir != (ROOT_DIR / "data").resolve(),
        "Original data directory must not be used.",
    )

    success(
        "R01",
        f"Isolated data directory: {expected_data_dir}",
    )

    # R02: Verify runtime file set.

    actual_files = {
        "data/" + path.relative_to(
            expected_data_dir
        ).as_posix()
        for path in expected_data_dir.rglob("*")
        if path.is_file()
    }

    require(
        actual_files == set(RUNTIME_FILES),
        "Isolated runtime file set mismatch.",
    )

    success(
        "R02",
        f"Exactly {len(actual_files)} runtime files.",
    )

    started = perf_counter()

    with TestClient(app) as client:

        startup_ms = (
            perf_counter() - started
        ) * 1000

        print(
            f"Backend startup: {startup_ms:.3f} ms",
            flush=True,
        )

        # R03: Health check.

        health = request(
            client,
            "GET",
            "/api/health",
        )

        require(
            health.get("status") == "ok",
            "Health check failed.",
        )

        success(
            "R03",
            "Health check succeeded.",
        )

        # R04: Candidate service readiness.

        candidate_status = request(
            client,
            "GET",
            "/api/candidates/status",
        )

        require(
            candidate_status.get("ready") is True,
            "Candidate service is not ready.",
        )

        require(
            candidate_status.get("candidate_count")
            == EXPECTED_CANDIDATE_COUNT,
            f"Candidate count mismatch: {candidate_status}",
        )

        success(
            "R04",
            f"{EXPECTED_CANDIDATE_COUNT} candidates ready.",
        )

        # R05: Nearby candidate search.

        nearby = request(
            client,
            "POST",
            "/api/candidates/nearby",
            {
                "latitude": 35.4549,
                "longitude": 139.6314,
                "radius_m": 1000,
                "limit": 3,
            },
        )

        nearby_rows = nearby.get("results")

        require(
            isinstance(nearby_rows, list)
            and len(nearby_rows) == 3
            and nearby.get("count") == 3,
            f"Unexpected nearby response: {nearby}",
        )

        for row in nearby_rows:

            candidate = row["candidate"]

            require(
                bool(candidate["candidate_id"]),
                "Missing candidate ID.",
            )

            require(
                -90 <= candidate["latitude"] <= 90,
                "Invalid candidate latitude.",
            )

            require(
                -180 <= candidate["longitude"] <= 180,
                "Invalid candidate longitude.",
            )

            require(
                0 <= row["distance_m"] <= 1000,
                "Candidate outside search radius.",
            )

        success(
            "R05",
            "Three nearby candidates retrieved.",
        )

        # R06: Celestial visibility service readiness.

        visibility_status = request(
            client,
            "GET",
            "/api/celestial-visibility/status",
        )

        require(
            visibility_status.get("ready") is True,
            "Celestial visibility service is not ready.",
        )

        success(
            "R06",
            "Celestial visibility service ready.",
        )

        # R07: Celestial visibility evaluation.

        visibility = request(
            client,
            "POST",
            "/api/celestial-visibility/check",
            {
                "latitude": 35.4549,
                "longitude": 139.6314,
                "height_m": 10.0,
                "height_reference": "orthometric",
                "datetime_value":
                    "2027-01-01T16:00:00+09:00",
                "body": "sun",
                "quality": "high",
            },
        )

        fraction_keys = (
            "visible_fraction",
            "blocked_fraction",
            "below_horizon_fraction",
            "unknown_fraction",
        )

        visibility_values = visibility

        if not all(
            key in visibility_values
            for key in fraction_keys
        ):

            visibility_values = visibility.get(
                "visibility",
                {},
            )

        fractions = [
            visibility_values[key]
            for key in fraction_keys
        ]

        require(
            all(
                0.0 <= value <= 1.0
                for value in fractions
            ),
            "Invalid visibility fraction.",
        )

        require(
            math.isclose(
                sum(fractions),
                1.0,
                abs_tol=1e-6,
            ),
            "Visibility fractions do not sum to one.",
        )

        success(
            "R07",
            f"Visibility fractions: {fractions}",
        )

        # R08: Shooting search service readiness.

        shooting_status = request(
            client,
            "GET",
            "/api/shooting/status",
        )

        require(
            shooting_status.get("ready") is True,
            "Shooting service is not ready.",
        )

        require(
            shooting_status.get("candidate_count")
            == EXPECTED_CANDIDATE_COUNT,
            "Shooting candidate count mismatch.",
        )

        require(
            shooting_status.get("landmark_count")
            == EXPECTED_LANDMARK_COUNT,
            "Shooting landmark count mismatch.",
        )

        success(
            "R08",
            "Shooting service ready.",
        )

        # R09: Landmark retrieval.

        landmarks = request(
            client,
            "GET",
            "/api/shooting/landmarks",
        )

        require(
            len(landmarks["landmarks"])
            == EXPECTED_LANDMARK_COUNT,
            "Landmark count mismatch.",
        )

        success(
            "R09",
            f"{EXPECTED_LANDMARK_COUNT} landmarks retrieved.",
        )

        shooting_service = app.state.shooting_service

        original_weather_service = (
            shooting_service.weather
        )

        # Disable external weather requests so that
        # runtime data can be tested independently.
        shooting_service.weather = None

        try:

            # R10: Normal shooting search.

            normal = request(
                client,
                "POST",
                "/api/shooting/search",
                SEARCH_REQUEST,
            )

            require(
                len(normal["results"]) == 5,
                "Normal search did not return five results.",
            )

            require(
                normal["eligible_count"] > 0,
                "No eligible shooting results.",
            )

            success(
                "R10",
                "Five normal shooting results retrieved.",
            )

            # R11: High-precision framing search.

            framed = request(
                client,
                "POST",
                "/api/shooting/search",
                {
                    **SEARCH_REQUEST,
                    "include_framing": True,
                    "framing_limit": 3,
                    "aspect_ratio": 4 / 3,
                    "margin_ratio": 0.1,
                },
            )

            summary = framed["framing_summary"]

            require(
                summary["attempted_count"] == 3,
                "Unexpected framing attempt count.",
            )

            require(
                summary["available_count"] == 3,
                "Framing generation failed.",
            )

            for row in framed["results"][:3]:

                require(
                    row["framing"]["status"] == "available",
                    "Framing is unavailable.",
                )

                require(
                    row["framing"]["framing_verified"] is True,
                    "Framing verification failed.",
                )

            success(
                "R11",
                "Three verified framing results.",
            )

            # R12: Ranking compatibility.

            def ranking(response):

                return [
                    (
                        row["candidate"]["candidate_id"],
                        row["landmark"]["landmark_id"],
                        row["score"]["total_score"],
                    )
                    for row in response["results"]
                ]

            require(
                ranking(normal) == ranking(framed),
                "Framing changed search ranking or scores.",
            )

            success(
                "R12",
                "Search ranking and scores unchanged.",
            )

            # R13: Individual shooting evaluation.

            first = normal["results"][0]

            evaluation = request(
                client,
                "POST",
                "/api/shooting/evaluate",
                {
                    "candidate_id":
                        first["candidate"]["candidate_id"],
                    "landmark_id":
                        first["landmark"]["landmark_id"],
                    "datetime_value":
                        SEARCH_REQUEST["datetime_value"],
                    "body": SEARCH_REQUEST["body"],
                    "quality": SEARCH_REQUEST["quality"],
                    "include_framing": True,
                },
            )

            require(
                evaluation["framing"]["status"] == "available",
                "Individual framing is unavailable.",
            )

            require(
                evaluation["framing"]["framing_verified"] is True,
                "Individual framing verification failed.",
            )

            success(
                "R13",
                "Individual shooting evaluation succeeded.",
            )

            print("\n=== Search Results ===")

            print(
                json.dumps(
                    ranking(normal),
                    ensure_ascii=False,
                    indent=2,
                )
            )

        finally:

            shooting_service.weather = (
                original_weather_service
            )

    print("\n=== Runtime Verification Summary ===")

    print(f"Passed: {len(passed)}/13")

    print(f"Startup: {startup_ms:.3f} ms")

    require(
        len(passed) == 13,
        "Not all runtime checks passed.",
    )

    print("PASS: Isolated runtime validation completed.")


def main():

    parser = argparse.ArgumentParser(
        description="Verify isolated PhotoCycle runtime."
    )

    parser.add_argument(
        "package",
        type=Path,
        nargs="?",
    )

    parser.add_argument(
        "--worker",
        type=Path,
        help=argparse.SUPPRESS,
    )

    args = parser.parse_args()

    if args.worker is not None:

        run_worker(args.worker)

        return

    if args.package is None:

        parser.error("A runtime package is required.")

    package_path = args.package.resolve()

    verify_package(package_path)

    with tempfile.TemporaryDirectory(
        prefix="photocycle-runtime-"
    ) as directory:

        destination = Path(directory)

        data_dir = extract_package(
            package_path,
            destination,
        )

        run_isolated_validation(data_dir)

    print("PASS: Temporary runtime directory removed.")


if __name__ == "__main__":
    main()

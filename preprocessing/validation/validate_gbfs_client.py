"""Validate GBFS normalization using saved provider snapshots."""

import json
import sys

from collections import Counter
from pathlib import Path
from time import perf_counter

import httpx


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from src.client.gbfs_client import GBFSClient
from src.model.bikeshare import BikeShareProvider


DATA_DIR = ROOT / "data/cache/bikeshare/raw"
OUTPUT_DIR = ROOT / "data/cache/bikeshare/validation"


def expected_count(value):
    if type(value) is int and value >= 0:
        return value
    return None


def expected_capacity(provider, record):
    capacity = expected_count(record.get("capacity"))

    if capacity is not None:
        return capacity

    if provider == BikeShareProvider.HELLO_CYCLING:
        value = record.get("vehicle_capacity")

        if (
            isinstance(value, str)
            and value.isascii()
            and value.isdecimal()
        ):
            try:
                return int(value)
            except ValueError:
                return None

    return None


def main():

    request_count = 0
    reports = []

    def handler(request):
        nonlocal request_count

        request_count += 1

        parts = request.url.path.split("/")
        provider = parts[-2]
        filename = parts[-1]

        return httpx.Response(
            200,
            content=(
                DATA_DIR / provider / filename
            ).read_bytes(),
            headers={
                "Content-Type": "application/json"
            },
        )

    transport = httpx.MockTransport(handler)

    with httpx.Client(transport=transport) as http_client:

        client = GBFSClient(client=http_client)

        for provider in BikeShareProvider:

            print(f"\n=== {provider.value} ===")

            directory = DATA_DIR / provider.value

            raw_information = json.loads(
                (directory / "station_information.json")
                .read_text(encoding="utf-8")
            )["data"]["stations"]

            raw_status = json.loads(
                (directory / "station_status.json")
                .read_text(encoding="utf-8")
            )["data"]["stations"]

            started = perf_counter()

            information = client.fetch_station_information(
                provider
            )

            information_ms = (
                perf_counter() - started
            ) * 1000

            started = perf_counter()

            status = client.fetch_station_status(provider)

            status_ms = (
                perf_counter() - started
            ) * 1000

            assert len(information.stations) == len(
                raw_information
            )

            assert len(status.stations) == len(
                raw_status
            )

            information_ids = {
                item.station_id
                for item in information.stations
            }

            status_ids = {
                item.station_id
                for item in status.stations
            }

            assert len(information_ids) == len(
                raw_information
            )

            assert len(status_ids) == len(raw_status)

            missing_capacity = 0
            missing_bikes = 0
            missing_docks = 0

            invalid_docks = Counter()

            for raw, normalized in zip(
                raw_information,
                information.stations,
                strict=True,
            ):

                assert normalized.provider == provider
                assert normalized.station_id == raw["station_id"]
                assert normalized.name == raw["name"]
                assert normalized.latitude == raw["lat"]
                assert normalized.longitude == raw["lon"]

                assert normalized.capacity == expected_capacity(
                    provider, raw
                ), normalized.station_key

                missing_capacity += (
                    normalized.capacity is None
                )

            for raw, normalized in zip(
                raw_status,
                status.stations,
                strict=True,
            ):

                assert normalized.provider == provider
                assert normalized.station_id == raw["station_id"]

                assert normalized.num_bikes_available == (
                    expected_count(
                        raw.get("num_bikes_available")
                    )
                ), normalized.station_key

                assert normalized.num_docks_available == (
                    expected_count(
                        raw.get("num_docks_available")
                    )
                ), normalized.station_key

                for field in (
                    "is_installed",
                    "is_renting",
                    "is_returning",
                ):
                    value = raw.get(field)

                    if type(value) is bool:
                        expected = value
                    elif type(value) is int and value in (0, 1):
                        expected = bool(value)
                    else:
                        expected = None

                    assert getattr(
                        normalized, field
                    ) is expected

                missing_bikes += (
                    normalized.num_bikes_available is None
                )

                missing_docks += (
                    normalized.num_docks_available is None
                )

                if normalized.num_docks_available is None:
                    invalid_docks[
                        repr(raw.get("num_docks_available"))
                    ] += 1

            report = {
                "provider": provider.value,
                "information_count": len(information.stations),
                "status_count": len(status.stations),
                "matched_ids": len(
                    information_ids & status_ids
                ),
                "information_only_ids": len(
                    information_ids - status_ids
                ),
                "status_only_ids": len(
                    status_ids - information_ids
                ),
                "missing_capacity": missing_capacity,
                "missing_bikes": missing_bikes,
                "missing_docks": missing_docks,
                "invalid_dock_values": dict(invalid_docks),
                "information_ms": information_ms,
                "status_ms": status_ms,
                "total_ms": information_ms + status_ms,
                "validation_passed": True,
            }

            reports.append(report)

            print(json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
            ))

    assert request_count == 4

    summary = {
        "providers": reports,
        "total_information": sum(
            item["information_count"] for item in reports
        ),
        "total_status": sum(
            item["status_count"] for item in reports
        ),
        "total_missing_docks": sum(
            item["missing_docks"] for item in reports
        ),
        "total_processing_ms": sum(
            item["total_ms"] for item in reports
        ),
        "mock_http_requests": request_count,
        "external_http_requests": 0,
        "all_checks_passed": True,
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    output = OUTPUT_DIR / "client_validation.json"

    output.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n=== SUMMARY ===")

    print(json.dumps(
        summary,
        ensure_ascii=False,
        indent=2,
    ))

    print("Saved:", output)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()

import math
import re

from datetime import datetime, timezone

import httpx

from src.model.bikeshare import (
    BikeShareProvider,
    FeedMetadata,
    GBFSFeed,
    StationInformation,
    StationStatus,
)


class GBFSProviderError(RuntimeError):
    """External GBFS communication failed."""


class GBFSValidationError(GBFSProviderError):
    """GBFS response validation failed."""


class GBFSClient:

    DEFAULT_BASE_URL = (
        "https://api-public.odpt.org/api/v4/gbfs"
    )

    SUPPORTED_VERSION = "2.3"

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout_seconds: float = 10.0,
        client: httpx.Client | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None

        self._client = (
            client
            if client is not None
            else httpx.Client(
                timeout=timeout_seconds,
                follow_redirects=False,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "PhotoCycle/0.1",
                },
            )
        )

    def close(self):
        if self._owns_client:
            self._client.close()

    @staticmethod
    def _optional_count(value) -> int | None:
        if type(value) is int and value >= 0:
            return value

        return None

    @staticmethod
    def _optional_bool(value) -> bool | None:
        if type(value) is bool:
            return value

        if type(value) is int and value in (0, 1):
            return bool(value)

        return None

    @staticmethod
    def _optional_timestamp(value) -> datetime | None:
        if type(value) is not int or value <= 0:
            return None

        try:
            return datetime.fromtimestamp(
                value,
                tz=timezone.utc,
            )
        except (ValueError, OverflowError, OSError):
            return None

    @staticmethod
    def _required_string(value, field: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise GBFSValidationError(
                f"Invalid {field}"
            )

        return value

    @staticmethod
    def _coordinate(
        value,
        field: str,
        minimum: float,
        maximum: float,
    ) -> float:

        if (
            type(value) not in (int, float)
            or not minimum <= value <= maximum
            or not math.isfinite(value)
        ):
            raise GBFSValidationError(
                f"Invalid {field}"
            )

        return float(value)

    @classmethod
    def _capacity(
        cls,
        provider: BikeShareProvider,
        record: dict,
    ) -> int | None:

        standard = cls._optional_count(
            record.get("capacity")
        )

        if standard is not None:
            return standard

        if provider == BikeShareProvider.HELLO_CYCLING:

            value = record.get("vehicle_capacity")

            if (
                isinstance(value, str)
                and re.fullmatch(r"[0-9]+", value)
            ):
                try:
                    return int(value)
                except ValueError:
                    return None

        return None

    def _fetch_feed(
        self,
        provider: BikeShareProvider,
        feed_name: str,
    ) -> tuple[FeedMetadata, list[dict]]:

        provider = BikeShareProvider(provider)

        url = (
            f"{self.base_url}/{provider.value}/"
            f"{feed_name}.json"
        )

        try:
            response = self._client.get(url)
            response.raise_for_status()

        except httpx.HTTPError as exc:
            raise GBFSProviderError(
                f"GBFS request failed: "
                f"{provider.value}/{feed_name}"
            ) from exc

        try:
            payload = response.json()

        except ValueError as exc:
            raise GBFSValidationError(
                "Invalid GBFS JSON"
            ) from exc

        fetched_at = datetime.now(timezone.utc)

        if not isinstance(payload, dict):
            raise GBFSValidationError(
                "Invalid GBFS root object"
            )

        version = payload.get("version")

        if version != self.SUPPORTED_VERSION:
            raise GBFSValidationError(
                "Unsupported GBFS version"
            )

        ttl = payload.get("ttl")

        if type(ttl) is not int or ttl < 0:
            raise GBFSValidationError(
                "Invalid GBFS TTL"
            )

        updated_at = self._optional_timestamp(
            payload.get("last_updated")
        )

        if updated_at is None:
            raise GBFSValidationError(
                "Invalid GBFS last_updated"
            )

        data = payload.get("data")

        if not isinstance(data, dict):
            raise GBFSValidationError(
                "Invalid GBFS data object"
            )

        stations = data.get("stations")

        if not isinstance(stations, list):
            raise GBFSValidationError(
                "Invalid GBFS stations array"
            )

        seen = set()

        for record in stations:

            if not isinstance(record, dict):
                raise GBFSValidationError(
                    "Invalid station record"
                )

            station_id = self._required_string(
                record.get("station_id"),
                "station_id",
            )

            if station_id in seen:
                raise GBFSValidationError(
                    "Duplicate station ID"
                )

            seen.add(station_id)

        metadata = FeedMetadata(
            provider=provider,
            version=version,
            ttl_seconds=ttl,
            fetched_at_utc=fetched_at,
            feed_updated_at_utc=updated_at,
        )

        return metadata, stations

    def fetch_station_information(
        self,
        provider: BikeShareProvider,
    ) -> GBFSFeed[StationInformation]:

        provider = BikeShareProvider(provider)

        metadata, records = self._fetch_feed(
            provider,
            "station_information",
        )

        stations = tuple(
            StationInformation(
                provider=provider,
                station_id=record["station_id"],
                name=self._required_string(
                    record.get("name"),
                    "name",
                ),
                latitude=self._coordinate(
                    record.get("lat"),
                    "latitude",
                    -90,
                    90,
                ),
                longitude=self._coordinate(
                    record.get("lon"),
                    "longitude",
                    -180,
                    180,
                ),
                capacity=self._capacity(
                    provider,
                    record,
                ),
            )
            for record in records
        )

        return GBFSFeed(
            metadata=metadata,
            stations=stations,
        )

    def fetch_station_status(
        self,
        provider: BikeShareProvider,
    ) -> GBFSFeed[StationStatus]:

        provider = BikeShareProvider(provider)

        metadata, records = self._fetch_feed(
            provider,
            "station_status",
        )

        timestamp_cache: dict[int, datetime | None] = {}

        def normalize_timestamp(value) -> datetime | None:

            if type(value) is not int or value <= 0:
                return None

            if value not in timestamp_cache:
                timestamp_cache[value] = (
                    self._optional_timestamp(value)
                )

            return timestamp_cache[value]

        stations = tuple(
            StationStatus(
                provider=provider,
                station_id=record["station_id"],
                num_bikes_available=self._optional_count(
                    record.get("num_bikes_available")
                ),
                num_docks_available=self._optional_count(
                    record.get("num_docks_available")
                ),
                is_installed=self._optional_bool(
                    record.get("is_installed")
                ),
                is_renting=self._optional_bool(
                    record.get("is_renting")
                ),
                is_returning=self._optional_bool(
                    record.get("is_returning")
                ),
                station_reported_at_utc=(
                    normalize_timestamp(
                        record.get("last_reported")
                    )
                ),
            )
            for record in records
        )

        return GBFSFeed(
            metadata=metadata,
            stations=stations,
        )

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import httpx
import pytest

from src.client.gbfs_client import (
    GBFSClient,
    GBFSProviderError,
    GBFSValidationError,
)
from src.model.bikeshare import (
    BikeShareProvider,
    StationInformation,
)


HELLO = BikeShareProvider.HELLO_CYCLING
DOCOMO = BikeShareProvider.DOCOMO

TIMESTAMP = 1798628400


def make_feed(records, **overrides):
    payload = {
        "version": "2.3",
        "ttl": 60,
        "last_updated": TIMESTAMP,
        "data": {"stations": records},
    }

    payload.update(overrides)
    return payload


def make_information(**overrides):
    record = {
        "station_id": "123",
        "name": "Test Station",
        "lat": 35.45,
        "lon": 139.63,
        "capacity": 10,
    }

    record.update(overrides)
    return record


def make_status(**overrides):
    record = {
        "station_id": "123",
        "num_bikes_available": 3,
        "num_docks_available": 7,
        "is_installed": True,
        "is_renting": True,
        "is_returning": True,
        "last_reported": TIMESTAMP,
    }

    record.update(overrides)
    return record


@pytest.fixture
def fetch():

    def run(
        payload,
        provider=HELLO,
        status=False,
        http_status=200,
    ):
        def handler(request):

            feed = (
                "station_status"
                if status
                else "station_information"
            )

            expected_url = (
                f"{GBFSClient.DEFAULT_BASE_URL}/"
                f"{provider.value}/{feed}.json"
            )

            assert request.method == "GET"
            assert str(request.url) == expected_url

            return httpx.Response(
                http_status,
                json=payload,
            )

        transport = httpx.MockTransport(handler)

        with httpx.Client(transport=transport) as http_client:

            client = GBFSClient(client=http_client)

            if status:
                return client.fetch_station_status(provider)

            return client.fetch_station_information(provider)

    return run


@pytest.mark.parametrize("provider", [HELLO, DOCOMO])
def test_valid_information(fetch, provider):

    feed = fetch(
        make_feed([make_information()]),
        provider=provider,
    )

    assert feed.metadata.provider == provider
    assert feed.metadata.version == "2.3"
    assert feed.metadata.ttl_seconds == 60

    assert feed.metadata.feed_updated_at_utc == (
        datetime.fromtimestamp(TIMESTAMP, tz=timezone.utc)
    )

    assert feed.metadata.fetched_at_utc.tzinfo == timezone.utc

    assert len(feed.stations) == 1

    station = feed.stations[0]

    assert station.station_id == "123"
    assert station.station_key == f"{provider.value}:123"
    assert station.name == "Test Station"
    assert station.latitude == 35.45
    assert station.longitude == 139.63
    assert station.capacity == 10


@pytest.mark.parametrize("provider", [HELLO, DOCOMO])
def test_valid_status(fetch, provider):

    feed = fetch(
        make_feed([make_status()]),
        provider=provider,
        status=True,
    )

    station = feed.stations[0]

    assert station.provider == provider
    assert station.station_key == f"{provider.value}:123"
    assert station.num_bikes_available == 3
    assert station.num_docks_available == 7

    assert station.is_installed is True
    assert station.is_renting is True
    assert station.is_returning is True

    assert station.station_reported_at_utc == (
        datetime.fromtimestamp(TIMESTAMP, tz=timezone.utc)
    )


@pytest.mark.parametrize(
    "value,expected",
    [
        ("12", 12),
        ("0", 0),
        ("0012", 12),
        ("-1", None),
        ("1.5", None),
        ("", None),
        ("abc", None),
        (None, None),
        (True, None),
        (12, None),
    ],
)
def test_hello_capacity(fetch, value, expected):

    record = make_information(
        capacity=None,
        vehicle_capacity=value,
    )

    result = fetch(make_feed([record]))

    assert result.stations[0].capacity == expected


def test_standard_capacity_has_priority(fetch):

    record = make_information(
        capacity=5,
        vehicle_capacity="12",
    )

    result = fetch(make_feed([record]))

    assert result.stations[0].capacity == 5


def test_docomo_does_not_use_hello_capacity(fetch):

    record = make_information(
        capacity=None,
        vehicle_capacity="12",
    )

    result = fetch(
        make_feed([record]),
        provider=DOCOMO,
    )

    assert result.stations[0].capacity is None


@pytest.mark.parametrize(
    "value,expected",
    [
        (0, 0),
        (1, 1),
        (100, 100),
        (-1, None),
        (-2, None),
        (None, None),
        ("3", None),
        (3.0, None),
        (True, None),
        (False, None),
    ],
)
def test_availability_counts(fetch, value, expected):

    result = fetch(
        make_feed([
            make_status(
                num_bikes_available=value,
                num_docks_available=value,
            )
        ]),
        status=True,
    )

    station = result.stations[0]

    assert station.num_bikes_available == expected
    assert station.num_docks_available == expected


def test_negative_docks_preserve_bikes(fetch):

    result = fetch(
        make_feed([
            make_status(
                num_bikes_available=6,
                num_docks_available=-2,
            )
        ]),
        status=True,
    )

    station = result.stations[0]

    assert station.num_bikes_available == 6
    assert station.num_docks_available is None


@pytest.mark.parametrize(
    "value,expected",
    [
        (True, True),
        (False, False),
        (1, True),
        (0, False),
        (2, None),
        (-1, None),
        ("true", None),
        ("1", None),
        (1.0, None),
        (None, None),
    ],
)
def test_status_flags(fetch, value, expected):

    result = fetch(
        make_feed([
            make_status(
                is_installed=value,
                is_renting=value,
                is_returning=value,
            )
        ]),
        status=True,
    )

    station = result.stations[0]

    assert station.is_installed is expected
    assert station.is_renting is expected
    assert station.is_returning is expected


@pytest.mark.parametrize(
    "value",
    [0, -1, None, True, "123", 123.5, 10**30],
)
def test_invalid_station_timestamp(fetch, value):

    result = fetch(
        make_feed([
            make_status(last_reported=value)
        ]),
        status=True,
    )

    assert result.stations[0].station_reported_at_utc is None


def test_missing_optional_information(fetch):

    record = make_information()
    del record["capacity"]

    result = fetch(make_feed([record]))

    assert result.stations[0].capacity is None


def test_missing_optional_status(fetch):

    result = fetch(
        make_feed([{"station_id": "123"}]),
        status=True,
    )

    station = result.stations[0]

    assert station.num_bikes_available is None
    assert station.num_docks_available is None
    assert station.is_installed is None
    assert station.is_renting is None
    assert station.is_returning is None
    assert station.station_reported_at_utc is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("station_id", None),
        ("station_id", ""),
        ("station_id", "   "),
        ("station_id", 123),
        ("name", None),
        ("name", ""),
        ("name", "   "),
        ("name", 123),
        ("lat", 90.001),
        ("lat", -90.001),
        ("lat", True),
        ("lat", "35.45"),
        ("lat", None),
        ("lon", 180.001),
        ("lon", -180.001),
        ("lon", False),
        ("lon", "139.63"),
        ("lon", None),
    ],
)
def test_invalid_required_information(fetch, field, value):

    record = make_information(**{field: value})

    with pytest.raises(GBFSValidationError):
        fetch(make_feed([record]))


@pytest.mark.parametrize(
    "latitude,longitude",
    [
        (-90, -180),
        (90, 180),
        (0, 0),
    ],
)
def test_coordinate_boundaries(fetch, latitude, longitude):

    result = fetch(
        make_feed([
            make_information(
                lat=latitude,
                lon=longitude,
            )
        ])
    )

    assert result.stations[0].latitude == latitude
    assert result.stations[0].longitude == longitude


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", "2.2"),
        ("version", "3.0"),
        ("version", None),
        ("ttl", -1),
        ("ttl", True),
        ("ttl", "60"),
        ("ttl", 60.0),
        ("ttl", None),
        ("last_updated", 0),
        ("last_updated", -1),
        ("last_updated", True),
        ("last_updated", "123"),
        ("last_updated", None),
        ("last_updated", 10**30),
        ("data", None),
        ("data", []),
        ("data", {}),
        ("data", {"stations": None}),
        ("data", {"stations": {}}),
        ("data", {"stations": [None]}),
    ],
)
def test_invalid_feed(fetch, field, value):

    payload = make_feed(
        [make_information()],
        **{field: value},
    )

    with pytest.raises(GBFSValidationError):
        fetch(payload)


@pytest.mark.parametrize("value", [None, [], "invalid", 123])
def test_invalid_root(fetch, value):

    with pytest.raises(GBFSValidationError):
        fetch(value)


def test_zero_ttl_is_valid(fetch):

    result = fetch(
        make_feed([make_information()], ttl=0)
    )

    assert result.metadata.ttl_seconds == 0


@pytest.mark.parametrize("status", [True, False])
def test_empty_feed(fetch, status):

    result = fetch(
        make_feed([]),
        status=status,
    )

    assert result.stations == ()


@pytest.mark.parametrize("status", [True, False])
def test_duplicate_ids(fetch, status):

    record = (
        make_status()
        if status
        else make_information()
    )

    with pytest.raises(
        GBFSValidationError,
        match="Duplicate station ID",
    ):
        fetch(
            make_feed([record, record.copy()]),
            status=status,
        )


@pytest.mark.parametrize(
    "value",
    [None, "", " ", 123, True],
)
def test_invalid_status_id(fetch, value):

    with pytest.raises(GBFSValidationError):
        fetch(
            make_feed([
                make_status(station_id=value)
            ]),
            status=True,
        )


@pytest.mark.parametrize(
    "status_code",
    [301, 400, 401, 403, 404, 429, 500, 503],
)
def test_http_errors(fetch, status_code):

    with pytest.raises(GBFSProviderError) as error:

        fetch(
            make_feed([make_information()]),
            http_status=status_code,
        )

    assert not isinstance(
        error.value,
        GBFSValidationError,
    )


def test_timeout():

    def handler(request):
        raise httpx.ReadTimeout(
            "test timeout",
            request=request,
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as http_client:

        client = GBFSClient(client=http_client)

        with pytest.raises(GBFSProviderError):
            client.fetch_station_information(HELLO)


def test_invalid_json():

    def handler(request):
        return httpx.Response(
            200,
            content=b"not valid json",
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as http_client:

        client = GBFSClient(client=http_client)

        with pytest.raises(GBFSValidationError):
            client.fetch_station_information(HELLO)


def test_nonfinite_coordinates():

    def handler(request):

        return httpx.Response(
            200,
            content=(
                b'{"version":"2.3","ttl":60,'
                b'"last_updated":1798628400,'
                b'"data":{"stations":[{"station_id":"123",'
                b'"name":"Test","lat":NaN,"lon":139.63}]}}'
            ),
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler)
    ) as http_client:

        client = GBFSClient(client=http_client)

        with pytest.raises(GBFSValidationError):
            client.fetch_station_information(HELLO)


def test_provider_station_keys_are_distinct(fetch):

    hello = fetch(
        make_feed([make_information()]),
        provider=HELLO,
    ).stations[0]

    docomo = fetch(
        make_feed([make_information()]),
        provider=DOCOMO,
    ).stations[0]

    assert hello.station_id == docomo.station_id
    assert hello.station_key != docomo.station_key


def test_model_is_immutable():

    station = StationInformation(
        provider=HELLO,
        station_id="123",
        name="Test Station",
        latitude=35.45,
        longitude=139.63,
        capacity=10,
    )

    with pytest.raises(FrozenInstanceError):
        station.capacity = 20


def test_owned_client_is_closed():

    client = GBFSClient()

    assert not client._client.is_closed

    client.close()

    assert client._client.is_closed


def test_injected_client_is_not_closed():

    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200)
        )
    ) as http_client:

        client = GBFSClient(client=http_client)

        client.close()

        assert not http_client.is_closed

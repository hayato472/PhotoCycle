import pytest

from pydantic import ValidationError

from src.model.astronomy import (
    CelestialBody,
    Observer,
)

from src.dto.astronomy_dto import (
    ObserverRequest,
    PositionRequest,
    PositionBatchRequest,
    EventsRequest,
    DailySummaryRequest,
)


OBSERVER = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "ellipsoid_height_m": 10.0,
}

TIMESTAMP = "2027-01-01T12:00:00+09:00"


def test_valid_observer():

    request = ObserverRequest(**OBSERVER)

    assert request.to_model() == Observer(
        35.4549,
        139.6314,
        10.0,
    )


def test_default_height():

    request = ObserverRequest(
        latitude=35.0,
        longitude=139.0,
    )

    assert request.ellipsoid_height_m == 0.0


@pytest.mark.parametrize(
    "field,value",
    [
        ("latitude", 91.0),
        ("latitude", -91.0),
        ("longitude", 181.0),
        ("longitude", -181.0),
        ("latitude", float("nan")),
        ("longitude", float("inf")),
        ("ellipsoid_height_m", -501.0),
        ("ellipsoid_height_m", 10001.0),
    ],
)
def test_invalid_observer(field, value):

    payload = dict(OBSERVER)
    payload[field] = value

    with pytest.raises(ValidationError):
        ObserverRequest(**payload)


def test_extra_field_rejected():

    with pytest.raises(ValidationError):

        ObserverRequest(
            **OBSERVER,
            unknown_field=True,
        )


def test_valid_position():

    request = PositionRequest(
        body="sun",
        observer=OBSERVER,
        datetime_value=TIMESTAMP,
    )

    assert request.body == CelestialBody.SUN


def test_invalid_body():

    with pytest.raises(ValidationError):

        PositionRequest(
            body="mars",
            observer=OBSERVER,
            datetime_value=TIMESTAMP,
        )


def test_naive_datetime_rejected():

    with pytest.raises(ValidationError):

        PositionRequest(
            body="sun",
            observer=OBSERVER,
            datetime_value="2027-01-01T12:00:00",
        )


def test_valid_batch():

    request = PositionBatchRequest(
        body="moon",
        observer=OBSERVER,
        datetimes=[TIMESTAMP] * 1000,
    )

    assert len(request.datetimes) == 1000


@pytest.mark.parametrize(
    "size",
    [0, 1001],
)
def test_invalid_batch_size(size):

    with pytest.raises(ValidationError):

        PositionBatchRequest(
            body="sun",
            observer=OBSERVER,
            datetimes=[TIMESTAMP] * size,
        )


def test_valid_period():

    request = EventsRequest(
        body="sun",
        observer=OBSERVER,
        start="2027-01-01T00:00:00+09:00",
        end="2027-01-02T00:00:00+09:00",
    )

    assert request.start < request.end


@pytest.mark.parametrize(
    "end",
    [
        "2026-12-31T00:00:00+09:00",
        "2027-01-01T00:00:00+09:00",
        "2027-02-02T00:00:00+09:00",
    ],
)
def test_invalid_period(end):

    with pytest.raises(ValidationError):

        EventsRequest(
            body="sun",
            observer=OBSERVER,
            start="2027-01-01T00:00:00+09:00",
            end=end,
        )


def test_daily_summary_default_timezone():

    request = DailySummaryRequest(
        observer=OBSERVER,
        local_date="2027-01-01",
    )

    assert request.timezone_name == "Asia/Tokyo"


def test_invalid_date():

    with pytest.raises(ValidationError):

        DailySummaryRequest(
            observer=OBSERVER,
            local_date="2027-02-30",
        )
"""撮影時間帯検索と気象サービスの統合検証。"""

import json

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

from src.main import app

from src.client.open_meteo_client import (
    WeatherProviderError,
)

from src.model.weather import (
    HourlyWeather,
    WeatherForecast,
)

from src.model.astronomy import CelestialBody

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)

from src.service.weather_service import WeatherService

from benchmark_shooting_time_search import (
    clear_caches,
)

from validate_shooting_time_api import (
    make_payload,
    post,
    assert_equivalent,
)


OUTPUT = Path(
    "data/cache/performance/time_search/"
    "weather/results.json"
)

START = datetime(
    2026, 12, 29, 5, 0,
    tzinfo=timezone.utc,
)


def make_forecast(start, hours):

    hourly = tuple(
        HourlyWeather(
            datetime_utc=start + timedelta(hours=i),
            temperature_2m=15.0,
            cloud_cover=0.0,
            cloud_cover_low=0.0,
            cloud_cover_mid=0.0,
            cloud_cover_high=0.0,
            visibility=50000.0,
            precipitation=0.0,
            precipitation_probability=0.0,
            shortwave_radiation=400.0,
            direct_normal_irradiance=700.0,
            wind_speed_10m=5.0,
            wind_gusts_10m=10.0,
            weather_code=0,
        )
        for i in range(hours)
    )

    return WeatherForecast(
        requested_latitude=35.455,
        requested_longitude=139.635,
        model_latitude=35.455,
        model_longitude=139.635,
        model_elevation_m=10.0,
        fetched_at_utc=START,
        hourly=hourly,
    )


def make_weather_service(forecast=None, fail=False):

    provider = Mock()

    if fail:

        provider.fetch_forecast.side_effect = (
            WeatherProviderError(
                "Simulated provider failure"
            )
        )

    else:

        provider.fetch_forecast.return_value = (
            forecast
        )

    return WeatherService(provider), provider


def assert_weather_scores(reference, actual):

    assert len(reference["samples"]) == len(
        actual["samples"]
    )

    available_count = 0

    for before, after in zip(
        reference["samples"],
        actual["samples"],
    ):

        before_score = before["score"]
        after_score = after["score"]

        assert (
            before["datetime_utc"]
            == after["datetime_utc"]
        )

        assert (
            before_score["eligible"]
            == after_score["eligible"]
        )

        assert (
            before_score["rejection_reasons"]
            == after_score["rejection_reasons"]
        )

        weather_score = after_score["weather_score"]

        if weather_score is not None:

            available_count += 1

            assert 0.0 <= weather_score <= 1.0

            assert (
                after_score["weather_available"]
                is True
            )

            assert after["weather"] is not None

            expected = (
                before_score["total_score"]
                + 15.0 * weather_score
                if after_score["eligible"]
                else 0.0
            )

            assert abs(
                after_score["total_score"] - expected
            ) <= 0.00011

        else:

            assert (
                after_score["weather_available"]
                is False
            )

            assert (
                before_score["total_score"]
                == after_score["total_score"]
            )

        assert (
            before["celestial_visibility"]
            == after["celestial_visibility"]
        )

        assert (
            before["landmark_visibility"]
            == after["landmark_visibility"]
        )

    assert (
        actual["weather_available_count"]
        == available_count
    )

    return available_count


def main():

    reports = []

    with TestClient(app) as client:

        shooting = app.state.shooting_service

        assert shooting.is_ready

        clear_caches(shooting)

        payload = make_payload(
            start=START,
            minutes=180,
            include_samples=True,
        )

        enabled = dict(
            payload,
            include_weather=True,
        )

        # W01: 気象情報無効
        weather, provider = make_weather_service(
            make_forecast(START, 4)
        )

        with patch.object(
            shooting,
            "weather",
            weather,
        ):

            reference, elapsed = post(
                client,
                payload,
            )

            provider.fetch_forecast.assert_not_called()

            assert (
                reference["weather_available_count"]
                == 0
            )

            assert reference["matching_sample_count"] > 0

            assert reference["best_score"] <= 85.0

            print("W01: PASS", flush=True)

            reports.append({
                "id": "W01",
                "elapsed_ms": elapsed,
                "available_count": 0,
                "provider_calls": 0,
            })

        # W02: 全時刻で気象情報利用可能
        weather, provider = make_weather_service(
            make_forecast(START, 4)
        )

        with patch.object(
            shooting,
            "weather",
            weather,
        ):

            full, elapsed = post(
                client,
                enabled,
            )

            count = assert_weather_scores(
                reference,
                full,
            )

            assert count == 180

            provider.fetch_forecast.assert_called_once()

            assert (
                full["matching_sample_count"]
                == reference["matching_sample_count"]
            )

            assert (
                full["best_score"]
                > reference["best_score"]
            )

            print(
                f"W02: PASS "
                f"available={count} "
                f"best={full['best_score']} "
                f"provider_calls=1",
                flush=True,
            )

            reports.append({
                "id": "W02",
                "elapsed_ms": elapsed,
                "available_count": count,
                "best_score": full["best_score"],
                "provider_calls": 1,
            })

            # W06: 逐次評価との比較
            sequential = []

            for sample in full["samples"]:

                result = shooting.evaluate(
                    candidate_id=payload["candidate_id"],
                    landmark_id=payload["landmark_id"],
                    body=CelestialBody.SUN,
                    datetime_value=datetime.fromisoformat(
                        sample["datetime_utc"]
                    ),
                    quality=SamplingQuality.STANDARD,
                    include_weather=True,
                    include_framing=False,
                )

                sequential.append(
                    jsonable_encoder(result)
                )

            stats = assert_equivalent(
                sequential,
                full["samples"],
                "W06",
            )

            provider.fetch_forecast.assert_called_once()

            print(
                f"W06: PASS {stats}",
                flush=True,
            )

            reports.append({
                "id": "W06",
                "comparison": stats,
                "provider_calls": 1,
            })

        # W03: 一部の時刻のみ予報範囲内
        weather, provider = make_weather_service(
            make_forecast(
                START + timedelta(hours=1),
                2,
            )
        )

        with patch.object(
            shooting,
            "weather",
            weather,
        ):

            partial, elapsed = post(
                client,
                enabled,
            )

            count = assert_weather_scores(
                reference,
                partial,
            )

            # 06:00 UTC から 07:00 UTC まで。
            assert count == 61

            provider.fetch_forecast.assert_called_once()

            assert (
                partial["matching_sample_count"]
                == reference["matching_sample_count"]
            )

            print(
                f"W03: PASS available={count}/180",
                flush=True,
            )

            reports.append({
                "id": "W03",
                "elapsed_ms": elapsed,
                "available_count": count,
                "provider_calls": 1,
            })

        # W04: 全時刻が予報範囲外
        weather, provider = make_weather_service(
            make_forecast(
                START + timedelta(days=1),
                4,
            )
        )

        with patch.object(
            shooting,
            "weather",
            weather,
        ):

            outside, elapsed = post(
                client,
                enabled,
            )

            assert assert_weather_scores(
                reference,
                outside,
            ) == 0

            assert_equivalent(
                reference["samples"],
                outside["samples"],
                "W04",
            )

            provider.fetch_forecast.assert_called_once()

            print("W04: PASS", flush=True)

            reports.append({
                "id": "W04",
                "elapsed_ms": elapsed,
                "available_count": 0,
                "provider_calls": 1,
            })

        # W05: 外部API接続失敗
        weather, provider = make_weather_service(
            fail=True,
        )

        with patch.object(
            shooting,
            "weather",
            weather,
        ):

            failed, elapsed = post(
                client,
                enabled,
            )

            assert assert_weather_scores(
                reference,
                failed,
            ) == 0

            assert_equivalent(
                reference["samples"],
                failed["samples"],
                "W05",
            )

            provider.fetch_forecast.assert_called_once()

            print(
                "W05: PASS provider_calls=1",
                flush=True,
            )

            reports.append({
                "id": "W05",
                "elapsed_ms": elapsed,
                "available_count": 0,
                "provider_calls": 1,
            })

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(
            reports,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"\nSaved: {OUTPUT}")
    print("All weather integration checks passed.")


if __name__ == "__main__":
    main()

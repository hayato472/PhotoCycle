# PhotoCycle Weather Engine

## Overview

Open-Meteoから時間別気象予報を取得し、
撮影プラン生成とフロントエンドへ提供する。

## Data provider

- Provider: Open-Meteo
- Endpoint: https://api.open-meteo.com/v1/forecast
- Representative latitude: 35.455
- Representative longitude: 139.635
- Forecast days: 7
- Temporal resolution: 1 hour
- Timezone: UTC

## Architecture

| File | Responsibility |
|---|---|
| model/weather.py | Weather data models |
| client/open_meteo_client.py | HTTP communication and validation |
| service/weather_service.py | Cache management and time lookup |
| dto/weather_dto.py | API schemas |
| controller/weather_controller.py | REST API |
| main.py | Service lifecycle management |

## Weather variables

| Variable | Unit |
|---|---|
| temperature_2m | Celsius |
| cloud_cover | % |
| cloud_cover_low | % |
| cloud_cover_mid | % |
| cloud_cover_high | % |
| visibility | m |
| precipitation | mm |
| precipitation_probability | % |
| shortwave_radiation | W/m2 |
| direct_normal_irradiance | W/m2 |
| wind_speed_10m | m/s |
| wind_gusts_10m | m/s |
| weather_code | WMO code |

Missing values are represented as null.

## Cache policy

- Lazy loading
- In-memory cache
- Cache TTL: 1800 seconds
- Maximum stale age: 7200 seconds
- Retry cooldown: 60 seconds
- Thread-safe refresh using Lock

## API endpoints

| Method | Endpoint |
|---|---|
| GET | /api/weather/status |
| GET | /api/weather/forecast |
| POST | /api/weather/at |
| POST | /api/weather/batch |

### Weather at a specified time

POST /api/weather/at

Request:

    {"datetime_value": "2027-01-01T16:00:00+09:00"}

### Batch request

POST /api/weather/batch

Request:

    {"datetimes": ["2027-01-01T16:00:00+09:00",
                   "2027-01-01T16:30:00+09:00"]}

Maximum batch size: 1000.

Timezone-aware timestamps are required.
The nearest hourly record is selected.
Ties are resolved using the earlier record.

## Error handling

- HTTP 422: Invalid input or time outside forecast coverage
- HTTP 503: Weather service or provider unavailable
- stale=true: Cached forecast returned after refresh failure

## Validation results

- Live provider request: PASS
- Initial service retrieval: 658 ms
- Cached service retrieval: 0.023 ms
- Service batch lookup (100 timestamps): 0.803 ms
- Initial forecast HTTP API: 711.544 ms
- Batch HTTP API (100 timestamps): 13.826 ms
- Weather API tests: 28 passed
- Full backend tests: 3169 passed, 1 warning
- Dependency check: PASS
- Live API integration: PASS

## Limitations

- A single representative forecast is used.
- Local weather differences are not explicitly modeled.
- Exact forecast model and spatial resolution are unverified.
- Cloud cover does not determine directional celestial visibility.
- Meteorological visibility is not celestial visibility.
- Radiation and precipitation values are not instantaneous values.
- Forecast coverage depends on returned timestamps.
- Cache is process-local and non-persistent.
- Provider usage terms require verification before deployment.

## Attribution

Weather data: Open-Meteo
https://open-meteo.com/

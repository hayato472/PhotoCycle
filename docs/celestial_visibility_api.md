# PhotoCycle Celestial Visibility API

## 1. Overview

太陽・月の天文位置とPLATEAUの3D建築物モデルを
組み合わせ、指定した観測地点・時刻における
天体円盤の幾何学的な可視率を計算する。

### Data sources

- PLATEAU 横浜市2024年度3D都市モデル
- NASA JPL DE440s
- GSIGEO2011

### Algorithms

- Skyfieldによる天体位置計算
- ジオイドによる標高基準変換
- Sunflowerサンプリング
- 等立体角補正
- Embreeによる一括レイキャスティング
- 地域建築物モデルのカバレッジ判定

## 2. Endpoints

| Method | Endpoint |
|---|---|
| GET | /api/celestial-visibility/status |
| POST | /api/celestial-visibility/check |
| POST | /api/celestial-visibility/batch |
| POST | /api/celestial-visibility/windows |

Swagger UI: /docs

OpenAPI schema: /openapi.json

## 3. Common request parameters

| Field | Type | Description |
|---|---|---|
| latitude | number | 緯度 |
| longitude | number | 経度 |
| height_m | number | 観測点の絶対標高または楕円体高 |
| height_reference | string | orthometric / ellipsoid |
| body | string | sun / moon |
| quality | string | fast / standard / high |

height_mは地面からの高さではない。

地上から1.5mの観測位置を指定する場合、
地面の標高に1.5mを加算する必要がある。

すべての日時はタイムゾーン付きISO 8601形式とする。

## 4. Sampling quality

| Quality | Samples | Intended usage |
|---|---:|---|
| fast | 64 | 候補地点の一次探索 |
| standard | 256 | 通常の可視率計算 |
| high | 1024 | 詳細な可視率計算 |

Default: standard

## 5. Status API

GET /api/celestial-visibility/status

readyがtrueの場合、統合サービスが利用可能。

readyがfalseの場合、必要なデータまたは
依存サービスが利用できない。

## 6. Single observation

POST /api/celestial-visibility/check

### Request example

```json
{
  "latitude": 35.4549,
  "longitude": 139.6314,
  "height_m": 10.0,
  "height_reference": "orthometric",
  "body": "sun",
  "datetime_value": "2027-01-01T12:00:00+09:00",
  "quality": "standard"
}
```

### Main response fields

| Field | Description |
|---|---|
| position | 天体位置情報 |
| position.body | 天体の種類 |
| position.azimuth_deg | 真北基準の方位角 |
| position.altitude_deg | 幾何学的な高度角 |
| position.angular_diameter_deg | 天体の視直径 |
| position.datetime_utc | UTC日時 |
| height_conversion | 標高変換結果 |
| visible_fraction | モデル内可視率 |
| blocked_fraction | 建物による遮蔽率 |
| below_horizon_fraction | 幾何学的水平線以下の割合 |
| unknown_fraction | 判定不能率 |
| sample_count | サンプル数 |
| sampled_fully_clear | 全サンプルがモデル内可視 |
| inside_coverage | 観測地点のデータ収録状況 |
| mesh_code | 地域メッシュコード |
| grid_azimuth_deg | 平面直角座標系の方位角 |
| terrain_checked | 地形判定の実施状況 |
| weather_checked | 気象判定の実施状況 |
| full_visibility_confirmed | 完全な視認性の確認状況 |

4種類の割合の合計は1.0となる。

visible_fraction
+ blocked_fraction
+ below_horizon_fraction
+ unknown_fraction = 1.0

可視率は0から1の値であり、
パーセント表示には100を乗じる。

## 7. Batch observations

POST /api/celestial-visibility/batch

### Request example

```json
{
  "observations": [
    {
      "latitude": 35.4549,
      "longitude": 139.6314,
      "height_m": 10.0,
      "height_reference": "orthometric",
      "body": "sun",
      "datetime_value": "2027-01-01T12:00:00+09:00",
      "quality": "fast"
    },
    {
      "latitude": 35.4549,
      "longitude": 139.6314,
      "height_m": 10.0,
      "height_reference": "orthometric",
      "body": "sun",
      "datetime_value": "2027-01-01T16:00:00+09:00",
      "quality": "fast"
    }
  ]
}
```

最大100条件。

レスポンスはcountとresultsを含む。

resultsはリクエストと同じ順序で返却される。

## 8. Visibility windows

POST /api/celestial-visibility/windows

### Request example

```json
{
  "latitude": 35.4549,
  "longitude": 139.6314,
  "height_m": 10.0,
  "height_reference": "orthometric",
  "body": "sun",
  "start": "2027-01-01T06:00:00+09:00",
  "end": "2027-01-01T18:00:00+09:00",
  "step_minutes": 5,
  "min_visible_fraction": 0.9,
  "max_unknown_fraction": 0.0,
  "quality": "standard"
}
```

### Search constraints

- 最大探索期間: 24時間
- 探索間隔: 1〜60分
- 最大評価回数: 300回
- デフォルト探索間隔: 5分
- デフォルト可視率閾値: 0.9
- デフォルト最大判定不能率: 0.0

探索範囲はstart以上、end未満とする。

### Main response fields

- evaluation_count
- windows
- samples
- approximate

windowsの各要素は以下を含む。

- start_utc
- last_matching_sample_utc
- sample_count
- min_visible_fraction
- mean_visible_fraction
- max_visible_fraction
- max_unknown_fraction

windowsは条件を満たす連続サンプルを表す。

サンプル間の連続的な可視性や厳密な開始・終了時刻は
保証しない。

## 9. Error handling

| HTTP status | Description |
|---|---|
| 200 | 正常応答 |
| 422 | 入力値または計算条件が不正 |
| 503 | 必要なサービスが利用不可 |

## 10. Benchmark

Environment: GitHub Codespaces / Python 3.12

Measured using FastAPI TestClient.

### Single observation

| Body | Quality | Mean ms | Max ms |
|---|---|---:|---:|
| Sun | fast | 11.24 | 27.35 |
| Moon | fast | 16.12 | 23.53 |
| Sun | standard | 13.06 | 18.60 |
| Moon | standard | 19.90 | 31.70 |
| Sun | high | 37.33 | 61.26 |
| Moon | high | 38.13 | 56.79 |

### Batch

| Count | Mean ms | Max ms |
|---:|---:|---:|
| 10 | 41.86 | 44.77 |
| 50 | 397.88 | 415.16 |
| 100 | 1045.07 | 1289.63 |

### Windows

| Hours | Mean ms | Max ms |
|---:|---:|---:|
| 1 | 68.66 | 88.08 |
| 6 | 624.83 | 647.67 |
| 24 | 1867.85 | 1986.74 |

Startup: 2.899 seconds

All 78 measured requests returned HTTP 200.

Single observations: 10 repetitions per condition.
Batch and windows: 3 repetitions per condition.

These results do not represent production network latency
or concurrent-user load performance.

## 11. Test results

- Backend: 3079 passed
- Non-integration: 2760 passed
- Integration tests deselected in CI mode: 319
- Celestial visibility API: 28 passed
- Astronomy lifespan: 13 passed
- Known dependency deprecation warning: 1

## 12. Limitations

- 地形による遮蔽は未考慮。
- 雲量や気象条件は未考慮。
- 大気差は未考慮。
- 月の照明部分と遮蔽領域の重なりは未考慮。
- 建築物内部の観測点を完全には排除していない。
- 地域モデル外の遮蔽物は保証対象外。
- メッシュ境界の連続性には追加検証が必要。
- サンプリングによる近似誤差が存在する。
- PLATEAUの標高基準時点は追加確認が必要。
- 本番環境での並行負荷試験は未実施。

visible_fractionは実際の撮影成功率ではない。

判定不能領域を可視領域として扱ってはならない。
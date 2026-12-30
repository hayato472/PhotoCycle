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
| POST | /api/celestial-visibility/mask |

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

- 地形による遮蔽は詳細マスクで明示的に有効化した場合のみ考慮。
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

## 13. Detailed occlusion mask

`POST /api/celestial-visibility/mask` は、指定時刻の天体円盤を格子状に分類する。

必須項目は `latitude`, `longitude`, `height_m`, `height_reference`, `body`, `datetime_value`。日時はタイムゾーン付きで指定する。

`resolution` は 16, 32, 64, 128 のいずれか（既定値 64）。`building_model` は `plateau`（既定値）または `plateau_with_synthetic_landmarks`。

例: `{"latitude":35.4549,"longitude":139.6314,"height_m":400.0,"height_reference":"orthometric","body":"sun","datetime_value":"2027-01-01T12:00:00+09:00","resolution":64}`

応答の `mask` は `resolution` × `resolution` の整数配列。`coordinate_system` は `equal_solid_angle_disk_top_left` で、行は上から下へ進む。

`mask_legend`: 0 は円盤外、1 は対象モデルで遮蔽なし、2 は対象モデルで遮蔽、3 は地平線下、4 は不明。

`sample_count` は円盤内セルの数、`outside_count` は円盤外セルの数。各分類の count はセル数、fraction は円盤内セルに対する割合で、該当領域の立体角比の近似値。

結果は `approximate=true`。既定では地形と天気は評価せず、建物遮蔽なしは実際の可視性を保証しない。

無効な入力は HTTP 422、必要なサービスが利用できない場合は HTTP 503 を返す。
`
### Detailed mask verification (2026-12-30)

Codespaces, `feature/detailed-celestial-occlusion` working tree; these results are separate from the earlier snapshot in section 11.

- `cd backend && pytest -q tests/test_celestial_occlusion*.py tests/test_disk_grid_sampling.py tests/test_ray_classification.py`: 372 passed, 1 warning.
- `cd backend && pytest -q -m "not integration"`: 4627 passed, 412 deselected, 9 warnings.
- `cd backend && pytest -q -m integration`: 412 passed, 4627 deselected, 1 warning.

#### Partial PLATEAU mesh regression

The integration test uses the PLATEAU mesh in code `53391540` at 35.4549, 139.6314, with a 287 m orthometric observer height and Sun at 2027-01-01 12:00 +09:00. The height was selected to intersect a modeled edge.

In this Codespaces run, visible fractions at resolutions 16, 32, 64 and 128 were approximately 0.486, 0.479, 0.480 and 0.480. The test checks for both visible and blocked samples, no unknown or below-horizon samples, and the mask contract.

This is a regression characterization of the model output, not independent field or photo ground truth. Real-world accuracy validation remains open.

- `cd backend && pytest -q tests/test_celestial_occlusion_service.py -k partial_real_building_occlusion`: 4 passed, 26 deselected, 1 warning.

#### Local performance check

Run `cd backend && python benchmark_celestial_mask.py --iterations 50` with the configured PLATEAU data available. This opt-in benchmark makes sequential in-process TestClient requests for visible (400 m) and partial (287 m) cases at resolutions 16, 32, 64 and 128. It reports wall-clock p50/p95 and service elapsed p50 after a warmup; startup is reported separately. It is not a network or production load test.

A single local before/after comparison (50 measured requests per case) of the coverage-envelope fast path gave partial resolution 64 wall p50/p95 of 15.39/20.25 ms before and 8.69/11.25 ms after; at 128 it was 25.08/38.80 ms before and 16.45/24.00 ms after. Service p50 at 128 was 21.14 ms before and 12.45 ms after. The partial visible fraction was 0.480 in both runs. These values depend on the environment and are not an SLA or a general speedup claim.

For batches of at least 32 moving rays, the coverage evaluator first checks whether the nondegenerate rectangle enclosing the origin and endpoints is covered. If so every segment is covered; otherwise it retains the exact segment predicate. `tests/test_ray_coverage_batch.py` covers the shortcut and fallback, including a hole, degenerate bounds and a small batch.


### 詳細マスクでの近距離地形判定

`POST /api/celestial-visibility/mask` の JSON に `"include_terrain": true` を加えると、両方の建物モデルで地形も判定する。省略時は false。文字列・数値・null は 422、指定時に DEM が未準備なら 503 を返す。撮影検索と個別評価でも指定できる。通常の可視率と時間帯探索には適用しない。

地形判定では観測点の標高（正標高）と EPSG:6677 の方位を使う。最も近い 0.05 度刻みの方位に沿って、水平距離 5 m から 1,000 m まで 5 m ごとに既存の DEM リポジトリで標高を双一次補間する。観測標高から求めた地形の最大勾配がレイの勾配以上なら遮蔽とする。地球曲率、大気差、遠方の山、サンプル間の起伏、標高の時点差は補正しない。

- `terrain_checked=true` は地形判定を有効にしたことを示す。すでに建物で遮蔽されたレイと地平線下のレイは再判定しない。全経路のデータ充足を保証しない。
- 値 2 は建物または地形による遮蔽。既知の遮蔽は欠損より優先する。遮蔽を確認できず、建物判定が不明、または標高に範囲外・欠損が一つでもあれば値 4（不明）とする。
- 値 1 は判定対象内で遮蔽が見つからなかったことを示す。可視率が 0 でも不明率が正なら完全遮蔽とは表示しない。天候は未評価。

補間元の4点に異なるデータ源が混在する場合は、4点の最小値と最大値をモデル上の下限と上限に使う。視線が下限以下なら遮蔽、上限を超えればその点では遮蔽なし、中間なら不明とする。通常の標高APIは引き続き `mixed_source` を返す。標高欠損から海面を推定しない。

#### 横浜データでの再現例

2027年1月1日（日本時間）の太陽、正標高で計算。以下はモデルの回帰確認用で、現地観測値ではない。

| 時刻・観測点（緯度、経度、標高） | 条件と結果 |
|---|---|
| 15:00、35.456093319、139.637783535、5.726009 m | 地形無効、64×64 で建物のみの可視率 100%、観覧車を含めると約 46.28%。後者で地形を有効にしても可視率は約 46.28%、不明率は 0%。 |
| 16:28、35.44227231743549、139.6203021132113、16.35596015732341 m | 16×16 で建物のみの遮蔽率は約 48.56%、残りは不明。地形を含めると遮蔽率 100%。 |

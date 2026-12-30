# PhotoCycle — Shooting Search API

## 1. 概要

撮影検索APIは、指定された地域・日時・天体に対して、
ランドマークと天体を同時に撮影できる候補地点を検索する。

以下の情報を統合して撮影候補を評価する。

- OpenStreetMapに基づく撮影候補地点
- PLATEAUの3D都市モデル
- NASA JPL DE440sによる天体位置
- 建物による天体の遮蔽
- ランドマークの可視性
- 天体とランドマークの構図
- 気象情報
- 撮影地点のカテゴリ

オプションとして、高精度フレーミングによるカメラ方向、
推奨画角、画像内の投影境界矩形を取得できる。

## 2. エンドポイント

| Method | Path | 用途 |
|---|---|---|
| GET | /api/shooting/status | サービスの準備状態 |
| GET | /api/shooting/landmarks | 対象ランドマーク一覧 |
| POST | /api/shooting/search | 撮影候補の検索 |
| POST | /api/shooting/evaluate | 個別撮影候補の評価 |

開発環境のベースURL:

http://127.0.0.1:8000

OpenAPI:

http://127.0.0.1:8000/docs

## 3. サービス状態

GET /api/shooting/status

レスポンス例:

```json
{
  "ready": true,
  "candidate_count": 6692,
  "landmark_count": 11,
  "synthetic_model_count": 1,
  "supported_bodies": ["sun", "moon"],
  "supported_qualities": ["fast", "standard", "high"],
  "max_radius_m": 10000,
  "max_results": 50,
  "approximate": true
}
```

ready が false の場合、撮影検索サービスを利用できない。

Health APIの成功だけでは、撮影検索サービスの準備完了を
保証しない。

候補地点数およびランドマーク数はロードされたデータに依存する。

## 4. ランドマーク一覧

GET /api/shooting/landmarks

レスポンスは count と landmarks から構成される。

各ランドマークには以下の情報が含まれる。

- landmark_id
- name
- latitude
- longitude
- height_m
- center_elevation_m
- geometry_source
- geometry_verified
- lod

landmark_id は検索および個別評価の識別子として使用する。

geometry_verified が false の場合、実物との幾何学的な
一致は保証されていない。

## 5. 共通リクエストパラメータ

| パラメータ | 型 | デフォルト | 制約 |
|---|---|---|---|
| body | string | 必須 | sun / moon |
| datetime_value | string | 必須 | タイムゾーン付きISO 8601 |
| quality | string | standard | fast / standard / high |
| include_framing | boolean | false | 厳密な真偽値 |
| aspect_ratio | number | 4/3 | 0.5以上3.0以下 |
| margin_ratio | number | 0.10 | 0.0以上0.5以下 |

未定義のリクエストフィールドは許可しない。

数値にNaNおよびInfinityを指定することはできない。

aspect_ratio は画像の幅と高さの比率である。

代表的な設定値:

| 画像形式 | aspect_ratio |
|---|---:|
| 正方形 | 1.0 |
| 4:3 | 1.3333333333333333 |
| 3:2 | 1.5 |
| 16:9 | 1.7777777777777777 |
| 9:16 | 0.5625 |

margin_ratio は最小投影半幅・半高に対する追加余裕の比率である。
画像全体に対する余白の割合ではない。

include_framing が false の場合、フレーミングは実行しない。
ただし、aspect_ratio と margin_ratio の入力検証は行われる。

## 6. 遮蔽判定品質

| quality | 天体サンプル数 |
|---|---:|
| fast | 64 |
| standard | 256 |
| high | 1024 |

quality は主に可視性判定のサンプリング品質を指定する。

高精度フレーミングの有効化とは独立した設定である。

## 7. 撮影候補検索

POST /api/shooting/search

### 7.1 検索固有のパラメータ

| パラメータ | 型 | デフォルト | 制約 |
|---|---|---|---|
| latitude | number | 必須 | -90以上90以下 |
| longitude | number | 必須 | -180以上180以下 |
| radius_m | number | 2000 | 0より大きく10000以下 |
| landmark_ids | array / null | null | 最大11件 |
| limit | integer | 20 | 1以上50以下 |
| framing_limit | integer | 3 | 1以上5以下 |

landmark_ids が null の場合、登録済みランドマークを対象とする。

framing_limit は高精度フレーミングを実施する
上位検索結果の最大件数である。

limit より大きな framing_limit を指定しても、
存在する検索結果数を超えて処理することはない。

検索候補地点数の内部上限は10000件である。

### 7.2 通常検索の例

```json
{
  "latitude": 35.4549,
  "longitude": 139.6314,
  "radius_m": 2000,
  "body": "sun",
  "datetime_value": "2026-12-29T16:00:00+09:00",
  "quality": "standard",
  "limit": 5
}
```

### 7.3 高精度フレーミング付き検索の例

```json
{
  "latitude": 35.4549,
  "longitude": 139.6314,
  "radius_m": 2000,
  "body": "sun",
  "datetime_value": "2026-12-29T16:00:00+09:00",
  "quality": "standard",
  "limit": 5,
  "include_framing": true,
  "framing_limit": 3,
  "aspect_ratio": 1.3333333333333333,
  "margin_ratio": 0.1
}
```

この場合、最大5件の検索結果を返し、
そのうち上位最大3件に framing を追加する。

フレーミングを追加しても検索順位と総合スコアは変更しない。

### 7.4 検索レスポンス

| フィールド | 内容 |
|---|---|
| body | 対象天体 |
| datetime_utc | UTCに変換した撮影日時 |
| radius_m | 検索半径 |
| candidate_count | 検索対象候補地点数 |
| landmark_count | 対象ランドマーク数 |
| search_mode | 検索アルゴリズム |
| composition_pair_count | 構図評価対象ペア数 |
| prefilter_retained_count | 事前絞り込み通過数 |
| prefilter_pruned_count | 事前絞り込み除外数 |
| prefilter_elapsed_ms | 事前絞り込み時間 |
| composition_elapsed_ms | 構図評価時間 |
| qualified_pair_count | 構図条件通過ペア数 |
| shortlist_count | 詳細評価対象ペア数 |
| evaluated_count | 評価済みペア数 |
| eligible_count | 推薦条件を満たしたペア数 |
| result_count | 実際の返却件数 |
| results | 撮影候補結果の配列 |
| search_truncated | 候補数上限による制限の可能性 |
| weather_available | 気象評価の利用可否 |
| synthetic_model_count | 合成ランドマークモデル数 |
| elapsed_ms | 検索サービス内部の処理時間 |
| approximate | 近似評価であることを示すフラグ |
| framing_summary | フレーミング実行時のみ追加 |

撮影条件を満たす候補が存在しない場合は、
HTTP 200と空のresultsを返す。

### 7.5 検索順位

以下の優先順位でソートする。

1. 総合撮影スコアの降順
2. 検索中心から候補地点までの距離の昇順
3. candidate_id の昇順
4. landmark_id の昇順

## 8. 個別撮影評価

POST /api/shooting/evaluate

検索結果から取得した candidate_id と landmark_id を指定する。

### 8.1 固有パラメータ

| パラメータ | 型 | 制約 |
|---|---|---|
| candidate_id | string | 1〜128文字 |
| landmark_id | string | 1〜128文字 |

検索固有の radius_m、limit、framing_limit は指定できない。

### 8.2 リクエスト例

```json
{
  "candidate_id": "5b2154e06a7bdcb7119d8514",
  "landmark_id": "red_brick_warehouse_1",
  "body": "sun",
  "datetime_value": "2026-12-29T16:00:00+09:00",
  "quality": "standard",
  "include_framing": true,
  "aspect_ratio": 1.3333333333333333,
  "margin_ratio": 0.1
}
```

個別評価では、検索時の推薦条件を満たさない場合でも
評価結果を確認できる。

個別評価の distance_m は0.0となる。
ランドマークまでの距離を表すものではない。

## 9. 撮影候補のレスポンス構造

検索結果の各要素と個別評価のレスポンスは、
共通の撮影評価構造を使用する。

| フィールド | 内容 |
|---|---|
| candidate | 撮影候補地点 |
| landmark | 対象ランドマーク |
| distance_m | 検索中心から候補地点までの距離 |
| body | 対象天体 |
| datetime_utc | 撮影日時 |
| position | 天体位置 |
| composition | 通常構図評価 |
| camera | 通常構図評価によるカメラ方向 |
| celestial_visibility | 天体可視性 |
| landmark_visibility | ランドマーク可視性、またはnull |
| weather | 気象評価 |
| score | 総合撮影スコア |
| approximate | 近似評価フラグ |
| terrain_checked | 地形遮蔽判定の実施有無 |
| access_verified | 撮影地点への立入可否の検証有無 |
| full_visibility_confirmed | 完全な可視性の確認有無 |
| framing | 高精度フレーミング結果。条件付きで追加 |

### 9.1 candidate

主なフィールド:

- candidate_id: 撮影地点の識別子
- osm_id: 元のOpenStreetMap識別子
- category: 撮影地点カテゴリ
- name: 地点名。nullの場合がある
- priority: 候補地点生成時の優先度
- latitude / longitude: 地理座標
- projected_east_m / projected_north_m: 平面直角座標
- ground_elevation_m: 地面の標高
- eye_height_m: 地面から観測者までの高さ
- orthometric_height_m: 観測者の標高
- ellipsoid_height_m: 観測者の楕円体高
- geoid_height_m: ジオイド高
- dem_source: 標高データの出典
- access_verified: 立入可否の検証状態
- elevation_verified: 標高の検証状態

### 9.2 landmark

- landmark_id
- name
- geometry_source
- geometry_verified
- height_m
- lod

ランドマークの地理座標が必要な場合は、
ランドマーク一覧APIを利用する。

### 9.3 position

- azimuth_deg: 真北基準の天体方位角
- altitude_deg: 幾何学的な天体高度
- angular_diameter_deg: 天体の視直径

### 9.4 composition

- composition_type: top / side / overlap / below
- score: 通常構図スコア
- center_gap_deg: 天体中心と建物角度範囲の距離
- disk_gap_deg: 天体外周と建物角度範囲の距離
- azimuth_offset_deg: 建物中心方位からの符号付き角度差
- altitude_deg
- angular_diameter_deg
- camera_grid_azimuth_deg
- camera_altitude_deg
- approximate

### 9.5 camera

- azimuth_deg: 真北基準のカメラ方位角
- altitude_deg: カメラ仰角
- azimuth_reference: true_north
- ellipsoid_height_m: 観測者の楕円体高

高精度フレーミングが利用可能な場合、
詳細構図表示には framing.camera を使用する。

### 9.6 celestial_visibility

- visible_fraction
- blocked_fraction
- unknown_fraction
- below_horizon_fraction
- sample_count

各割合は0〜1であり、合計は浮動小数点誤差を除いて1となる。

unknown_fraction は可視とみなさない。

### 9.7 landmark_visibility

- landmark_id
- sample_count
- target_count
- visible_count
- blocked_count
- visible_fraction
- approximate
- terrain_checked
- coverage_verified

評価条件を満たさず、ランドマーク可視性を計算しなかった
場合にはnullとなる。

### 9.8 weather

- score
- cloud_score
- visibility_score
- precipitation_score
- radiation_score
- wind_score
- available
- stale
- data_coverage
- approximate

利用できない評価項目はnullとなる場合がある。

### 9.9 score

- total_score: 0〜100
- composition_score: 0〜1
- celestial_visibility: 0〜1
- landmark_visibility: 0〜1、またはnull
- weather_score: 0〜1、またはnull
- location_score: 0〜1
- eligible: 推薦条件を満たすか
- rejection_reasons: 除外理由の配列
- weather_available
- approximate

気象スコアが取得できない場合、その寄与は0となる。
残りの評価項目の重みは再正規化しない。

したがって、気象情報なしの場合の理論上の最高点は85点である。

## 10. 高精度フレーミング

### 10.1 利用可能な場合

framing.status が available の場合、以下の情報を返す。

| フィールド | 内容 |
|---|---|
| landmark_id | 対象ランドマーク |
| camera | 最適化後のカメラ方向 |
| field_of_view | 最小画角・推奨画角 |
| image_bounds | 画像内の投影境界矩形 |
| composition | 詳細構図スコア |
| optimization | 最適化の実行情報 |
| framing_verified | 幾何学的な収容の検証結果 |
| visibility_verified | フレーミング処理での可視性検証 |
| global_optimum_verified | 大域的最適解の検証 |
| approximate | 近似計算フラグ |
| elapsed_ms | フレーミング処理時間 |

### 10.2 field_of_view

- aspect_ratio
- margin_ratio
- minimum_horizontal_fov_deg
- minimum_vertical_fov_deg
- recommended_horizontal_fov_deg
- recommended_vertical_fov_deg

画角はすべて度単位であり、半画角ではなく全画角である。

### 10.3 image_bounds

coordinate_system は normalized_top_left である。

landmark と celestial は、それぞれ以下の境界矩形を持つ。

- min_x
- min_y
- max_x
- max_y

座標系:

- 左上: (0, 0)
- 右上: (1, 0)
- 左下: (0, 1)
- 右下: (1, 1)

xは右方向、yは下方向に増加する。

これらは推奨画角を使用した場合の投影境界矩形である。
実際の建物輪郭や遮蔽形状ではない。

### 10.4 実測レスポンスの抜粋

横浜赤レンガ倉庫1号館、2026-12-29 16:00 JST、
アスペクト比4:3、余白係数0.10の場合。

以下は実測値を丸めた説明用の抜粋である。

```json
{
  "status": "available",
  "camera": {
    "grid_azimuth_deg": 185.768250,
    "azimuth_deg": 185.658185,
    "azimuth_reference": "true_north",
    "altitude_deg": 1.825810
  },
  "field_of_view": {
    "aspect_ratio": 1.3333333333333333,
    "margin_ratio": 0.1,
    "minimum_horizontal_fov_deg": 101.406927,
    "minimum_vertical_fov_deg": 85.006403,
    "recommended_horizontal_fov_deg": 106.702204,
    "recommended_vertical_fov_deg": 90.460935
  },
  "image_bounds": {
    "coordinate_system": "normalized_top_left",
    "landmark": {
      "min_x": 0.045455,
      "min_y": 0.242286,
      "max_x": 0.945402,
      "max_y": 0.560871
    },
    "celestial": {
      "min_x": 0.945848,
      "min_y": 0.435945,
      "max_x": 0.954545,
      "max_y": 0.443387
    }
  },
  "framing_verified": true,
  "visibility_verified": false,
  "global_optimum_verified": false,
  "approximate": true
}
```

### 10.5 詳細構図スコア

framing.composition は以下の値を持つ。

- ranking_score: 詳細幾何による最適化前の評価
- framed_score: 詳細幾何による最適化後の評価
- score_difference: framed_score - ranking_score
- composition_type_changed: 詳細構図分類の変化

ranking_score は通常検索の composition.score と異なる。

framed_score は検索順位や総合撮影スコアに反映しない。

### 10.6 フレーミングが利用できない場合

```json
{
  "status": "unavailable",
  "reason": "framing_unavailable",
  "framing_verified": false
}
```

reason の主な値:

- geometry_unavailable
- framing_unavailable
- framing_verification_failed

想定されたフレーミング失敗の場合、
既存の撮影評価結果は維持される。

### 10.7 framingが存在しない場合

以下の場合、framing フィールドは追加されない。

- include_framing が false
- 検索順位が framing_limit の対象外

フィールドの欠落と status: unavailable は区別すること。

### 10.8 framing_summary

フレーミング付き検索の場合に追加される。

- requested
- limit
- attempted_count
- available_count
- unavailable_count
- elapsed_ms

## 11. HTTPステータス

| Status | 意味 |
|---|---|
| 200 | 正常処理 |
| 422 | リクエストまたは評価条件が不正 |
| 503 | 撮影検索サービスが利用できない |
| 500 | 想定外のサーバー内部エラー |

422のdetailは、Pydanticによる検証エラーの場合は配列、
サービスのValueErrorの場合は文字列となる。

framing_limitに6を指定した場合の実測例:

```json
{
  "detail": [
    {
      "type": "less_than_equal",
      "loc": ["body", "framing_limit"],
      "msg": "Input should be less than or equal to 5",
      "input": 6,
      "ctx": {"le": 5}
    }
  ]
}
```

## 12. フロントエンドでの推奨利用方法

1. status APIでサービスの準備状態を確認する。
2. landmarks APIで対象ランドマークを取得する。
3. include_framing=falseで撮影候補を検索する。
4. candidate.latitude、candidate.longitudeを地図に表示する。
5. score.total_scoreなどを撮影候補一覧に表示する。
6. ユーザーが候補を選択した際にevaluate APIを呼び出す。
7. include_framing=trueで詳細フレーミングを取得する。
8. framing.statusおよびframing_verifiedを確認する。
9. framing.camera、field_of_view、image_boundsを使用する。

高精度フレーミングを利用できない場合は、
通常のcameraと構図評価を利用するか、詳細表示不可を通知する。

この利用方法は推奨構成であり、フロントエンド側の
画面設計を強制するものではない。

## 13. 性能ベンチマーク
以下は高速化前の測定記録。最新の実測値と条件は[撮影地点検索の性能と検証方法](shooting_search_performance.md)を参照。

計測条件:

- 横浜市
- 検索中心: 35.4549, 139.6314
- 検索半径: 2000m
- 撮影日時: 2026-12-29 16:00 JST
- 対象天体: sun
- quality: standard
- 検索結果数: 5
- 外部気象API: 無効
- FastAPI TestClient
- ウォームアップ実施済み
- 各条件5回の逐次実行

| 処理 | 平均(ms) | 中央値(ms) | 最大(ms) |
|---|---:|---:|---:|
| 通常検索 | 3050.309 | 3011.149 | 3156.378 |
| フレーミング1件 | 3240.620 | 3265.672 | 3327.928 |
| フレーミング3件 | 4319.861 | 4195.384 | 4838.343 |
| フレーミング5件 | 5180.428 | 5104.552 | 5551.343 |
| 通常個別評価 | 11.684 | 11.623 | 12.260 |
| 詳細個別評価 | 234.324 | 233.249 | 243.492 |

全30回の計測に成功した。

計測対象のフレーミング生成は全50件成功した。
ウォームアップ時の生成件数は含まない。
通常検索と詳細検索の順位および総合スコアの一致を確認した。

最大RSS: 707764 KiB（約691 MiB）

再現用プログラム:

preprocessing/validation/benchmark_shooting_framing_api.py

## 14. テスト

- test_shooting_framing_api.py: 26件成功
- test_shooting_framing_service.py: 12件成功
- 既存フレーミング関連回帰テスト: 450件成功

## 15. 制約と未実装機能

- 建物と天体の詳細な遮蔽形状はAPIで提供していない。
- 画像内の境界矩形は実際のシルエットではない。
- 既定では地形遮蔽を評価しない。
- 大気差や実際の大気状態を完全には反映しない。
- 撮影地点への立入可否や安全性は保証しない。
- ランドマーク形状と実物の一致は保証しない。
- 推奨焦点距離は提供していない。
- 高精度フレーミングは大域的最適解を保証しない。
- 通常検索2秒以内の暫定性能目標は未達成。
- 外部通信を含む応答時間および同時アクセス性能は未検証。

## 16. 関連ドキュメント

- shooting_candidates.md
- celestial_visibility_api.md
- shooting_composition_engine.md
- shooting_framing_engine.md
- weather_engine.md
- backend_runtime.md

## 天体の近距離地形判定（任意）

`POST /api/shooting/search` と `POST /api/shooting/evaluate` では `include_terrain` に真偽値を指定できる。省略時は false。型が違えば 422、true で DEM が未準備なら 503 を返す。各結果の `terrain_checked` を参照する。

建物と合成モデルのレイに、[詳細マスクと同じ地形判定](celestial_visibility_api.md)を適用する。対象は観測点から水平距離 1 km 以内の天体方向。候補の検索半径とは独立であり、ランドマーク自体の地形遮蔽は未評価。検索と個別評価は従来のサンプリングを使うため、詳細マスクとの完全一致は要求しない。

検索では地形を含む天体可視率が 50% 未満、または不明率が正の組を除外し、残った組の総合スコアと順位を計算する。個別評価では不適格でも結果を返す。標高の欠損で検索結果が減る場合があり、候補の除外だけで撮影不能と断定しない。

### 横浜港周辺の標高欠測の調査

リポジトリ直下から実行する。初回のみ --fetch で Overpass API から海岸線を取得する。
再実行時は --fetch を省略できる。既存キャッシュは上書きしない。

```bash
PYTHONPATH=backend backend/.venv/bin/python -m preprocessing.validation.audit_coastal_gaps --fetch
backend/.venv/bin/python -m pytest -q preprocessing/validation/test_audit_coastal_gaps.py
```

© OpenStreetMap contributors（[ODbL](https://www.openstreetmap.org/copyright)）。
海岸線は data/cache/photocycle_coast_yokohama.json に保存する。実行用ZIPには含めない。
取得時点は 2026-12-30T02:06:57Z。別の時点では海岸線が変わる可能性がある。

天候を無効にし、北緯35.4549度、東経139.6314度から半径2km、2026年12月29日16時（日本時間）の太陽を検索した。
地形判定を省略すると14組、適用すると3組が残った。除外された11組のうち10組の不明率は100%、1組は62.890625%だった。

各組について補間に使う欠測画素を重複なく数えた。harbor は横浜港の水域内、boundary はその境界の両側5m以内、other はそれ以外を示す。5mは比較用の仮定である。
除外された全組で境界付近と水域外にも欠測があった。欠測画素がすべて港内で境界から5mより遠い標本に限り、地形による遮蔽がないと仮定しても、全14組で不明率は変化しなかった（optimistic_unknown）。
この仮定は検証プロセス内だけで使用する。通常のAPIでは標高を補わず、欠測による不明を維持する。

### PLATEAU地形モデルによる任意の欠測補完

地形遮蔽を評価する場合に限り、国土交通省 Project PLATEAU 横浜市の
CityGML（14100_yokohama-shi_city_2024_citygml_2_op.zip）の地形三角形を
加工して利用できる。原典と利用条件は [データライセンス](data_licenses.md) を参照。
生成物はローカル検証用とし、既存の15ファイルの配布構成には加えない。

リポジトリ直下で Python 3.12 の環境から次を実行する。

```bash
backend/.venv/bin/python -m preprocessing.dem.build_terrain_bounds
```

既存の出力は上書きしない。信頼できる原本から生成した際に表示された
SHA-256を環境変数 TERRAIN_RELIEF_SHA256 に設定して起動する。
未設定時は無効。data/processed/terrain/yokohama_relief_bounds.npz の
ハッシュや DEM 出典ラスタが一致しない場合、ログにエラーを出し通常の DEM だけで動作する。
設定の反映にはバックエンドの再起動が必要となる。

出典コードが0の画素中心を覆う三角形の頂点標高の最小値と最大値を使用する。
複数の三角形が重なる場合は全体の範囲を取る。補間の4隅に未解決の欠測が1つでも
あれば不明を維持する。既知の建物・地形による遮蔽を優先する。
標高取得APIと観測点の高さは変更しない。海面高度や潮位は仮定しない。
上下限はモデル内の値であり、測量誤差や整備時期の差を含む保証値ではない。

今回の原本と標高ラスタでは欠測511,334画素中1,748画素が対象となり、
4隅すべてに標高の根拠がある区画が1,400増加した。
上記の横浜港の検索は補助データ有効時も3組で、14組の個別評価の不明率は変わらなかった。
除外された11組では、港内と境界から5m以内を除く欠測画素は各組0個になった。
港内および境界付近には未解決の欠測が残る。

## 撮影可能時間帯検索API（B11）

固定された撮影地点とランドマークに対して、
指定期間内の撮影可能時間帯を検索できる。

エンドポイント: POST /api/shooting/windows

- [撮影可能時間帯検索の技術仕様](shooting_time_search.md)
- [フロントエンド連携ガイド](frontend_shooting_time_guide.md)

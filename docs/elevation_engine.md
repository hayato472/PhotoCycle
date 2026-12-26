# PhotoCycle Elevation Engine

## 1. Purpose

国土地理院の数値標高モデル（DEM）を利用し、
撮影候補地点の地面標高と撮影者の観測標高を計算する。

天体位置計算、建物遮蔽判定、Cesiumによる
3Dプレビューに必要な高さ情報を提供する。

## 2. Data sources

Provider: 国土地理院（GSI）

Reference:
https://maps.gsi.go.jp/development/demtile.html

Source priority:

1. DEM5A
2. DEM5B
3. DEM5C
4. DEM10B

取得対象範囲:

- South: 35.440
- North: 35.470
- West: 139.620
- East: 139.660

補間に必要な周辺タイルも取得する。

## 3. Data preparation

リポジトリのルートディレクトリで実行する。

```bash
source backend/.venv/bin/activate
python preprocessing/dem/download.py
python preprocessing/dem/build_dem.py
```

Generated files:

- data/raw/gsi/dem/
- data/processed/terrain/yokohama_dem.tif
- data/processed/terrain/yokohama_dem_source.tif
- data/metadata/dem.json

生データと生成済みGeoTIFFはGit管理対象外とする。
前処理コードとメタデータはGitで管理する。

## 4. Raster specifications

- CRS: EPSG:3857
- Raster size: 1280 x 1280
- Projected pixel size: 4.777314 m
- NoData: -9999
- Total pixels: 1,638,400
- Valid pixels: 1,127,066
- NoData pixels: 511,334
- Valid ratio: 68.7906%

EPSG:3857上のピクセルサイズは、
地表面上の実距離とは異なる。

Source counts:

- DEM5A: 1,080,379
- DEM5B: 0
- DEM5C: 0
- DEM10B: 46,687

## 5. Architecture

Preprocessing:

- config.py: データ取得設定
- tile_utils.py: タイル座標・標高デコード
- download.py: DEMタイル取得
- build_dem.py: GeoTIFF生成

Backend:

- model/elevation.py: 標高データモデル
- repository/dem_repository.py: DEM取得・補間
- service/elevation_service.py: 観測標高計算
- dto/elevation_dto.py: API入出力定義
- controller/elevation_controller.py: 標高API
- controller/celestial_visibility_controller.py:
  天体可視率との統合

## 6. Height calculation

Ground elevation: H_ground
Eye height: h_eye
Observer orthometric height: H_observer
Geoid height: N
Observer ellipsoid height: h_observer

H_observer = H_ground + h_eye

h_observer = H_observer + N

Default eye height: 1.5 m

建物遮蔽判定には標高を使用する。
天文計算とCesiumには楕円体高を使用する。

## 7. Interpolation

Supported methods:

- nearest
- bilinear

Default: bilinear

Elevation statuses:

- available
- no_data
- outside_coverage
- mixed_source

取得できない標高を0mとして扱わない。

## 8. API endpoints

GET /api/elevation/status

POST /api/elevation/ground

POST /api/elevation/observer

POST /api/elevation/batch

POST /api/celestial-visibility/check-auto

既存の天体可視率APIは引き続き利用できる。

### Observer elevation request

POST /api/elevation/observer

```json
{
  "latitude": 35.4597,
  "longitude": 139.6377,
  "eye_height_m": 1.5,
  "interpolation": "bilinear"
}
```

### Automatic celestial visibility request

POST /api/celestial-visibility/check-auto

```json
{
  "latitude": 35.4597,
  "longitude": 139.6377,
  "eye_height_m": 1.5,
  "interpolation": "bilinear",
  "body": "sun",
  "datetime_value": "2027-01-01T07:00:00+09:00",
  "quality": "standard"
}
```

標高取得不可の場合は available=false を返す。
自動可視率APIでは visibility=null を返す。

必要なサービスが起動していない場合はHTTP 503、
不正なリクエストにはHTTP 422を返す。

## 9. Validation

Backend regression tests:

- 3109 passed
- 0 failed
- 1 deprecation warning

CI-compatible tests:

- 2780 passed
- 329 deselected

Batch elevation benchmark:

- Points: 10,000
- Elapsed: 38.41 ms
- Throughput: approximately 260,380 points/sec

Repository単体のローカル測定結果であり、
HTTP通信や天体可視率計算の時間は含まない。

## 10. Limitations

- DEM、PLATEAU、ジオイドの標高基準時点の
  整合性は未検証。
- 地形による天体遮蔽判定は未実装。
- 橋梁、展望デッキ、建物屋上などの高さは
  DEMから正確に取得できない場合がある。
- 海上や欠損地点では標高取得を保証しない。
- DEMの有効ピクセル率は撮影可能地点の割合を
  意味しない。
- 3D Tilesとカメラ高さの整合性は別途検証する。
- データの利用条件と出典表示は公開前に確認する。

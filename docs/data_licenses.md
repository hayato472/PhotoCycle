# PhotoCycle 外部データライセンス管理

## 1. 目的

本書は、PhotoCycleで利用する外部データの取得元、
ライセンス、出典表記、加工方法および再配布条件を管理する。

ソフトウェアのライセンスと外部データのライセンスは
区別して管理する。

最終調査日: 2026-12-30

## 2. 管理方針

- 外部データの取得元を記録する。
- 元データのライセンスを保持する。
- 加工したデータには加工した旨を記載する。
- 複数のデータを統合した場合は各提供元の条件を確認する。
- 再配布条件が未確定のデータは公開配布しない。
- データの更新時にはライセンスを再確認する。
- フロントエンドでも必要な出典表記を行う。

## 3. PLATEAU

### 3.1 データ概要

- 提供元: 国土交通省 Project PLATEAU
- 対象地域: 横浜市
- データ年度: 2024年度
- 用途: 建物遮蔽判定、ランドマーク形状、撮影候補地点生成

### 3.2 関連ファイル

- data/processed/buildings/yokohama_hybrid_mesh.npz
- data/processed/buildings/yokohama_hybrid_report.json
- data/processed/candidates/shooting_candidates.parquet
- data/processed/landmarks/landmarks.json

### 3.3 利用条件

PLATEAUは公共データ利用規約、CC BY 4.0、
ODC BY、ODbL等に基づくオープンデータを提供する。

対象データに付随する利用条件および第三者権利は
公開配布前に確認する。

### 3.4 出典表記案

国土交通省 Project PLATEAU
「3D都市モデル（横浜市・2024年度）」を加工して
PhotoCycleが作成。

### 3.5 参照先

- https://www.mlit.go.jp/plateau/faq/
- https://www.geospatial.jp/ckan/dataset/plateau-14100-yokohama-shi-2024

確認状態: 基本条件確認済み、個別条件確認待ち。

## 4. OpenStreetMap

### 4.1 データ概要

- 提供元: OpenStreetMap contributors
- ライセンス: ODbL 1.0
- 用途: 撮影候補地点生成、ランドマーク情報等

### 4.2 関連ファイル

- data/processed/candidates/shooting_candidates.parquet
- data/processed/landmarks/landmarks.json

### 4.3 利用条件

公開利用時には適切な出典表記を行う。

撮影候補地点データについては、ODbLの派生
データベースに該当する可能性があるため、
ライセンスの適用範囲と再配布条件を確認する。

### 4.4 出典表記

© OpenStreetMap contributors

### 4.5 参照先

- https://www.openstreetmap.org/copyright
- https://osmfoundation.org/wiki/Licence/Attribution_Guidelines

確認状態: 基本条件確認済み、派生データベース確認待ち。

## 5. GSIGEO2011

### 5.1 データ概要

- 提供元: 国土地理院
- 配布元: OSGeo PROJ-data
- ライセンス: CC BY 4.0
- 用途: 標高と楕円体高の変換

### 5.2 関連ファイル

- data/raw/geoid/jp_gsi_gsigeo2011.tif
- data/metadata/geoid.json

### 5.3 利用条件

出典、ライセンス情報、既存の権利表記を保持する。
加工した場合には変更内容を明示する。

### 5.4 出典表記案

Geospatial Information Authority of Japan (GSI),
GSIGEO2011, distributed through OSGeo PROJ-data,
licensed under CC BY 4.0.

元データに含まれる承認番号等の表記も保持する。

### 5.5 参照先

- https://github.com/OSGeo/PROJ-data
- https://github.com/OSGeo/PROJ-data/blob/master/copyright_and_licenses.csv
- https://creativecommons.org/licenses/by/4.0/

確認状態: 対象ファイルのライセンス確認済み。

## 6. 国土地理院 数値標高モデル

### 6.1 データ概要

- 提供元: 国土地理院
- データ: 基盤地図情報 数値標高モデル
- 用途: 地表標高、撮影地点の高さ、ランドマーク情報

### 6.2 関連ファイル

- data/processed/terrain/yokohama_dem.tif
- data/processed/terrain/yokohama_dem_source.tif
- data/processed/candidates/shooting_candidates.parquet
- data/processed/landmarks/landmarks.json
- data/metadata/dem.json

### 6.3 利用条件

基盤地図情報は基本測量成果に該当する。

利用形態によっては測量法に基づく複製承認
または使用承認が必要となる。

実行用ZIPとしての再配布に必要な手続を確認する。

### 6.4 出典表記案

国土地理院「基盤地図情報 数値標高モデル」を
加工してPhotoCycleが作成。

### 6.5 参照先

- https://service.gsi.go.jp/kiban/app/help/
- https://www.gsi.go.jp/LAW/2930-index.html
- https://www.gsi.go.jp/LAW/2930-meizi.html

確認状態: 個別の再配布条件確認待ち。

## 7. JPL DE440s

### 7.1 データ概要

- 提供元: NASA/JPL
- データ: DE440s planetary ephemeris
- 用途: 太陽・月の位置計算

### 7.2 関連ファイル

- data/raw/astronomy/de440s.bsp
- data/metadata/astronomy.json

### 7.3 利用条件

天体暦ファイルの取得元と再配布条件を確認する。

利用ライブラリのライセンスを天体暦データに
そのまま適用しない。

確認状態: 再配布条件確認待ち。

## 8. ランドマークデータ

ランドマーク情報は複数の外部データを参照して
生成されるため、各提供元の利用条件を保持する。

対象ファイル:

- data/processed/landmarks/landmarks.json
- data/metadata/landmarks.json

確認状態: 元データごとの条件確認待ち。

## 9. コスモクロック21

### 9.1 データ概要

PhotoCycleが生成した近似的な三次元モデル。

### 9.2 関連ファイル

- data/processed/landmarks/cosmo_clock_21.npz
- data/metadata/cosmo_clock_21.json

### 9.3 利用条件

モデル生成時に使用した寸法、形状、参照資料の
出典および利用条件を確認する。

公式の三次元モデルではないことを明示する。

確認状態: 参照資料の利用条件確認待ち。

## 10. 配布管理

実行用データパッケージの公開配布は、
全収録データの再配布条件を確認した後に実施する。

ソースコードおよび仕様書のGit管理と、
実行用データの配布は分離する。

GitHub Releasesを配布候補とするが、
現時点では公開配布を承認していない。

公開時には必要なライセンス本文、出典、
加工情報、チェックサムを提供する。

## 11. 未解決事項

- PLATEAU対象データ固有の利用条件
- ODbLの派生データベースへの適用範囲
- DEMの複製・使用承認の要否
- DE440sの再配布条件
- コスモクロック21の参照資料
- ランドマークデータの権利関係
- 配布パッケージへのライセンス情報の同梱
- フロントエンドの出典表記
## 12. メタデータに基づく取得元の確認

### 12.1 JPL DE440s

data/metadata/astronomy.json により、
取得元をNASA JPL / NAIF公式サーバーと確認した。

ダウンロードURL:

https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp

公式チェックサム一覧:

https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/aa_checksums.txt

ファイルサイズ: 32726016 bytes

SHA-256:

c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2

SPICE SPK形式の天体暦であり、
太陽、地球、月のデータを含む。

取得元とファイルの整合性は確認済み。

ただし、再配布条件の確認とは区別する。

### 12.2 コスモクロック21

data/metadata/cosmo_clock_21.json に基づく
モデル生成時の参照情報を以下に示す。

| 項目 | 取得元・生成方法 |
|---|---|
| 位置 | OpenStreetMap way 363854124 |
| 方向 | OSM minimum rotated rectangle |
| 地表標高 | GSI DEM5Aの9点の中央値 |
| 寸法 | 暫定パラメータ |
| 三次元形状 | PhotoCycleによる独自生成 |

形状パラメータ:

| 項目 | 設定値 |
|---|---:|
| 全高 | 112.5 m |
| 観覧車直径 | 100.0 m |
| 車輪幅 | 4.0 m |
| ゴンドラ数 | 60 |
| 頂点数 | 8734 |
| 三角形数 | 15408 |

上記の寸法は実装上の設定値であり、
公式に検証された実測値ではない。

独自生成モデルであっても、
OSMおよびGSI DEM5A由来の情報を含むため、
元データの利用条件を確認する必要がある。

### 12.3 ランドマークデータ

data/metadata/landmarks.json により、
以下のデータを参照していることを確認した。

- PLATEAU
- OpenStreetMap
- GSI DEM5A
- 独自生成形状

構成:

- PLATEAU由来: 10件
- 独自生成モデル: 1件
- 手動対応付け: 2件

形状の手動検証は完了していない。

### 12.4 確認結果

今回の確認によって、実行用データの
取得元と生成方法を追加で特定した。

ただし、取得元の特定は再配布許諾の確認を
意味するものではない。

正式配布前に各提供元の利用条件を確認する。

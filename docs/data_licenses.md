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
- データセット識別子: plateau-14100-yokohama-shi-2024
- README記載年度: 2025年度
- README作成日: 2025-10-28
- XMLメタデータ記載日: 2025-10-30
- 標準製品仕様書: 第4.1版（README記載）
- 用途: 建物遮蔽判定、ランドマーク形状、撮影候補地点生成

### 3.2 関連ファイル

- data/processed/buildings/yokohama_hybrid_mesh.npz
- data/processed/buildings/yokohama_hybrid_report.json
- data/processed/candidates/shooting_candidates.parquet
- data/processed/landmarks/landmarks.json

### 3.3 利用条件

対象ZIPに付属するREADME.mdでは、以下のライセンスから
利用者が選択できることが明記されている。

- 政府標準利用規約（第2.0版）
- CC BY 4.0
- ODC BY
- ODbL

XMLメタデータにもCC BY 4.0の記載を確認した。
PhotoCycleではCC BY 4.0を採用する方針とする。

出典、ライセンス、加工内容を明示する。
第三者権利および個別の法的制約は別途確認する。

### 3.4 出典表記案

国土交通省 Project PLATEAU
「3D都市モデル（横浜市）」を加工して
PhotoCycleが作成。CC BY 4.0。

データセットID: plateau-14100-yokohama-shi-2024

### 3.5 参照先

- https://www.mlit.go.jp/plateau/faq/
- https://www.geospatial.jp/ckan/dataset/plateau-14100-yokohama-shi-2024

確認状態: 付属READMEおよびXMLによりライセンス確認済み。
年度表記の不一致、元ZIPのMD5再検証、
第三者権利等の確認は保留する。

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

撮影候補地点データは6692行、16列で構成される。
OSM由来の識別子、名称、カテゴリ等を保持する。

ODbLの派生データベースとして管理する方針を検討する。
他の外部データとの統合に伴う適用範囲、
共同開発者への共有条件および公開条件は未確定である。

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

確認状態: 対象ファイルのCC BY 4.0確認済み。
測量法上の承認手続および配布条件は確認待ち。

## 6. 国土地理院 数値標高モデル

### 6.1 データ概要

- 提供元: 国土地理院
- データ: 地理院タイル 数値標高モデル
- 使用データ: DEM5A・DEM10B
- 加工形式: GeoTIFF
- 座標参照系: EPSG:3857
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

標高PNGタイルから数値標高を復元し、
複数の標高データを統合してGeoTIFFを生成する。

リアルタイムのタイル参照とは異なる利用形態である。
加工済みデータの共同開発者への共有および
一般公開に必要な承認手続を確認する。

### 6.4 出典表記案

国土地理院の標高タイルを加工してPhotoCycleが作成。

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

天体暦ファイルの取得元はNASA JPL / NAIFである。
未改変カーネルの再配布に関する条件は、
公式利用規約の原文と照合して確定する。

参照先:
https://naif.jpl.nasa.gov/naif/rules.html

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

- PLATEAUの年度表記、元ZIPのMD5、第三者権利等
- ODbLの派生データベースへの適用範囲
- DEMおよびGSIGEO2011の複製・使用承認の要否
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

## 13. ファイル単位のライセンス管理

### 13.1 管理ファイル

data/metadata/runtime_licenses.json を使用する。

管理情報のスキーマバージョンは1とする。
実行用ZIPのマニフェストとは独立した管理情報である。

### 13.2 提供元管理

sources に提供元ごとの取得元、ライセンス、
出典表記、確認状態および未解決事項を記録する。

管理対象は以下の6種類とする。

- plateau
- osm
- gsi_dem
- gsi_geoid
- jpl
- photocycle

### 13.3 ファイル管理

files に実行用ファイル15件を登録する。

各ファイルはsource_idsによって提供元を参照し、
加工内容および配布判断を保持する。

複数の提供元を参照できる構造とする。

### 13.4 確認状態

ライセンスの特定と法的手続の確認を区別する。

| 項目 | 意味 |
|---|---|
| license_status | ライセンス確認状態 |
| legal_review_status | 法的手続・追加条件の確認状態 |
| team_distribution | 共同開発者への配布判断 |
| public_distribution | 一般公開時の配布判断 |

配布判断には以下の値を使用する。

| 値 | 意味 |
|---|---|
| allowed | 必要な条件の充足を確認済み |
| conditional | 条件付きの許可を確認済み |
| pending | 判断に必要な確認が未完了 |

conditionalは条件の充足を保証しない。
pendingはプロジェクト管理上の配布承認保留であり、
法的な配布禁止を意味するものではない。

### 13.5 現在の配布判断

共同開発者への配布: pending

一般公開時の配布: pending

全15ファイルについて管理情報を登録した。
必要な確認が完了するまで正式配布を保留する。

### 13.6 構造検証結果

| 項目 | 結果 |
|---|---|
| JSON構文 | 正常 |
| 提供元数 | 6 |
| 登録ファイル数 | 15 |
| 不足ファイル数 | 0 |
| 未定義ファイル数 | 0 |
| 提供元参照 | 正常 |

構造検証は法的妥当性を保証しない。

### 13.7 現時点の制約

- 配布承認状態の検証CLIは実装済み。
- ZIP生成・導入時の強制的な配布制御は未実装。
- 管理JSONは実行用ZIPに含めない。
- 既存の実行用ZIPの構成は変更しない。
- 独自生成データのライセンスは未決定。
- 国土地理院への問い合わせ結果は未取得。

## 14. ライセンス管理プログラム

### 14.1 実装構成

| ファイル | 役割 |
|---|---|
| verify_licenses.py | 構造・配布承認状態の検証 |
| generate_attributions.py | 出典表記文書の生成 |
| test_verify_licenses.py | ライセンス検証テスト |
| test_generate_attributions.py | 出典表記生成テスト |

実装は preprocessing/runtime/ に配置する。

### 14.2 検証モード

| モード | 機能 |
|---|---|
| structure | 管理情報の構造検証 |
| team | 共同開発者向け配布承認状態の確認 |
| public | 一般公開向け配布承認状態の確認 |

### 14.3 終了コード

| 終了コード | 意味 |
|---:|---|
| 0 | 指定された検証に成功 |
| 1 | 管理情報の読み込み・構造検証に失敗 |
| 2 | 配布承認条件が未充足 |

conditionalおよびpendingは、
配布承認済みとして扱わない。

パッケージ全体、各ファイル、参照する提供元の
確認状態および未解決事項を検証する。

### 14.4 出典表記生成

提供元単位の出典表記、ライセンス、
参照URL、関連ファイル、加工情報、
配布判断および未解決事項をMarkdownで生成する。

同一入力に対して同一出力を生成する。
既存の出力ファイルは上書きしない。

### 14.5 検証結果

| 項目 | 結果 |
|---|---|
| 管理対象ファイル | 15/15 |
| 提供元 | 6 |
| structure終了コード | 0 |
| team終了コード | 2 |
| public終了コード | 2 |
| 配布承認の阻害項目 | 各42 |
| 出典表記文書 | 307行 |
| ライセンス検証テスト | 52/52 |
| 出典表記生成テスト | 17/17 |
| 新規テスト合計 | 69/69 |
| 新規テスト実行時間 | 0.31秒 |

阻害項目数は、パッケージ・ファイル・
提供元の状態および未解決事項の合計である。
独立した法的問題の件数ではない。

### 14.6 制約

- 記録された確認状態を検証する機能である。
- 法的な配布許可を独立して証明しない。
- 実際のZIPと管理情報の暗号学的な対応付けは未実装。
- ZIP生成時の配布承認強制は未実装。
- 生成文書はライセンス本文の代替ではない。
- 一部のテストは現在のpending状態に依存する。
- 提供元の法的確認状態はteamとpublicで共通である。
- 共同開発者への正式なデータ共有は未完了。

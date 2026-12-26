# PhotoCycle ジオイドデータ取得・前処理 技術仕様書

## 1. 概要

### 1.1 目的

PhotoCycleでは、天体計算エンジンとPLATEAUの3D都市モデルを
利用したRaycastingエンジンを統合するために、
楕円体高と標高の相互変換を行う。

この変換に必要なジオイド高を取得するため、
国土地理院のジオイドモデルGSIGEO2011を使用する。

本ドキュメントでは、以下の内容を定義する。

- ジオイドデータの取得元
- データセットの選定理由
- データのライセンス
- データの完全性検証
- GeoTIFFの構造検証
- 補間精度の検証
- メタデータの生成
- 開発環境の再現手順
- Gitによる管理方針

### 1.2 前処理の基本方針

ジオイドデータについては、配布元が提供するGeoTIFFを
そのままバックエンドで利用する。

PLATEAUのCityGMLデータとは異なり、
独自のメッシュ形式への変換や大規模なデータ加工は必要ない。

元データを維持することで、以下を実現する。

- データの出典を明確にする。
- ファイルの完全性を検証できるようにする。
- 独自加工による数値誤差を抑える。
- 他の開発者が同一データを取得できるようにする。
- データの更新履歴を管理できるようにする。


## 2. データセットの選定

### 2.1 採用データセット

| 項目 | 内容 |
|---|---|
| データセット | GSIGEO2011 |
| 元データのバージョン | Ver.2.1 |
| 提供元 | 国土地理院 |
| 配布元 | OSGeo PROJ-data |
| 元データファイル | gsigeo2011_ver2_1.asc |
| 使用ファイル | jp_gsi_gsigeo2011.tif |
| ファイル形式 | GeoTIFF |
| ライセンス | CC BY 4.0 |
| 基準楕円体 | GRS80 |

### 2.2 ダウンロードURL

https://cdn.proj.org/jp_gsi_gsigeo2011.tif

### 2.3 配布元の説明資料

https://raw.githubusercontent.com/OSGeo/PROJ-data/master/jp_gsi/jp_gsi_README.txt

### 2.4 データカタログ

https://cdn.proj.org/files.geojson

### 2.5 選定理由

PhotoCycleでは、横浜市の2024年度PLATEAUデータを
建物モデルとして利用している。

GSIGEO2011は、2025年の標高成果改定以前の
日本の鉛直基準との整合性を考慮して暫定的に選定した。

また、以下の技術的な利点が存在する。

- 国土地理院のデータを基にしている。
- GeoTIFF形式で取得できる。
- Rasterioによって直接読み込める。
- PROJを使用した独立した補間実装との比較が可能である。
- ファイルサイズが小さい。
- オフラインで利用できる。
- 横浜対象エリアで補間可能であることを確認している。

### 2.6 新しいジオイドモデルとの関係

国土地理院では2025年4月に標高成果の改定が行われている。

新しいジオイドモデルを使用することが、
既存の建物モデルとの整合性を必ず改善するとは限らない。

ジオイドモデルは、単純に公開時期の新しさだけで
選択するものではない。

対象となる高さデータの鉛直基準および座標時点と
適合するモデルを使用する必要がある。

2024年度PLATEAUデータが実際に採用している
標高成果および鉛直基準については、引き続き確認する。

GSIGEO2011の選定は現段階では暫定的なものである。


## 3. ライセンスと出典管理

### 3.1 ライセンス

使用するGeoTIFFは、国土地理院のデータを基に
OSGeo PROJ-dataによって配布されている。

ライセンス：

Creative Commons Attribution 4.0 International

https://creativecommons.org/licenses/by/4.0/

GeoTIFFには以下の著作権情報が含まれている。

    Derived from work by the Geospatial Information
    Authority of Japan. CC-BY 4.0

### 3.2 国土地理院の承認番号

配布元の説明資料に記載されている承認番号：

    R 2JHs 501

この番号は配布元の説明資料に基づく情報であり、
PhotoCycleが独自に取得した承認番号ではない。

### 3.3 出典表記

PhotoCycleでは、以下の情報をメタデータおよび
関連ドキュメントに記録する。

- データセット名
- 元データの提供元
- 配布元
- データ取得URL
- ライセンス
- 承認番号
- ファイルの完全性情報

出典表記例：

    Geoid data: GSIGEO2011 Ver.2.1.
    Derived from data provided by the
    Geospatial Information Authority of Japan (GSI).
    Distributed by OSGeo PROJ-data.
    Licensed under CC BY 4.0.

PhotoCycleの公開時には、実際の利用形態に応じて
必要な出典表記および利用条件を再確認する。


## 4. 開発環境

### 4.1 使用言語

Python 3.12

### 4.2 検証時のライブラリ

| ライブラリ | バージョン | 用途 |
|---|---|---|
| NumPy | 2.5.5 | 数値計算 |
| Rasterio | 1.5.2 | GeoTIFF読み込み |
| PyProj | 3.8.0 | 座標参照系・独立検証 |
| Affine | 3.0.1 | アフィン変換 |
| SciPy | 1.18.1 | 補間精度の独立検証 |
| pytest | 9.2.0 | 自動テスト |

関連するネイティブライブラリ：

| ライブラリ | バージョン |
|---|---|
| PROJ | 9.8.1 |
| GDAL | 3.12.2 |

検証時のPythonバージョン：

    Python 3.12.11

### 4.3 依存関係の管理

必要なPythonライブラリは以下のファイルで管理する。

    backend/requirements.txt

ジオイドデータ専用の仮想環境は作成しない。

既存のバックエンド仮想環境を使用する。

    backend/.venv/

依存関係の確認：

```bash
.venv/bin/python -m pip check
```

このコマンドはbackendディレクトリで実行する。

期待される結果：

    No broken requirements found.


## 5. ディレクトリ構成

### 5.1 全体構成

    PhotoCycle/
      backend/
        .venv/
        requirements.txt
        src/
          config/
            settings.py
          model/
            vertical_datum.py
          repository/
            geoid_repository.py
          utils/
            numeric_validation.py
            vertical_datum.py
        tests/
          test_geoid_*.py
          test_vertical_datum_*.py
          test_numeric_validation.py
          test_masked_numeric_inputs.py

      data/
        raw/
          geoid/
            jp_gsi_gsigeo2011.tif
        metadata/
          geoid.json

      preprocessing/
        geoid/
          config.py
          download.py
          verify_geoid.py
          inspect_geoid.py
          generate_metadata.py
          inspect_nodata.py
          check_repository.py
          check_converter.py
          check_grid_boundaries.py
          check_boundary_interpolation.py
          check_internal_boundaries.py
          check_masked_inputs.py
          check_nodata_boundaries.py
          check_concurrency.py
          benchmark_performance.py
          benchmark_concurrency.py
          benchmark_memory.py

      docs/
        vertical_datum_engine.md
        geoid_preprocessing.md
        geoid_benchmark.md

### 5.2 データ保存方針

元のGeoTIFFは以下のディレクトリに保存する。

    data/raw/geoid/

データの仕様、出典および検証結果は以下に保存する。

    data/metadata/geoid.json

ジオイド高の補間はバックエンドで直接実施するため、
独自のprocessedデータは生成しない。

### 5.3 データパスの管理

前処理スクリプトのデータパスは以下で管理する。

    preprocessing/geoid/config.py

バックエンドのデータパスは以下で管理する。

    backend/src/config/settings.py

バックエンドでは以下のプロパティを使用する。

- resolved_data_dir
- geoid_data_dir
- geoid_grid_path
- geoid_metadata_path

DATA_DIR環境変数を変更する場合は、
前処理側の出力先との整合性も確認する。


## 6. 前処理の実行フロー

### 6.1 全体フロー

```mermaid
flowchart TD
    A[データ取得設定] --> B[既存ファイルの確認]
    B --> C{既存ファイルがあるか}
    C -->|No| D[GeoTIFFをダウンロード]
    C -->|Yes| E[完全性検証]
    D --> E
    E --> F{検証成功}
    F -->|No| G[処理停止]
    F -->|Yes| H[GeoTIFF構造検証]
    H --> I[補間精度検証]
    I --> J[対象エリア検証]
    J --> K[メタデータ生成]
    K --> L[Repository初期化]
    L --> M[鉛直基準変換]
```

### 6.2 基本的な実行順序

1. データを取得する。
2. ファイルサイズとSHA-256を検証する。
3. GeoTIFFの構造を検証する。
4. 補間精度を検証する。
5. 横浜対象エリアを検証する。
6. メタデータを生成する。
7. バックエンドから読み込む。
8. 自動テストを実行する。

既存の正常なデータについては、
毎回ダウンロードし直す必要はない。


## 7. データ取得

### 7.1 ダウンロードスクリプト

    preprocessing/geoid/download.py

ダウンロード先：

    data/raw/geoid/jp_gsi_gsigeo2011.tif

### 7.2 実行方法

backendディレクトリから実行する。

```bash
.venv/bin/python ../preprocessing/geoid/download.py
```

### 7.3 一時ファイル

ダウンロード中のデータを正常なGeoTIFFとして
誤って使用しないよう、一時ファイルを使用する。

    jp_gsi_gsigeo2011.tif.part

ダウンロード後にファイルの完全性を検証し、
正常な場合に正式なファイル名へ変更する。

### 7.4 既存ファイルの再利用

すでにGeoTIFFが存在する場合は、
既存ファイルの完全性を確認する。

検証に成功した場合はダウンロードを省略する。

確認済みの実行結果：

    Existing grid found.
    Existing grid verification: PASS
    Download skipped.

### 7.5 異常データの取り扱い

完全性検証に失敗したデータは、
正常なジオイドデータとして使用しない。

破損したデータを検出した場合は、
原因を確認したうえで再取得する。

既存データを無条件に上書きする運用は行わない。


## 8. ファイルの完全性検証

### 8.1 検証対象

ファイル名：

    jp_gsi_gsigeo2011.tif

期待されるファイルサイズ：

    428043 bytes

期待されるSHA-256：

    1b17b754224e1a7ffc8e281591bb33840832b2a04876c51ce50959181b4102e5

### 8.2 SHA-256の役割

SHA-256を使用することで、
取得したファイルが開発時に検証したファイルと
同一であることを確認する。

ファイル名やファイルサイズだけでは、
ファイル内容の同一性を十分に確認できない。

なお、固定されたSHA-256との一致はファイルの同一性を
確認するものであり、配布元の真正性やデータの
物理的な正確性を単独で証明するものではない。

### 8.3 手動検証

backendディレクトリから実行する。

```bash
sha256sum ../data/raw/geoid/jp_gsi_gsigeo2011.tif
```

```bash
stat -c '%n %s bytes' ../data/raw/geoid/jp_gsi_gsigeo2011.tif
```

### 8.4 自動検証

```bash
.venv/bin/python ../preprocessing/geoid/verify_geoid.py
```

正常終了時には、検証結果がJSON形式で出力される。

最終行：

    Geoid verification: PASS

### 8.5 バックエンド初期化時の検証

GeoidRepositoryでも、ファイルサイズおよび
SHA-256の検証を実施する。

前処理時の検証だけに依存しない。

メタデータに記録された情報と、
実装側で固定した期待値の両方を確認する。


## 9. GeoTIFFの構造

### 9.1 基本仕様

| 項目 | 値 |
|---|---|
| Driver | GTiff |
| CRS | EPSG:6667 |
| Width | 1201 |
| Height | 1800 |
| Band count | 1 |
| Data type | float32 |
| NoData | -32768.0 |
| AREA_OR_POINT | Point |
| Band description | geoid_undulation |
| Band unit | metre |
| Target CRS | EPSG:6695 |

### 9.2 格子間隔

| 方向 | 格子間隔 |
|---|---:|
| 経度方向 | 0.025度 |
| 緯度方向 | 0.0166666666667度 |

経度方向は約1.5分、
緯度方向は約1分の間隔に相当する。

実際の地表面上の距離は緯度などに依存する。

### 9.3 GeoTIFFの矩形範囲

| 方向 | 座標 |
|---|---:|
| West | 119.9875 |
| South | 20.0083331666667 |
| East | 150.0125 |
| North | 50.0083331667267 |

この範囲はGeoTIFFの矩形境界である。

矩形範囲全体でジオイド高が取得できることを
意味するものではない。

補間可能範囲は格子点中心の位置と、
近傍格子点の有効性によって決定する。

### 9.4 格子点の統計

| 項目 | 値 |
|---|---:|
| 全格子点数 | 2161800 |
| 有効格子点数 | 162782 |
| 無効格子点数 | 1999018 |
| 有効格子点の割合 | 7.529928763% |
| 最小値 | 16.47949981689453 m |
| 最大値 | 50.83620071411133 m |
| 平均値 | 34.96540576395683 m |

### 9.5 GeoTIFFの付加情報

検証時に確認した主なタグ：

    AREA_OR_POINT = Point

    TYPE = VERTICAL_OFFSET_GEOGRAPHIC_TO_VERTICAL

    target_crs_epsg_code = 6695

    area_of_use = Japan - onshore mainland

    TIFFTAG_DATETIME = 2020:10:28 00:00:00

TIFFTAG_DATETIMEは配布ファイル内の情報であり、
元の測量データの取得時期を直接示すものではない。


## 10. NoData領域の調査

### 10.1 NoDataの意味

GeoTIFFには、ジオイド高が定義されていない
格子点が存在する。

NoData値：

    -32768.0

この値を実際のジオイド高として使用してはならない。

### 10.2 有効格子点の判定

GeoidRepositoryでは、以下の条件を満たす格子点を
有効とする。

- マスクされていない。
- NoData値ではない。
- 有限値である。

### 10.3 補間セルの有効性

双線形補間では、隣接する4格子点を使用する。

4格子点のすべてが有効である場合にのみ、
補間可能なセルとして扱う。

全補間セル数：

    (1201 - 1) * (1800 - 1)
    = 2158800

### 10.4 補間セルの調査結果

| 有効な近傍格子点数 | セル数 |
|---|---:|
| 0 | 1992991 |
| 1 | 302 |
| 2 | 5564 |
| 3 | 74 |
| 4 | 159869 |
| 合計 | 2158800 |

有効な格子点と無効な格子点が混在するセル数：

    302 + 5564 + 74
    = 5940

PhotoCycleの補間仕様では、
159869セルが補間可能なセルとなる。

### 10.5 調査スクリプト

```bash
.venv/bin/python ../preprocessing/geoid/inspect_nodata.py
```

### 10.6 NoData領域に対する方針

NoData領域については、以下の処理を行わない。

- NoData値を0に置換する。
- 有効な格子点だけで補間する。
- 最近傍の有効格子点で代替する。
- 補間範囲外の値を外挿する。

補間できない場合は、GeoidCoverageErrorによって
呼び出し元に通知する。

今後の天体可視性統合サービスでは、
補間不能な地点を可視性不明として扱うなど、
適切な状態管理を設計する。


## 11. 補間精度の検証

### 11.1 検証目的

独自に実装した双線形補間が、
正しい格子点と補間係数を使用していることを確認する。

以下の方法を組み合わせて検証する。

- 配布元の参照値との比較
- PROJによる独立した補間実装との比較
- 楕円体高と標高の往復変換
- 横浜対象エリアにおける補間結果の確認

### 11.2 検証スクリプト

```bash
.venv/bin/python ../preprocessing/geoid/inspect_geoid.py
```

### 11.3 PROJによる独立検証

PROJのvgridshiftを使用する。

ネットワーク経由で別のジオイドモデルが
自動取得されることを防ぐため、
検証ではネットワークアクセスを無効化する。

使用するGeoTIFFを明示的に指定する。

パイプラインの概念：

    +proj=pipeline
    +step +proj=unitconvert +xy_in=deg +xy_out=rad
    +step +proj=vgridshift
    +grids=<local geoid grid path>
    +multiplier=-1
    +step +proj=unitconvert +xy_in=rad +xy_out=deg

上記のlocal geoid grid pathは説明用の表記である。

実際の検証スクリプトでは、
ローカルファイルのパスを使用する。

### 11.4 高さの変換方向

楕円体高から標高：

    H = h - N

標高から楕円体高：

    h = H + N

PROJの変換方向および符号についても、
独立した計算結果と比較して確認する。

### 11.5 配布元の参照値

配布元の説明資料に記載されている7地点を使用した。

| 緯度 | 経度 | 参照ジオイド高（m） |
|---:|---:|---:|
| 34.290 | 135.630 | 39.8601 |
| 36.103 | 140.087 | 40.1817 |
| 43.217 | 143.129 | 30.6389 |
| 38.675 | 139.886 | 40.1281 |
| 36.344 | 137.654 | 42.8956 |
| 33.179 | 130.063 | 32.3036 |
| 39.801 | 141.322 | 41.8862 |

### 11.6 参照値との比較結果

| 指標 | 結果 |
|---|---:|
| 検証地点数 | 7 |
| 最大絶対誤差 | 4.8266174211164525e-05 m |
| MAE | 2.873133521573225e-05 m |
| RMSE | 3.349224036974922e-05 m |
| NumPyとPROJの最大差 | 4.263256414560601e-14 m |

参照値の比較許容誤差は0.001 mとした。

すべての参照地点が許容誤差内であった。

### 11.7 往復変換

複数の観測地点と高さを使用し、
楕円体高と標高の往復変換を検証した。

検証条件：

- 観測地点数：4
- 各地点の高さ条件数：8
- 合計：32条件

最大往復変換誤差：

    1.7053025658242404e-13 m

往復変換の許容誤差：

    1e-6 m

### 11.8 精度評価上の注意

同一のジオイドグリッドを使用するNumPyとPROJの
計算結果が一致することは、補間実装の数値的な
整合性を確認するものである。

ジオイドモデルそのものの絶対的な物理精度を
検証したものではない。

また、往復変換の誤差が小さいことだけでは、
ジオイド高の符号やモデル選定の正しさを保証できない。

そのため、参照値との比較および独立実装との比較を
併用している。


## 12. 横浜対象エリアの検証

### 12.1 対象範囲

PhotoCycleの初期対象エリア：

| 項目 | 座標 |
|---|---:|
| 南端 | 35.440 |
| 北端 | 35.470 |
| 西端 | 139.620 |
| 東端 | 139.660 |

対象範囲には、横浜みなとみらい周辺が含まれる。

### 12.2 初期補間検証

対象範囲を緯度方向41点、
経度方向41点に分割して検証した。

    41 * 41 = 1681地点

結果：

| 項目 | 値 |
|---|---:|
| 検証地点数 | 1681 |
| 補間可能地点数 | 1681 |
| 補間不能地点数 | 0 |
| 最小ジオイド高 | 36.18235579021177 m |
| 最大ジオイド高 | 36.43970518316621 m |
| 平均ジオイド高 | 36.30697896080502 m |
| 最大値と最小値の差 | 0.25734939295443837 m |

### 12.3 PROJとの比較

| 指標 | 結果 |
|---|---:|
| 最大絶対差 | 1.8474111129762605e-13 m |
| MAE | 6.83828695962338e-14 m |
| RMSE | 8.220524656967018e-14 m |

検証した1681地点において、
数値的な不整合は確認されなかった。

### 12.4 高密度の補間可能性検証

追加検証として、緯度方向101点、
経度方向101点を使用した。

    101 * 101 = 10201地点

| 項目 | 結果 |
|---|---:|
| 検証地点数 | 10201 |
| 補間可能地点数 | 10201 |
| 補間不能地点数 | 0 |
| 使用された補間セル数 | 9 |
| 最小ジオイド高 | 36.182355790212 m |
| 最大ジオイド高 | 36.439705183166 m |
| 平均ジオイド高 | 36.306908297392 m |

### 12.5 代表地点のジオイド高

| 地点 | 緯度 | 経度 | ジオイド高（m） |
|---|---:|---:|---:|
| ランドマークタワー付近 | 35.4549 | 139.6314 | 36.3531849870862 |
| 建物モデルのローカル原点 | 35.4550 | 139.6350 | 36.3332227973153 |
| 対象範囲南西端 | 35.4400 | 139.6200 | 36.4042758066905 |
| 対象範囲北東端 | 35.4700 | 139.6600 | 36.2199719311782 |

### 12.6 地域内のジオイド高の変化

横浜対象エリア内でも、
ジオイド高は約0.257 m変化する。

したがって、対象エリア全体に対して
単一の固定ジオイド高を使用する設計は採用しない。

各観測地点の緯度・経度から、
個別にジオイド高を計算する。

### 12.7 検証範囲の制約

10201地点の検証結果は、
サンプリングした地点についての結果である。

連続した地理領域全体の補間可能性を
数学的に証明したものではない。

また、ジオイド高の取得可能性は、
建物モデルや地形モデルの存在を保証しない。


## 13. メタデータ生成

### 13.1 生成ファイル

    data/metadata/geoid.json

### 13.2 生成スクリプト

    preprocessing/geoid/generate_metadata.py

### 13.3 実行方法

```bash
.venv/bin/python ../preprocessing/geoid/generate_metadata.py
```

### 13.4 メタデータの役割

メタデータには、使用するジオイドデータの
出典、仕様、完全性情報および検証結果を記録する。

バックエンドでは、初期化時のデータ検証に使用する。

また、他の開発者が同一データを取得できるようにする。

### 13.5 メタデータ構成

| キー | 内容 |
|---|---|
| schema_version | メタデータのスキーマバージョン |
| generated_at_utc | 生成日時 |
| dataset | データセット情報 |
| license | ライセンスと出典 |
| file | ファイル情報と完全性 |
| coordinate_reference_systems | 座標参照系 |
| height_conversion | 高さ変換仕様 |
| model_accuracy | モデルについて報告された精度 |
| grid | 格子仕様と統計 |
| target_area | 対象エリア |
| validation | 数値検証結果 |
| software | 検証時のソフトウェア情報 |
| limitations | データおよび検証に関する制約事項 |

スキーマバージョン：

    1

### 13.6 データセット情報

以下の情報を記録する。

- データセット名
- バージョン
- 元データファイル名
- 提供元
- 配布元
- ダウンロードURL
- 出典URL
- 説明資料URL

### 13.7 完全性情報

以下の情報を記録する。

- ファイル名
- 相対パス
- ファイルサイズ
- SHA-256

### 13.8 高さ変換情報

以下の情報を記録する。

- 楕円体高から標高への変換式
- 標高から楕円体高への変換式
- 高さの単位
- 補間方法
- 格子点の登録方式
- 欠損近傍の取り扱い

補間方法：

    bilinear

格子点の登録方式：

    point

欠損近傍の取り扱い：

    reject

### 13.9 検証情報

以下の検証結果を記録する。

- 配布元の参照値との比較
- 横浜対象エリアの検証
- 往復変換の検証
- 代表地点のジオイド高
- 検証許容誤差
- ネットワーク利用状態

### 13.10 生成時の注意

メタデータの生成日時は実行時刻に依存する。

同一データから再生成した場合でも、
JSONファイル全体が完全に同一になるとは限らない。

再現性の確認では、生成日時だけでなく、
データセット、SHA-256、座標参照系、
格子仕様および検証結果を比較する。

既存の正常なメタデータについては、
毎回再生成する必要はない。


## 14. 浮動小数点誤差と格子境界

### 14.1 外周境界

緯度・経度から格子座標への変換では、
浮動小数点演算による微小な誤差が生じる。

本来は格子範囲内である座標が、
計算誤差によって範囲外になる場合がある。

この問題に対して、格子座標単位で
1e-11の許容誤差を設定している。

### 14.2 内部整数境界

内部格子境界においても、
浮動小数点誤差によって異なるセルが
選択される場合がある。

NoData領域の境界では、
セル選択の違いが補間可能性に影響する。

そのため、整数に十分近い格子座標を
最も近い整数へ補正する。

### 14.3 セル選択規則

内部境界では以下のセルを選択する。

- 垂直境界：東側
- 水平境界：南側
- 内部格子点：南東側

外周の最終格子点については、
配列範囲を超えない内側のセルを選択する。

この規則はPhotoCycle独自の実装仕様である。

### 14.4 内部境界の検証結果

| 項目 | 修正前 | 修正後 |
|---|---:|---:|
| 検証地点数 | 11424 | 11424 |
| セル選択の不一致 | 27 | 0 |
| 無効地点の誤受理 | 4 | 0 |
| 有効地点の誤拒否 | 0 | 0 |

横浜対象エリア10201地点では、
修正前後で補間可能性の変化は確認されなかった。

### 14.5 検証スクリプト

```bash
.venv/bin/python ../preprocessing/geoid/check_grid_boundaries.py
```

```bash
.venv/bin/python ../preprocessing/geoid/check_boundary_interpolation.py
```

```bash
.venv/bin/python ../preprocessing/geoid/check_internal_boundaries.py
```

これらのスクリプトはデータを加工するためではなく、
補間アルゴリズムの正確性を検証するために使用する。

内部境界検証では、未補正のシミュレーション結果も
比較対象として出力される。

未補正シミュレーションに不一致が表示されることは、
修正後のRepositoryに不具合が残っていることを
直ちに意味しない。

修正後の予測と実際のRepositoryの結果を確認する。


## 15. 前処理スクリプト一覧

### 15.1 設定・データ取得

| ファイル | 役割 |
|---|---|
| config.py | データ取得元、期待値、パスなどの設定 |
| download.py | データ取得と既存ファイルの再利用 |
| verify_geoid.py | 完全性およびGeoTIFF構造の検証 |
| generate_metadata.py | 検証済みメタデータの生成 |

### 15.2 データ調査

| ファイル | 役割 |
|---|---|
| inspect_geoid.py | ジオイド高、参照値、PROJとの比較 |
| inspect_nodata.py | 有効格子点と補間セルの調査 |

### 15.3 実装検証

| ファイル | 役割 |
|---|---|
| check_repository.py | Repositoryの基本動作確認 |
| check_converter.py | 高さ変換の基本動作確認 |
| check_grid_boundaries.py | 格子外周の数値誤差調査 |
| check_boundary_interpolation.py | 外周境界における補間検証 |
| check_internal_boundaries.py | 内部整数境界とNoData判定の検証 |
| check_masked_inputs.py | MaskedArray入力の取り扱い確認 |
| check_nodata_boundaries.py | 有効セルと無効セルの境界検証 |
| check_concurrency.py | 並行処理の正確性と共有状態の確認 |

### 15.4 性能測定

| ファイル | 役割 |
|---|---|
| benchmark_performance.py | 初期化、単一地点、バッチ処理の速度測定 |
| benchmark_concurrency.py | スレッド数別の処理性能測定 |
| benchmark_memory.py | 初期化、処理中、反復処理のメモリ測定 |

合計17ファイルで構成する。

### 15.5 スクリプトの分類

通常の環境構築では、
データ取得および完全性検証を中心に実施する。

詳細な検証スクリプトやベンチマークは、
以下の場合に使用する。

- 補間アルゴリズムを変更した場合
- データセットを変更した場合
- 依存ライブラリを更新した場合
- 実行環境を変更した場合
- 性能の再評価が必要な場合

調査用スクリプトには、修正前の挙動を
再現するためのシミュレーションも含まれる。

各スクリプトの出力を目的に応じて解釈する。


## 16. 新規開発環境での再現手順

### 16.1 前提条件

以下の環境を使用する。

- Git
- Python 3.12
- PhotoCycleのリポジトリ
- backend/requirements.txt
- データ取得時のネットワーク接続

GitHub Codespacesでは、
既存のDevContainer設定を利用できる。

### 16.2 バックエンド環境の確認

PhotoCycleのルートディレクトリから実行する。

```bash
cd backend
```

```bash
.venv/bin/python --version
```

仮想環境がすでに構築されている場合は、
新しい仮想環境を作成する必要はない。

### 16.3 仮想環境が存在しない場合

backendディレクトリで実行する。

```bash
python3.12 -m venv .venv
```

```bash
.venv/bin/python -m pip install --upgrade pip
```

```bash
.venv/bin/python -m pip install -r requirements.txt
```

```bash
.venv/bin/python -m pip check
```

### 16.4 ジオイドデータの取得

```bash
.venv/bin/python ../preprocessing/geoid/download.py
```

### 16.5 データの完全性検証

```bash
.venv/bin/python ../preprocessing/geoid/verify_geoid.py
```

### 16.6 メタデータの確認

```bash
ls -lh ../data/metadata/geoid.json
```

正常なメタデータがGitから取得されている場合は、
再生成する必要はない。

メタデータが存在しない場合や、
意図的に検証情報を更新する場合は以下を実行する。

```bash
.venv/bin/python ../preprocessing/geoid/generate_metadata.py
```

### 16.7 補間精度の確認

```bash
.venv/bin/python ../preprocessing/geoid/inspect_geoid.py
```

### 16.8 Repositoryの基本動作確認

```bash
.venv/bin/python ../preprocessing/geoid/check_repository.py
```

### 16.9 Converterの基本動作確認

```bash
.venv/bin/python ../preprocessing/geoid/check_converter.py
```

### 16.10 ジオイド関連テスト

```bash
.venv/bin/python -m pytest tests/test_geoid_*.py tests/test_vertical_datum_*.py tests/test_numeric_validation.py tests/test_masked_numeric_inputs.py -q
```

### 16.11 CI相当テスト

```bash
.venv/bin/python -m pytest -m "not integration" -q
```

実データを必要とするintegrationテストは除外される。

### 16.12 バックエンド全体のテスト

```bash
.venv/bin/python -m pytest -q
```

全テストを実行するためには、
ジオイドデータだけでなく、PLATEAUの処理済み建物モデル、
天体暦データなども準備する必要がある。

それぞれのデータ取得手順については、
関連ドキュメントを参照する。

### 16.13 再現性に関する確認状況

既存のCodespaces環境では、
データの再利用、完全性検証、依存関係確認、
自動テストの正常終了を確認している。

完全な新規Codespaces環境での
一連の再構築については、今後確認する。


## 17. Git管理方針

### 17.1 Git管理対象

以下のファイルをGitで管理する。

- 前処理スクリプト
- バックエンド実装
- 自動テスト
- メタデータ
- 技術ドキュメント
- 依存ライブラリ設定

具体的な対象：

    preprocessing/geoid/
    data/metadata/geoid.json
    backend/src/model/vertical_datum.py
    backend/src/repository/geoid_repository.py
    backend/src/utils/numeric_validation.py
    backend/src/utils/vertical_datum.py
    backend/src/config/settings.py
    backend/tests/
    docs/vertical_datum_engine.md
    docs/geoid_preprocessing.md
    docs/geoid_benchmark.md

### 17.2 Git管理対象外

以下はGitで管理しない。

- 元のGeoTIFF
- ダウンロード中の一時ファイル
- Python仮想環境
- Pythonキャッシュ
- pytestキャッシュ
- ローカル環境設定
- APIキーなどの機密情報

元データ：

    data/raw/geoid/jp_gsi_gsigeo2011.tif

既存の.gitignoreにおける以下の設定によって
管理対象外となる。

    /data/raw/

### 17.3 管理対象外の確認

backendディレクトリから実行する。

```bash
git check-ignore -v ../data/raw/geoid/jp_gsi_gsigeo2011.tif
```

期待される結果：

    .gitignore:21:/data/raw/ ...

行番号は.gitignoreの変更によって異なる場合がある。

### 17.4 メタデータの確認

```bash
git check-ignore -v ../data/metadata/geoid.json
```

正常な場合は、無視ルールが表示されない。

git check-ignoreは、対象が無視されていない場合に
終了コード1を返すことがある。

これは必ずしも異常終了を意味しない。

### 17.5 リポジトリ全体の確認

```bash
git -C .. ls-files --others --exclude-standard
```

```bash
git status --short
```

```bash
git diff --check
```

git diff --checkは、通常の実行では
未追跡ファイルの内容を検査しない。

コミット前には、ステージング後の差分についても
確認する必要がある。

### 17.6 管理方針の理由

元のGeoTIFFは約418 KiBであり、
単体では大容量ファイルではない。

ただし、PhotoCycle全体で元データとソースコードを
分離する方針を維持するため、Git管理対象外とする。

取得元と完全性情報をコードおよびメタデータに
記録することで、データの再取得を可能にする。


## 18. オフライン利用

### 18.1 ネットワークが必要な処理

以下の処理ではネットワーク接続が必要になる場合がある。

- 初回のGeoTIFF取得
- Pythonライブラリのインストール
- 外部の説明資料の取得

### 18.2 オフラインで実行可能な処理

必要なファイルとライブラリが存在する場合、
以下の処理はネットワーク接続なしで実行できる。

- ファイルの完全性検証
- GeoTIFFの構造検証
- ジオイド高の補間
- 標高と楕円体高の変換
- ローカルグリッドを指定したPROJとの比較
- ジオイド関連の自動テスト

### 18.3 バックエンドでの利用

GeoidRepositoryは初期化時に
ローカルのGeoTIFFを読み込む。

観測地点ごとの補間処理で、
外部のジオイドAPIを呼び出す必要はない。

これにより、ネットワーク遅延や
外部サービスの利用制限に依存しない。

ただし、PhotoCycle全体がオフラインで利用可能になる
ことを意味するものではない。


## 19. トラブルシューティング

### 19.1 GeoTIFFが存在しない

確認：

```bash
ls -lh ../data/raw/geoid/
```

対処：

```bash
.venv/bin/python ../preprocessing/geoid/download.py
```

### 19.2 SHA-256が一致しない

考えられる原因：

- ダウンロード中の通信障害
- ファイルの破損
- 別バージョンのデータ
- 配布ファイルの更新
- 誤ったファイルの配置

対処方針：

1. ファイルサイズを確認する。
2. SHA-256を確認する。
3. 取得元とデータセットのバージョンを確認する。
4. 必要に応じて正常なファイルを再取得する。

検証を通過させるためだけに、
期待されるSHA-256を変更してはならない。

### 19.3 メタデータが存在しない

確認：

```bash
ls -lh ../data/metadata/geoid.json
```

必要な場合は再生成する。

```bash
.venv/bin/python ../preprocessing/geoid/generate_metadata.py
```

### 19.4 Rasterioなどを読み込めない

仮想環境と依存関係を確認する。

```bash
.venv/bin/python -m pip check
```

```bash
.venv/bin/python -c "import numpy, rasterio, pyproj; print(numpy.__version__, rasterio.__version__, pyproj.__version__)"
```

必要なライブラリが存在しない場合は、
requirements.txtからインストールする。

### 19.5 GeoidCoverageErrorが発生する

考えられる原因：

- 対象地点が格子範囲外に存在する。
- NoData領域に存在する。
- 4近傍に無効な格子点が存在する。
- 緯度と経度を逆に指定している。

入力値と対象地点の地理的位置を確認する。

ジオイド高を0として処理を継続してはならない。

### 19.6 PROJとの比較が失敗する

確認項目：

- 同一のGeoTIFFを使用しているか。
- ファイルの完全性が確認されているか。
- PROJの変換方向が正しいか。
- 経度と緯度の順序が正しいか。
- 別のジオイドモデルを自動選択していないか。
- NoData領域や格子境界を比較していないか。

NoData判定については、
PhotoCycleとPROJで異なる規則を採用する場合がある。

### 19.7 全体テストが失敗する

ジオイド関連のテストだけでなく、
既存のPLATEAUおよび天体暦データが
準備されているか確認する。

外部データを必要としないテストは、
以下のコマンドで実行できる。

```bash
.venv/bin/python -m pytest -m "not integration" -q
```

### 19.8 Starletteの警告

検証時には以下の非推奨警告が発生している。

    StarletteDeprecationWarning:
    Using httpx with starlette.testclient is deprecated;
    install httpx2 instead.

現段階では既存の依存関係を維持している。

ジオイドデータの取得や補間処理に関する
検証失敗ではない。

今後の依存ライブラリ更新時に対応を検討する。


## 20. データセット更新時の手順

ジオイドデータを更新する場合は、
単純にGeoTIFFを置き換えるだけでは不十分である。

以下の手順で検討する。

1. 新しいデータセットの仕様を確認する。
2. PLATEAUとの鉛直基準の適合性を確認する。
3. データ取得元とライセンスを確認する。
4. 新しいファイルの完全性情報を取得する。
5. 座標参照系と格子仕様を確認する。
6. NoData領域を調査する。
7. 横浜対象エリアの補間可能性を確認する。
8. 参照値との比較を実施する。
9. 独立した補間実装との比較を実施する。
10. Repositoryの対応状況を確認する。
11. メタデータを更新する。
12. 単体テストと統合テストを実行する。
13. 性能とメモリ使用量を再測定する。
14. 技術ドキュメントを更新する。

現在のRepositoryはGSIGEO2011の
特定のファイル仕様と完全性情報を前提としている。

任意のジオイドモデルをそのまま読み込める
汎用Repositoryとしては実装していない。


## 21. 最終検証結果

### 21.1 データ検証

| 項目 | 結果 |
|---|---|
| ファイルサイズ | PASS |
| SHA-256 | PASS |
| GeoTIFF構造 | PASS |
| 既存データの再利用 | PASS |
| 配布元参照値との比較 | PASS |
| PROJとの比較 | PASS |
| 横浜対象エリア検証 | PASS |
| NoData領域検証 | PASS |
| 外周境界検証 | PASS |
| 内部境界検証 | PASS |

### 21.2 自動テスト

| 項目 | 結果 |
|---|---:|
| 鉛直基準変換関連 | 863 passed |
| バックエンド全体 | 1269 passed |
| CI相当テスト | 977 passed |
| CI相当テストの除外 | 292 |
| 失敗件数 | 0 |

### 21.3 依存関係

pip check：

    No broken requirements found.

### 21.4 Git管理

元のGeoTIFFがGit管理対象外であり、
メタデータおよび前処理スクリプトが
Git管理可能であることを確認している。


## 22. 制約事項と今後の課題

### 22.1 鉛直基準の適合性

GSIGEO2011と対象PLATEAUデータとの
鉛直基準の適合性は最終確定していない。

### 22.2 モデル自体の物理精度

配布元の説明では約0.018 mの標準偏差が
報告されている。

これはすべての地点における絶対誤差の上限ではない。

### 22.3 水平座標参照系

WGS84とJGD2011を近似的に扱っている。

厳密な測地系間変換や座標時点の補正は
現在の前処理では実施していない。

### 22.4 NoData領域

海上などの補間不能領域については、
現在のジオイドモデルだけでは対応できない場合がある。

### 22.5 新規環境での再現性

既存環境での検証は完了しているが、
完全な新規環境での再構築は未検証である。

### 22.6 CIおよび本番環境

CI相当テストはローカル環境で成功している。

今回の変更に対する実際のGitHub Actionsの結果、
本番環境およびAPI統合後の負荷は未確認である。


## 23. 関連ドキュメント

- vertical_datum_engine.md
- geoid_benchmark.md
- plateau_preprocessing.md
- astronomy_engine.md
- astronomy_benchmark.md
- visibility_engine.md
- backend_runtime.md


## 24. 参考資料

国土地理院：

https://www.gsi.go.jp/

OSGeo PROJ-data：

https://github.com/OSGeo/PROJ-data

GSIGEO2011配布データ：

https://cdn.proj.org/jp_gsi_gsigeo2011.tif

PROJ-dataカタログ：

https://cdn.proj.org/files.geojson

日本のジオイドデータに関する説明資料：

https://raw.githubusercontent.com/OSGeo/PROJ-data/master/jp_gsi/jp_gsi_README.txt

CC BY 4.0：

https://creativecommons.org/licenses/by/4.0/

PROJ：

https://proj.org/

PyProj：

https://pyproj4.github.io/pyproj/stable/

Rasterio：

https://rasterio.readthedocs.io/

NumPy：

https://numpy.org/

Project PLATEAU：

https://www.mlit.go.jp/plateau/


## 25. まとめ

PhotoCycleでは、GSIGEO2011のGeoTIFFを
ローカルデータとして取得し、
完全性およびデータ構造を検証したうえで利用する。

元データを独自形式へ変換することなく、
NumPyによる双線形補間を実施する。

データ取得元、ファイルの完全性情報、
検証結果および実行環境を記録することで、
再現可能なデータ管理を目指す。

今後の天体可視性統合工程では、
鉛直基準の適合性を確認したうえで、
天体計算エンジンとRaycastingエンジンを接続する。
# PhotoCycle 鉛直基準変換エンジン 技術仕様書

## 1. 概要

### 1.1 実装目的

PhotoCycleでは、太陽および月の位置を計算する天体計算エンジンと、
PLATEAUの3D都市モデルを利用したRaycastingエンジンを組み合わせ、
撮影地点から天体を観測できるかどうかを判定する。

しかし、両エンジンが使用する高さの基準は異なる。

- 天体計算エンジン：楕円体高
- PLATEAU建物モデル：標高を基準とした高さ

異なる高さの基準を区別せずに処理すると、観測地点と建物モデルの
位置関係に誤差が生じ、建物による天体の遮蔽判定を誤る可能性がある。

そこで、国土地理院のジオイドモデルGSIGEO2011を利用し、
楕円体高と標高を相互変換する鉛直基準変換エンジンを実装した。

### 1.2 実装範囲

本エンジンは以下の機能を提供する。

- ジオイドデータの完全性検証
- ジオイドデータの読み込みと常駐管理
- 双線形補間による任意地点のジオイド高計算
- 楕円体高から標高への変換
- 標高から楕円体高への変換
- 複数地点の一括変換
- 入力値の厳密な検証
- データ範囲外およびNoData領域の検出
- 浮動小数点誤差を考慮した格子境界処理
- 初期化後の並行読み取り処理

本エンジンは独立したバックエンド内部モジュールである。

現段階ではFastAPIのエンドポイントおよび天体可視性統合サービスへの
接続は行っていない。


## 2. 鉛直基準変換の数学的原理

### 2.1 楕円体高

楕円体高（Ellipsoidal Height）は、地球の形状を近似した
基準楕円体から測定した高さである。

本ドキュメントでは楕円体高を h とする。

GNSSによる測位や、Skyfieldの観測地点設定などで使用される。

### 2.2 標高

標高は、重力に関連する鉛直基準に基づく高さである。

本ドキュメントでは標高を H とする。

日本の標高データや、対象とするPLATEAU建物モデルの高さを扱う際に
使用する。

ただし、実際のPLATEAUデータの鉛直基準とジオイドモデルの
適合性については、データの作成時期および仕様の確認が必要である。

### 2.3 ジオイド高

ジオイド高（Geoid Undulation）は、基準楕円体に対する
ジオイドの高さを表す。

本ドキュメントではジオイド高を N とする。

ジオイド高は地理的位置によって異なるため、一定値として
扱うことはできない。

### 2.4 高さの変換式

楕円体高、標高、ジオイド高の関係は以下の式で表される。

    h = H + N

楕円体高から標高への変換：

    H = h - N

標高から楕円体高への変換：

    h = H + N

すべての高さの単位はメートルとする。

### 2.5 横浜における変換例

観測地点：

- 緯度：35.4549
- 経度：139.6314
- ジオイド高：36.3531849870862 m

標高10 mを楕円体高に変換する場合：

    h = 10 + 36.3531849870862
      = 46.3531849870862 m

楕円体高50 mを標高に変換する場合：

    H = 50 - 36.3531849870862
      = 13.6468150129138 m

この地点では、両者の高さの基準に約36.35 mの差が存在する。

高さの基準を区別せずにRaycastingを実施した場合、
観測地点の鉛直方向の位置に大きな誤差が生じる可能性がある。


## 3. 座標参照系

### 3.1 使用する座標参照系

| 用途 | EPSGコード |
|---|---|
| WGS84地理座標（2次元） | EPSG:4326 |
| JGD2011地理座標（2次元） | EPSG:6668 |
| JGD2011地理座標（3次元） | EPSG:6667 |
| JGD2011鉛直座標 | EPSG:6695 |
| JGD2011複合座標参照系 | EPSG:6697 |
| JGD2011平面直角座標系第IX系 | EPSG:6677 |

### 3.2 水平座標と鉛直座標の分離

PhotoCycleの建物モデルでは、水平座標を平面直角座標系第IX系に
変換した後、ローカル原点からの相対座標を使用する。

EPSG:6677は水平座標参照系であり、鉛直基準の変換を
自動的に実施するものではない。

そのため、高さの変換はVerticalDatumConverterによって
明示的に行う。

### 3.3 WGS84とJGD2011の扱い

現在の実装では、アプリケーションから入力されるWGS84の緯度・経度を、
JGD2011の緯度・経度と近似的に同一として扱う。

厳密な測地系間変換や座標時点の補正は実施していない。

測量用途など、より高い絶対位置精度を必要とする場合には、
水平座標参照系と座標時点の取り扱いを再検討する必要がある。


## 4. ジオイドデータ仕様

### 4.1 データセット

- データセット：GSIGEO2011
- 元データのバージョン：Ver.2.1
- 提供元：国土地理院
- 配布元：OSGeo PROJ-data
- ファイル名：jp_gsi_gsigeo2011.tif
- ファイル形式：GeoTIFF
- ライセンス：CC BY 4.0

配布URL：

https://cdn.proj.org/jp_gsi_gsigeo2011.tif

配布データの説明：

https://raw.githubusercontent.com/OSGeo/PROJ-data/master/jp_gsi/jp_gsi_README.txt

### 4.2 ファイルの完全性

ファイルサイズ：

    428043 bytes

SHA-256：

    1b17b754224e1a7ffc8e281591bb33840832b2a04876c51ce50959181b4102e5

Repositoryは、読み込み時にファイルサイズとSHA-256を検証する。

### 4.3 格子仕様

| 項目 | 値 |
|---|---|
| 幅 | 1201 |
| 高さ | 1800 |
| バンド数 | 1 |
| データ型 | float32 |
| 経度方向の格子間隔 | 0.025度 |
| 緯度方向の格子間隔 | 0.0166666666667度 |
| NoData値 | -32768.0 |
| ピクセル登録方式 | Point |
| 高さの単位 | metre |
| 地理座標参照系 | EPSG:6667 |
| 鉛直座標参照系 | EPSG:6695 |

### 4.4 格子点の統計

| 項目 | 値 |
|---|---:|
| 全格子点数 | 2161800 |
| 有効格子点数 | 162782 |
| 無効格子点数 | 1999018 |
| 有効格子点の割合 | 約7.53% |
| 最小ジオイド高 | 16.47949981689453 m |
| 最大ジオイド高 | 50.83620071411133 m |
| 平均ジオイド高 | 34.96540576395683 m |

双線形補間に必要な4近傍がすべて有効な補間セルは159869個である。

有効格子点数と有効補間セル数は異なる指標である。

### 4.5 モデルの精度

配布元の説明では、元のジオイドモデルについて、
GNSS水準測量地点との適合に関する標準偏差として
約0.018 mが報告されている。

これは任意の地点における絶対誤差の上限ではない。

また、実装の補間計算誤差とジオイドモデル自体の物理的精度は
区別して評価する必要がある。


## 5. アーキテクチャ

### 5.1 ディレクトリ構成

    backend/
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
        その他の検証・ベンチマークスクリプト

### 5.2 モジュールの責務

| モジュール | 責務 |
|---|---|
| settings.py | データパスの管理 |
| model/vertical_datum.py | データモデルの定義 |
| geoid_repository.py | データ読み込み、完全性検証、補間 |
| numeric_validation.py | 数値入力の厳密な検証 |
| utils/vertical_datum.py | 高さの基準変換 |

### 5.3 処理の依存関係

```mermaid
flowchart TD
    A[Settings] --> B[GeoidRepository]
    C[GeoTIFF] --> B
    D[Metadata JSON] --> B
    E[Numeric Validation] --> B
    B --> F[VerticalDatumConverter]
    E --> F
    F --> G[HeightConversionResult]
    G --> H[Astronomy Engine]
    G --> I[Raycasting Engine]
```

Astronomy EngineおよびRaycasting Engineへの接続は
今後の統合工程で実施する。


## 6. データモデル

実装ファイル：

    backend/src/model/vertical_datum.py

### 6.1 HeightReference

入力された高さの基準を表す列挙型である。

| 定数 | 値 | 意味 |
|---|---|---|
| ELLIPSOID | ellipsoid | 楕円体高 |
| ORTHOMETRIC | orthometric | 標高 |

高さの基準を明示することで、異なる基準の高さを
誤って使用することを防ぐ。

### 6.2 GeoidInfo

検証済みジオイドデータの情報を保持する。

| フィールド | 型 | 内容 |
|---|---|---|
| dataset | str | データセット名 |
| version | str | バージョン |
| provider | str | データ提供元 |
| filename | str | ファイル名 |
| size_bytes | int | ファイルサイズ |
| sha256 | str | SHA-256 |
| geographic_crs | str | 地理座標参照系 |
| vertical_crs | str | 鉛直座標参照系 |
| compound_crs | str | 複合座標参照系 |
| width | int | 格子の幅 |
| height | int | 格子の高さ |
| longitude_resolution_deg | float | 経度方向の格子間隔 |
| latitude_resolution_deg | float | 緯度方向の格子間隔 |
| west | float | 西端 |
| south | float | 南端 |
| east | float | 東端 |
| north | float | 北端 |
| nodata | float | NoData値 |
| valid_cells | int | 有効格子点数 |
| reported_standard_deviation_m | float | 報告された標準偏差 |

以下のプロパティを提供する。

- total_cells
- invalid_cells
- valid_ratio

### 6.3 HeightConversionResult

1地点における鉛直基準変換結果を保持する。

| フィールド | 型 | 内容 |
|---|---|---|
| latitude | float | 緯度 |
| longitude | float | 経度 |
| ellipsoid_height_m | float | 楕円体高 |
| orthometric_height_m | float | 標高 |
| geoid_height_m | float | ジオイド高 |
| input_reference | HeightReference | 入力された高さの基準 |
| geoid_model | str | ジオイドモデル名 |
| geoid_version | str | モデルのバージョン |
| geographic_crs | str | 地理座標参照系 |
| vertical_crs | str | 鉛直座標参照系 |

GeoidInfoおよびHeightConversionResultには
frozen=Trueおよびslots=Trueを指定している。

これにより、生成後のフィールドの変更を防ぎ、
インスタンスのメモリ使用量を抑える。


## 7. GeoidRepository

実装ファイル：

    backend/src/repository/geoid_repository.py

### 7.1 責務

GeoidRepositoryは、ジオイドデータの読み込みと補間計算を担当する。

高さの基準変換そのものはVerticalDatumConverterが担当する。

### 7.2 公開インターフェース

| メソッド・プロパティ | 内容 |
|---|---|
| GeoidRepository(grid_path, metadata_path) | インスタンス生成 |
| load() | データ検証と読み込み |
| is_loaded | 読み込み状態 |
| info | GeoidInfoの取得 |
| array_memory_bytes | 常駐配列のバイト数 |
| get_geoid_height(latitude, longitude) | 単一地点の補間 |
| get_geoid_heights(latitudes, longitudes) | 複数地点の補間 |

get_geoid_heightはfloatを返す。

get_geoid_heightsはfloat64のNumPy配列を返す。

### 7.3 初期化処理

初期化時には、以下の検証と処理を行う。

1. メタデータファイルの読み込み
2. メタデータのスキーマ確認
3. データセット名とバージョンの確認
4. 座標参照系の確認
5. ファイルサイズの確認
6. SHA-256の確認
7. GeoTIFF形式の確認
8. 格子サイズとバンド数の確認
9. データ型とNoData値の確認
10. 格子間隔および座標変換情報の確認
11. ジオイド高配列の読み込み
12. 有効格子点マスクの生成
13. 有効格子点数の確認
14. 読み取り専用配列の設定
15. GeoidInfoの生成と読み込み状態の確定

検証に失敗した場合は、不正なデータを使用して処理を継続しない。

正常に読み込まれたRepositoryに対するload()の再実行では、
読み込み済みデータを再利用する。

### 7.4 メモリ管理

ジオイド高配列にはfloat32を使用する。

有効格子点マスクにはboolを使用する。

常駐配列の理論サイズ：

    2161800 * (4 + 1)
    = 10809000 bytes
    = 約10.308 MiB

補間計算では必要な値をfloat64に変換して演算する。

元のデータ精度を維持しながら、常駐メモリを削減する。

補間処理のたびにGeoTIFFを読み込むことはしない。


## 8. 双線形補間アルゴリズム

### 8.1 格子座標への変換

緯度・経度をGeoTIFFの逆アフィン変換によって
格子座標に変換する。

逆アフィン変換の係数をa、b、c、d、e、fとした場合：

    column = a * longitude + b * latitude + c - 0.5
    row    = d * longitude + e * latitude + f - 0.5

0.5の減算は、ピクセル境界基準の座標を
格子点中心基準の座標に変換するために必要となる。

### 8.2 近傍格子点の選択

格子座標をcolumn、rowとする。

通常の内部セルでは以下のように近傍格子点を決定する。

    column0 = floor(column)
    row0    = floor(row)

    column1 = column0 + 1
    row1    = row0 + 1

補間位置の相対座標：

    u = column - column0
    v = row - row0

外周の最終格子点については、配列範囲を超えないように
column0およびrow0を調整する。

### 8.3 双線形補間

4近傍のジオイド高を以下のように定義する。

    N00 = values[row0, column0]
    N10 = values[row0, column1]
    N01 = values[row1, column0]
    N11 = values[row1, column1]

補間結果：

    N = (1-u)(1-v)N00
      + u(1-v)N10
      + (1-u)vN01
      + uvN11

この計算をNumPyによってベクトル化し、
複数地点に対して一括実行する。

### 8.4 補間処理の流れ

```mermaid
flowchart TD
    A[緯度・経度] --> B[数値入力検証]
    B --> C[逆アフィン変換]
    C --> D{格子範囲内か}
    D -->|No| E[GeoidCoverageError]
    D -->|Yes| F[外周座標の補正]
    F --> G[内部整数境界の補正]
    G --> H[4近傍格子点の選択]
    H --> I{4近傍がすべて有効か}
    I -->|No| E
    I -->|Yes| J[双線形補間]
    J --> K[ジオイド高を返す]
```


## 9. 格子境界とNoData処理

### 9.1 外周境界の浮動小数点誤差

地理座標から格子座標への変換では、
浮動小数点演算によって微小な誤差が生じる。

例えば、本来0となるべき格子座標が、
負の微小値になる場合がある。

この誤差によって有効な境界地点を拒否しないよう、
以下の許容誤差を設定する。

    GRID_BOUNDARY_TOLERANCE = 1e-11

単位はメートルや角度ではなく格子座標である。

許容誤差を含めて範囲内と判定された座標は、
格子の有効範囲にクリップする。

許容誤差を超えて範囲外となる座標は拒否する。

範囲外のデータに対する外挿は実施しない。

### 9.2 内部整数境界の浮動小数点誤差

格子内部の整数境界においても、
浮動小数点誤差によって誤ったセルが選択される可能性がある。

実データを使用した検証では、以下の例が確認された。

期待される格子座標：

    row = 1054.0

実際に計算された格子座標：

    row = 1053.999999999999773

この状態でfloorを実行すると1053となり、
本来選択すべき1054とは異なる行が選択される。

NoData領域との境界では、この差によって
無効な地点を誤って受理する可能性がある。

### 9.3 内部整数境界の補正

整数に十分近い格子座標については、
最も近い整数に補正する。

処理の概念は以下のとおりである。

```python
nearest = np.rint(coordinates)

coordinates = np.where(
    np.abs(coordinates - nearest) <= tolerance,
    nearest,
    coordinates,
)
```

許容誤差は外周境界と同じ1e-11を使用する。

許容誤差を超える座標については、元の値を維持する。

この補正は実際の位置を一般的な格子点に丸めるためのものではなく、
浮動小数点演算による微小な誤差を除去するためのものである。

### 9.4 内部境界のセル選択方針

内部格子境界では以下の規則を使用する。

- 垂直境界：東側のセル
- 水平境界：南側のセル
- 内部格子点：南東側のセル

これは格子座標にfloorを適用することに対応する。

外周の最終格子点では配列範囲を超えないように、
内側のセルを使用する。

このセル選択規則はPhotoCycleの実装仕様であり、
すべての外部GISライブラリが同じNoData判定を行うことを
保証するものではない。

### 9.5 NoData処理

双線形補間では、選択した4近傍の格子点が
すべて有効であることを要求する。

以下の場合は補間を実施しない。

- NoData値を含む
- マスクされた格子点を含む
- 非有限値を含む

補間係数が0となる近傍格子点についても、
有効であることを要求する。

有効な近傍だけを使用した補間や、
最近傍格子点による代替処理は行わない。

これは、欠損データから推測した高さを
正確な変換結果として返さないための保守的な設計である。

### 9.6 内部境界の修正結果
以下の表は、実データの格子座標を使用した
セル選択アルゴリズムの修正前後の比較結果である。

修正後のRepositoryについても、全11424地点で
期待される有効性判定との一致を確認した。

セル選択の比較結果と、Repositoryの実際の
有効性判定の検証結果は区別して扱う。
実データを使用した内部境界検証：

| 項目 | 修正前 | 修正後 |
|---|---:|---:|
| 検証地点数 | 11424 | 11424 |
| セル選択の不一致 | 27 | 0 |
| 無効地点の誤受理 | 4 | 0 |
| 有効地点の誤拒否 | 0 | 0 |

境界から正負1e-6格子単位だけ離れた地点についても、
合計11424地点でセル選択と有効性判定を検証した。

修正による不一致は確認されなかった。

横浜対象エリア10201地点では、
修正前後で有効性判定の変化は確認されなかった。


## 10. VerticalDatumConverter

実装ファイル：

    backend/src/utils/vertical_datum.py

### 10.1 責務

VerticalDatumConverterは、GeoidRepositoryから取得した
ジオイド高を利用し、高さの基準変換を実施する。

ジオイドデータの読み込みや補間の詳細は
GeoidRepositoryに委譲する。

### 10.2 公開インターフェース

| メソッド・プロパティ | 内容 |
|---|---|
| VerticalDatumConverter(repository) | インスタンス生成 |
| geoid_info | ジオイドデータ情報 |
| convert(latitude, longitude, height_m, reference) | 単一地点の変換 |
| convert_many(latitudes, longitudes, heights_m, reference) | 複数地点の変換 |
| ellipsoid_to_orthometric(latitude, longitude, ellipsoid_height_m) | 楕円体高から標高 |
| orthometric_to_ellipsoid(latitude, longitude, orthometric_height_m) | 標高から楕円体高 |

convertはHeightConversionResultを返す。

convert_manyはHeightConversionResultのリストを返す。

ellipsoid_to_orthometricおよびorthometric_to_ellipsoidは
変換後の高さをfloatとして返す。

### 10.3 単一地点の変換処理

1. 高さの基準を検証する。
2. 緯度・経度・高さを検証する。
3. GeoidRepositoryからジオイド高を取得する。
4. 指定された高さの基準に応じて変換する。
5. 計算結果が有限値であることを確認する。
6. HeightConversionResultを生成する。

### 10.4 バッチ変換処理

複数地点の変換では、緯度・経度・高さを
それぞれ1次元配列として受け取る。

すべての配列の形状は一致している必要がある。

1回のバッチ処理で指定できる高さの基準は1種類とする。

ジオイド高の取得と高さの加減算は、
NumPyによってベクトル化する。

変換結果は入力地点と同じ順序で返す。

現在の実装では、バッチ内のすべての地点が正常であることを
要求する。

1地点でも無効な入力やNoData領域が存在する場合は、
バッチ全体を例外として終了する。

部分的な成功結果は返さない。


## 11. 入力値検証と例外処理

### 11.1 数値検証モジュール

実装ファイル：

    backend/src/utils/numeric_validation.py

以下の関数を提供する。

- validate_real_scalar(value, name)
- validate_real_array(values, name)

PythonおよびNumPyの実数値を検証し、
計算に利用可能な有限値へ正規化する。

### 11.2 拒否する入力

以下の入力は拒否する。

- boolおよびnumpy.bool_
- 文字列
- 複素数
- None
- NaN
- 正または負の無限大
- MaskedArray
- 空の配列
- 2次元以上の配列
- 変換不可能なオブジェクト

MaskedArrayについては、実際にマスクされた要素が存在しない場合も
拒否する。

すでにNumPyによって数値型へ変換された入力については、
変換前の型情報を復元できない場合がある。

### 11.3 地理座標の範囲

緯度：

    -90 <= latitude <= 90

経度：

    -180 <= longitude <= 180

この範囲内であっても、ジオイドデータの補間可能範囲外であれば
GeoidCoverageErrorを発生させる。

### 11.4 高さの検証

高さは有限な実数値であることを要求する。

負の高さも許容する。

物理的に妥当な観測地点の高さの範囲については、
今後のサービス層またはAPI層で別途制約を設ける。

### 11.5 例外の分類

| 例外 | 主な発生条件 |
|---|---|
| ValueError | 不正な数値、配列形状、基準指定、非有限値 |
| GeoidCoverageError | 格子範囲外、無効な近傍格子点 |
| RuntimeError | 未初期化状態など |
| FileNotFoundError | 必要なデータファイルが存在しない場合 |

データ破損やメタデータ不整合などの初期化エラーも、
正常な変換結果として処理しない。

GeoidCoverageErrorはValueErrorを継承する。

個別に捕捉する場合は、ValueErrorより先に捕捉する。

バッチ処理の範囲外およびNoDataエラーでは、
該当する入力インデックスを例外メッセージに含める。

ただし、複数種類の異常が同時に存在する場合に、
常に入力順で最初の異常が報告されるとは限らない。


## 12. 並行処理とメモリ管理

### 12.1 Repositoryの共有

GeoidRepositoryは、アプリケーション起動時に
1回だけ初期化し、複数の処理から共有する設計とする。

ジオイド高配列と有効格子点マスクは読み取り専用とする。

初期化後の補間処理では、共有配列を変更しない。

### 12.2 スレッド安全性

初期化済みRepositoryおよびConverterについて、
複数スレッドからの並行読み取り処理を検証した。

正常入力と異常入力が混在する場合についても、
数値結果および共有データの状態を確認した。

検証範囲内では、逐次処理との数値不一致や
共有データの変更は確認されなかった。

ただし、load()を複数スレッドから同時に実行することは
サポート対象としていない。

### 12.3 Lockの取り扱い

初期化後のRepositoryおよびConverterに対して、
追加のLockは導入しない。

既存のRaycastingエンジンが使用するLockとは
独立した設計判断である。

### 12.4 内部並列化

現在のCodespaces環境におけるベンチマークでは、
大規模なバッチ処理を複数スレッドに分割しても、
明確なスループット改善は確認されなかった。

そのため、エンジン内部にはThreadPoolExecutorを導入しない。

複数地点を処理する場合は、原則としてNumPyによる
ベクトル化されたバッチ処理を使用する。

### 12.5 メモリ管理方針

- ジオイドデータは初期化時に読み込む。
- 共有配列は読み取り専用とする。
- 元データはfloat32で保持する。
- 補間演算にはfloat64を使用する。
- 処理結果の無制限なキャッシュは導入しない。
- 処理ごとの強制的なガベージコレクションは行わない。

API統合後の並行リクエスト性能およびメモリ使用量については、
別途検証する。


## 13. 利用方法

以下のコード例はbackendディレクトリを基準とする。

### 13.1 初期化

```python
from src.config.settings import get_settings
from src.repository.geoid_repository import GeoidRepository
from src.utils.vertical_datum import VerticalDatumConverter

settings = get_settings()

repository = GeoidRepository(
    grid_path=settings.geoid_grid_path,
    metadata_path=settings.geoid_metadata_path,
)

repository.load()

converter = VerticalDatumConverter(repository)
```

### 13.2 ジオイド高の取得

```python
geoid_height = repository.get_geoid_height(
    latitude=35.4549,
    longitude=139.6314,
)

print(geoid_height)
```

期待される値：

    約36.3531849870862

### 13.3 標高から楕円体高への変換

```python
ellipsoid_height = converter.orthometric_to_ellipsoid(
    latitude=35.4549,
    longitude=139.6314,
    orthometric_height_m=10.0,
)

print(ellipsoid_height)
```

期待される値：

    約46.3531849870862

### 13.4 楕円体高から標高への変換

```python
orthometric_height = converter.ellipsoid_to_orthometric(
    latitude=35.4549,
    longitude=139.6314,
    ellipsoid_height_m=50.0,
)

print(orthometric_height)
```

期待される値：

    約13.6468150129138

### 13.5 詳細な変換結果の取得

```python
from src.model.vertical_datum import HeightReference

result = converter.convert(
    latitude=35.4549,
    longitude=139.6314,
    height_m=10.0,
    reference=HeightReference.ORTHOMETRIC,
)

print(result.orthometric_height_m)
print(result.ellipsoid_height_m)
print(result.geoid_height_m)
print(result.geoid_model)
print(result.input_reference)
```

### 13.6 複数地点の一括変換

```python
import numpy as np

latitudes = np.array([
    35.4549,
    35.4550,
    35.4600,
])

longitudes = np.array([
    139.6314,
    139.6350,
    139.6400,
])

heights = np.array([
    10.0,
    15.0,
    20.0,
])

results = converter.convert_many(
    latitudes=latitudes,
    longitudes=longitudes,
    heights_m=heights,
    reference=HeightReference.ORTHOMETRIC,
)

for result in results:
    print(
        result.latitude,
        result.longitude,
        result.ellipsoid_height_m,
    )
```

### 13.7 例外処理

```python
from src.repository.geoid_repository import GeoidCoverageError

try:
    result = converter.convert(
        latitude=0.0,
        longitude=0.0,
        height_m=10.0,
        reference=HeightReference.ORTHOMETRIC,
    )

except GeoidCoverageError as exc:
    print(f"Geoid coverage error: {exc}")

except ValueError as exc:
    print(f"Invalid input: {exc}")
```

範囲外の地点について、ジオイド高を0として代替したり、
変換前の高さをそのまま正常結果として返したりしてはならない。


## 14. データパス設定

実装ファイル：

    backend/src/config/settings.py

以下のプロパティを使用する。

| プロパティ | 内容 |
|---|---|
| resolved_data_dir | 解決済みデータディレクトリ |
| geoid_data_dir | ジオイドデータディレクトリ |
| geoid_grid_path | GeoTIFFファイルのパス |
| geoid_metadata_path | メタデータファイルのパス |

デフォルトのパス：

    data/raw/geoid/jp_gsi_gsigeo2011.tif
    data/metadata/geoid.json

DATA_DIR環境変数を指定することで、
バックエンドが参照するデータディレクトリを変更できる。

相対パスを指定した場合はbackendディレクトリを基準とする。

前処理スクリプト側の出力先については、
preprocessing/geoid/config.pyの設定も確認する必要がある。


## 15. 天体可視性判定への統合方針

### 15.1 観測地点の高さ

天体可視性判定では、観測地点について以下の情報を管理する。

- 緯度
- 経度
- 高さ
- 高さの基準
- 標高
- 楕円体高
- ジオイド高

地面の標高と観測者の目線の高さは区別する。

例えば、地面の標高をH_ground、
地面から観測位置までの高さをh_eyeとした場合：

    H_observer = H_ground + h_eye

観測位置の楕円体高：

    h_observer = H_observer + N

本エンジンは地面の標高や観測者の目線の高さを
自動的に推定するものではない。

### 15.2 天体計算エンジンとの接続

Skyfieldによる観測地点の設定には、
変換結果のellipsoid_height_mを使用する。

太陽および月の以下の情報を取得する。

- 方位角
- 高度角
- 距離
- 視直径

### 15.3 Raycastingエンジンとの接続

建物モデルと観測地点の鉛直基準が適合することを確認したうえで、
変換結果のorthometric_height_mを使用する。

CoordinateConverterによって、
観測地点を建物モデルと同じローカル座標系へ変換する。

### 15.4 統合処理の予定

```mermaid
flowchart TD
    A[観測地点と高さの基準] --> B[VerticalDatumConverter]
    B --> C[楕円体高]
    B --> D[標高]
    C --> E[Astronomy Engine]
    D --> F[CoordinateConverter]
    E --> G[天体位置と視直径]
    F --> H[観測地点のローカル座標]
    G --> I[天体円盤のサンプリング]
    I --> J[Raycasting Engine]
    H --> J
    J --> K[天体可視率の計算]
```

本ドキュメントの作成時点では、
天体円盤のサンプリングおよび統合サービスは未実装である。

また、建物モデルに対する可視性判定だけでは、
地形、雲、樹木などを含む実際の可視性を保証できない。


## 16. 品質検証結果

### 16.1 自動テスト

| 項目 | 結果 |
|---|---:|
| バックエンド全体 | 1269 passed |
| 鉛直基準変換関連 | 863 passed |
| CI相当テスト | 977 passed |
| CI相当テストの除外件数 | 292 |
| 失敗件数 | 0 |

既存のStarletteDeprecationWarningが1件存在する。

### 16.2 数値精度

横浜対象エリア1681地点について、
同一ジオイドグリッドを使用したPROJとの比較を実施した。

最大差：

    約1.85e-13 m

これは補間計算の数値的一致を示すものであり、
実際の標高の絶対精度を示すものではない。

### 16.3 性能

内部境界補正追加後の測定結果：

| 項目 | 結果 |
|---|---:|
| Repository単一地点 p95 | 約0.141 ms |
| Repository1000地点 p95 | 約0.365 ms |
| Repository100000地点 p95 | 約9.213 ms |
| 標高から楕円体高1000地点 p95 | 約4.484 ms |
| 標高から楕円体高100000地点 p95 | 約365.845 ms |
| Repository常駐配列 | 約10.308 MiB |
| 性能目標達成数 | 21/21 |

### 16.4 並行処理

最終並行処理ベンチマーク：

- 測定ケース数：30
- 測定タスク数：4800
- 逐次処理との最大数値差：0.0 m

詳細な測定条件および結果については、
geoid_benchmark.mdに記録する。


## 17. 制約事項と残存課題

### 17.1 鉛直基準の適合性

GSIGEO2011は、対象とする2024年度PLATEAUデータとの
整合性を考慮して暫定的に選定した。

国土地理院では2025年4月に標高成果の改定が行われている。

データセットの年度だけでは、実際に採用されている
鉛直基準や標高成果を確定できない。

天体可視性統合サービスの実装時には、
PLATEAUデータの仕様および作成時期を確認し、
使用するジオイドモデルとの適合性を評価する必要がある。

### 17.2 水平座標の近似

WGS84とJGD2011の厳密な測地系間変換は実施していない。

### 17.3 ジオイドモデルの適用範囲

矩形のGeoTIFF範囲内であっても、
NoData領域では補間できない。

海上などの欠損領域については、
現在のモデルだけでは対応できない場合がある。

### 17.4 入力データの精度

変換結果の精度は、以下の要因にも依存する。

- 入力された緯度・経度の精度
- 入力された高さの精度
- ジオイドモデルの物理的精度
- 水平座標参照系の差異
- 鉛直基準の適合性

### 17.5 バッチ処理

現在はバッチ全体を成功または失敗として扱う。

地点ごとの成功・失敗を返す機能は実装していない。

複数地点探索サービスでは、必要に応じて
サービス層で異常地点の取り扱いを設計する。

### 17.6 初期化と並行処理

初期化済みRepositoryの並行読み取りは検証済みである。

同時初期化およびAPI統合後の負荷は未検証である。

### 17.7 長時間運用

10,000地点の変換を100回繰り返した最終メモリ測定では、
処理後のUSS増加量は1.551 MiBであり、
暫定性能目標の32 MiB以下を達成した。

ただし、有限回数の反復処理による測定であり、
長時間運用におけるメモリリークの不存在を
証明するものではない。

API統合後の長時間運用および並行リクエスト時の
メモリ使用量については、別途検証する。
### 17.8 開発環境の再現性

現在のCodespaces環境では、
依存関係と全自動テストの正常動作を確認している。

完全な新規環境での再構築および今回の変更に対する
実際のGitHub Actionsの実行結果は未確認である。


## 18. 関連ドキュメント

- plateau_preprocessing.md
- visibility_engine.md
- astronomy_engine.md
- astronomy_benchmark.md
- backend_runtime.md
- geoid_preprocessing.md
- geoid_benchmark.md

geoid_preprocessing.mdおよびgeoid_benchmark.mdは
本仕様書に続くドキュメント作成工程で整備する。


## 19. 参考資料

国土地理院：

https://www.gsi.go.jp/

PROJ-data：

https://github.com/OSGeo/PROJ-data

GSIGEO2011配布データ：

https://cdn.proj.org/jp_gsi_gsigeo2011.tif

日本のジオイドデータに関する配布元の説明：

https://raw.githubusercontent.com/OSGeo/PROJ-data/master/jp_gsi/jp_gsi_README.txt

CC BY 4.0：

https://creativecommons.org/licenses/by/4.0/

Project PLATEAU：

https://www.mlit.go.jp/plateau/

Skyfield：

https://rhodesmill.org/skyfield/

NumPy：

https://numpy.org/

Rasterio：

https://rasterio.readthedocs.io/

PyProj：

https://pyproj4.github.io/pyproj/stable/


## 20. 実装状況

本エンジンについて、以下の工程が完了している。

- ジオイドモデルの調査および暫定選定
- データ取得と完全性検証
- メタデータ生成
- GeoidRepositoryの実装
- VerticalDatumConverterの実装
- 数値入力検証
- 外周境界および内部境界の処理
- NoData処理
- 単体テストおよび統合テスト
- 並行処理の検証
- 処理速度およびメモリ使用量の測定
- バックエンド全体の回帰テスト
- 依存関係の整合性確認

今後は天体円盤の数学的実装とサンプリングを行い、
天体計算エンジンおよびRaycastingエンジンと統合する。
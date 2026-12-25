# PhotoCycle Astronomy Engine

## 1. 概要

PhotoCycle Astronomy Engineは、指定された観測地点および日時における太陽・月の位置、天体の出没時刻、撮影に適した時間帯を計算するバックエンドモジュールである。

PhotoCycleでは、これらの天文学的情報を建物の三次元形状、地形、気象情報、シェアサイクルによる移動経路などと組み合わせることで、将来の撮影機会を予測し、利用者に適した撮影地点および撮影ルートを提案することを目指す。

### 1.1 実装済み機能

- 太陽・月の方位角および高度角の計算
- 観測地点から天体までの距離の計算
- 天体の視直径の計算
- 月相および月面照明率の計算
- 複数時刻の天体位置の一括計算
- 日の出・日の入り時刻の探索
- 月の出・月の入り時刻の探索
- Golden HourおよびBlue Hourの探索
- タイムゾーンを考慮した日別天体情報の取得
- 天体暦データの取得・検証・管理
- REST APIによる計算機能の提供

### 1.2 現時点の対象外

- 建物による天体の遮蔽を考慮した出没時刻
- 地形による地平線の変化
- 雲量や気象条件による視認性評価
- 実際の撮影構図の評価
- 撮影地点の探索およびランキング
- 撮影ルートの最適化

建物遮蔽判定エンジンは別モジュールとして実装済みであるが、天体計算エンジンとの統合は今後実施する。

---

## 2. 使用技術

| 技術 | 用途 |
|---|---|
| Python 3.12 | バックエンド実装 |
| FastAPI | REST APIの提供 |
| Pydantic | API入力値の検証およびレスポンス生成 |
| Pydantic Settings | 環境設定の管理 |
| Skyfield | 天体位置および天体イベントの計算 |
| NumPy | ベクトル化された数値計算 |
| jplephem | JPL天体暦の読み込み |
| zoneinfo | IANAタイムゾーンの処理 |
| hashlib | データの整合性検証 |
| pytest | 単体テストおよび統合テスト |
| HTTPX | API検証および性能計測 |
| Uvicorn | ASGIサーバー |

天体計算はローカルに保存した天体暦を使用する。そのため、天体暦の取得後は、天体位置や天体イベントの計算ごとに外部APIへアクセスする必要がない。

---

## 3. 天体暦データ

### 3.1 データセット

NASA Jet Propulsion Laboratory（JPL）が提供するDE440sを使用する。

| 項目 | 内容 |
|---|---|
| データセット | DE440s |
| 提供元 | NASA JPL / NAIF |
| ファイル名 | de440s.bsp |
| ファイル形式 | SPICE SPK |
| ファイルサイズ | 32,726,016 bytes |
| SPKセグメント数 | 14 |
| 必須天体 | Sun, Earth, Moon |
| 天体暦の時刻系 | TDB |
| 収録開始JD | 2396752.5 |
| 収録終了JD | 2506352.5 |

データ取得元：

https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp

公式チェックサム一覧：

https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/aa_checksums.txt

### 3.2 データの整合性

MD5：

```text
3917ee56769db332790c751e2168843d
```

SHA-256：

```text
c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2
```

MD5は提供元のチェックサムとの照合に使用する。SHA-256は検証済みファイルの同一性を確認するために使用する。

### 3.3 データ配置

```text
data/
├── raw/
│   └── astronomy/
│       └── de440s.bsp
├── metadata/
│   └── astronomy.json
└── cache/
    └── astronomy/
```

| パス | 役割 |
|---|---|
| data/raw/astronomy/de440s.bsp | 天体暦本体 |
| data/metadata/astronomy.json | データ取得元および検証情報 |
| data/cache/astronomy/ | 診断・性能計測結果など |

天体暦本体およびキャッシュはGit管理対象外とする。メタデータとデータ取得用スクリプトはGitで管理する。

### 3.4 データ取得

リポジトリのルートディレクトリで実行する。

```bash
backend/.venv/bin/python preprocessing/astronomy/download.py
```

取得済みデータを検証する場合：

```bash
backend/.venv/bin/python preprocessing/astronomy/verify_ephemeris.py
```

### 3.5 安全な計算可能期間

天体暦の収録期間の境界付近では、光の伝播時間を考慮した計算や内部探索によって、収録範囲外の天体位置が参照される可能性がある。

実際の境界値検証においても、収録開始直後の一部の日時でSkyfieldの範囲外例外が発生した。

このため、収録期間の両端に1日ずつの安全マージンを設ける。

| 項目 | TDB Julian Date |
|---|---:|
| 収録開始 | 2396752.5 |
| 安全な計算開始 | 2396753.5 |
| 安全な計算終了 | 2506351.5 |
| 収録終了 | 2506352.5 |

安全期間の両端は計算可能範囲に含める。

安全期間外の日時はValueErrorとして処理し、APIではHTTP 422を返す。

なお、ステータスAPIが返すstart_jdおよびend_jdは天体暦自体の収録期間であり、安全マージン適用後の期間ではない。

---

## 4. システム構成

### 4.1 ディレクトリ構成

```text
backend/
└── src/
    ├── algorithm/
    │   └── astronomy/
    │       ├── __init__.py
    │       ├── position.py
    │       ├── events.py
    │       └── time_windows.py
    ├── config/
    │   └── settings.py
    ├── controller/
    │   └── astronomy_controller.py
    ├── dto/
    │   └── astronomy_dto.py
    ├── model/
    │   └── astronomy.py
    ├── repository/
    │   └── ephemeris_repository.py
    ├── service/
    │   └── astronomy_service.py
    └── main.py
```

### 4.2 レイヤー構成

```mermaid
flowchart TD
    Client[Frontend / API Client]
    Controller[Astronomy Controller]
    DTO[Request / Response DTO]
    Service[Astronomy Service]
    Position[Position Calculator]
    Events[Event Calculator]
    Windows[Time Window Calculator]
    Repository[Ephemeris Repository]
    Data[DE440s / Metadata]

    Client --> Controller
    Controller --> DTO
    Controller --> Service
    Service --> Position
    Service --> Events
    Service --> Windows
    Events --> Position
    Windows --> Position
    Position --> Repository
    Events --> Repository
    Windows --> Repository
    Repository --> Data
```

### 4.3 各レイヤーの責務

| レイヤー | 責務 |
|---|---|
| Controller | HTTPリクエストの受付、Serviceの呼び出し、例外のHTTP変換 |
| DTO | API入出力形式の定義、入力値検証、モデルの変換 |
| Service | ユースケースの統括、探索期間の検証、複数計算機能の組み合わせ |
| Algorithm | 天体位置、出没時刻、撮影時間帯の計算 |
| Repository | 天体暦の検証、読み込み、共有、解放 |
| Model | 天体計算に関するドメインデータの定義 |
| Config | 環境変数およびデータパスの管理 |

---

## 5. ドメインモデル

ドメインモデルはmodel/astronomy.pyで定義する。

各データクラスにはfrozen=Trueおよびslots=Trueを指定し、属性の再代入を防止するとともに、インスタンスの管理コストを抑える。

| モデル | 役割 |
|---|---|
| CelestialBody | 計算対象となる天体 |
| CelestialEventType | 天体イベントの種類 |
| TimeWindowType | 撮影時間帯の種類 |
| Observer | 観測地点 |
| CelestialPosition | 天体の位置および状態 |
| CelestialEvent | 天体イベント |
| TimeWindow | 撮影時間帯 |
| EphemerisInfo | 天体暦の仕様および検証情報 |
| DailyAstronomySummary | 指定日の天体情報 |

### 5.1 Observer

| 属性 | 型 | 単位・意味 |
|---|---|---|
| latitude | float | 緯度・度 |
| longitude | float | 経度・度 |
| ellipsoid_height_m | float | 楕円体高・m |

### 5.2 CelestialPosition

| 属性 | 意味 |
|---|---|
| body | 太陽または月 |
| observer | 観測地点 |
| datetime_utc | 観測日時 |
| azimuth_deg | 方位角 |
| altitude_deg | 高度角 |
| distance_km | 観測地点から天体までの距離 |
| angular_diameter_deg | 天体の視直径 |
| phase_angle_deg | 月相角 |
| illumination_percent | 月面照明率 |
| refraction_applied | 大気差補正の適用有無 |
| above_geometric_horizon | 大気差未補正の地平線上にあるか |

月相角および月面照明率は月の場合のみ計算する。太陽の場合はNoneとなる。

above_geometric_horizonは高度角が0度以上の場合にTrueとなる。大気差補正済みの位置に対してはNoneを返す設計である。

### 5.3 CelestialEvent

イベント種別は以下の4種類とする。

- sunrise
- sunset
- moonrise
- moonset

各イベントはUTC日時、方位角、高度角を保持する。

### 5.4 TimeWindow

撮影時間帯の種別、開始日時、終了日時を保持する。

duration_secondsは終了日時と開始日時の差から算出する。

### 5.5 DailyAstronomySummary

指定日の太陽イベント、月イベント、撮影時間帯をまとめて保持する。

地形、建物、気象を考慮したかどうかを表す以下の属性を持つ。

- terrain_checked
- buildings_checked
- weather_checked

現在の天体計算エンジンでは、これらはすべてFalseとなる。

---

## 6. 座標系および時刻系

### 6.1 観測地点

観測地点にはWGS84の緯度、経度、楕円体高を使用する。

APIの入力範囲は以下のとおりである。

| 項目 | 最小値 | 最大値 |
|---|---:|---:|
| 緯度 | -90度 | 90度 |
| 経度 | -180度 | 180度 |
| 楕円体高 | -500m | 10,000m |

楕円体高の省略時は0mとする。

楕円体高は標高や地表からのカメラ高さとは異なる。PLATEAUやDEMとの統合時には、垂直基準の違いを考慮する必要がある。

### 6.2 方位角

方位角は真北を基準として時計回りに測定する。

| 方位 | 方位角 |
|---|---:|
| 北 | 0度 |
| 東 | 90度 |
| 南 | 180度 |
| 西 | 270度 |

方位角は0度以上360度未満に正規化する。

建物遮蔽判定で平面直角座標系を使用する場合は、真北基準の方位角から座標北基準の方位角への変換が必要となる。

### 6.3 高度角

高度角は観測地点の局所水平面を基準とする。

- 90度：天頂
- 0度：局所水平面
- 負の値：局所水平面より下

天体位置計算では大気差補正を適用しない。

高度角が正であることは、建物や地形による遮蔽が存在しないことを保証しない。

### 6.4 時刻系

| 時刻系 | 用途 |
|---|---|
| UTC | 内部日時管理およびAPIレスポンス |
| JST | 日本国内の利用者向け日時 |
| TDB | JPL天体暦の収録期間および内部天体計算 |
| IANA Time Zone | 日別情報の対象日決定 |

日時入力にはタイムゾーン情報を必須とする。

入力日時はUTCに変換して処理する。天体計算に必要な時刻系の変換はSkyfieldが行う。

日別情報のデフォルトタイムゾーンはAsia/Tokyoとする。

---

## 7. 天体暦Repository

### 7.1 クラス

EphemerisRepository

実装ファイル：

```text
backend/src/repository/ephemeris_repository.py
```

### 7.2 主なインターフェース

| インターフェース | 役割 |
|---|---|
| load() | 天体暦を検証して読み込む |
| close() | 天体暦のリソースを解放する |
| is_loaded | 読み込み状態を確認する |
| ephemeris | SkyfieldのSpiceKernelを取得する |
| timescale | SkyfieldのTimescaleを取得する |
| info | 天体暦の検証情報を取得する |

### 7.3 読み込み処理

1. 天体暦およびメタデータの存在確認
2. ファイルサイズの検証
3. メタデータの検証
4. MD5およびSHA-256の計算
5. 期待するハッシュ値との比較
6. SkyfieldによるSPKファイルの読み込み
7. 組み込み時刻系データの初期化
8. 必須天体の存在確認
9. SPKセグメント数の検証
10. 全セグメントの共通収録期間の検証
11. メタデータと実ファイルの照合
12. Repositoryへの登録

ハッシュ計算は1MiB単位でファイルを読み込む。

読み込み済みの場合、load()は既存のEphemerisInfoを返す。

初期化中に例外が発生した場合は、読み込み済みのSPKリソースを解放する。

close()ではSPKを閉じ、内部の参照を初期状態に戻す。

---

## 8. 天体位置計算

### 8.1 クラス

CelestialPositionCalculator

実装ファイル：

```text
backend/src/algorithm/astronomy/position.py
```

### 8.2 インターフェース

```python
calculate(body, observer, datetime_value)
```

単一時刻の天体位置を返す。

```python
calculate_many(body, observer, datetimes)
```

同一観測地点および同一天体について、複数時刻の天体位置を一括計算する。

単一時刻の計算も内部ではcalculate_many()を使用する。

### 8.3 計算手順

1. Repositoryの読み込み状態を確認する。
2. 観測地点の有限性および座標範囲を検証する。
3. 入力日時をUTCに正規化する。
4. SkyfieldのTimeオブジェクトへ変換する。
5. 天体暦の安全な計算可能期間を検証する。
6. 地球とWGS84観測地点から観測者ベクトルを構築する。
7. 指定時刻における対象天体を観測する。
8. Skyfieldのapparent()により視位置を求める。
9. altaz()により高度角、方位角、距離を取得する。
10. 天体の視直径を計算する。
11. 月の場合は月相および月面照明率を計算する。
12. CelestialPositionへ変換する。

主要なSkyfield処理：

```python
apparent = (
    observer_vector
    .at(times)
    .observe(target)
    .apparent()
)

altitude, azimuth, distance = apparent.altaz()
```

### 8.4 視直径

天体を球体と近似し、半径と観測地点からの距離から視直径を求める。

```text
angular_diameter_deg = degrees(2 * arcsin(radius_km / distance_km))
```

使用する天体半径：

| 天体 | 半径 |
|---|---:|
| 太陽 | 695,700km |
| 月 | 1,737.4km |

視直径は、将来的な撮影構図や天体の見かけの大きさの評価に利用する。

### 8.5 月相

月相はSkyfieldのalmanac.moon_phase()を使用して計算する。

phase_angle_degは地心から見た月と太陽の黄経差に基づく月相角であり、太陽・月・観測者が形成する物理的な位相角とは区別する。

| 月相 | 月相角の目安 |
|---|---:|
| 新月 | 0度 |
| 上弦 | 90度 |
| 満月 | 180度 |
| 下弦 | 270度 |

月面照明率はapparent.fraction_illuminated()を使用し、0から100までの百分率で返す。

### 8.6 ベクトル化

複数時刻をSkyfieldおよびNumPyの配列として一括処理する。

これにより、時刻ごとに独立した天体計算を繰り返す場合と比較して、計算処理のオーバーヘッドを削減する。

結果は入力時刻の順序を保持する。

---

## 9. 天体イベント計算

### 9.1 クラス

CelestialEventCalculator

実装ファイル：

```text
backend/src/algorithm/astronomy/events.py
```

### 9.2 インターフェース

```python
find_events(body, observer, start, end)
```

### 9.3 探索方法

Skyfieldの以下の関数を使用する。

```python
almanac.find_risings()
almanac.find_settings()
```

探索結果に付随する有効性フラグを確認し、実際の出没イベントとして成立しない候補を除外する。

これは高緯度地域など、指定期間内に天体の出没が発生しない場合の処理に利用される。

イベントは開始日時以上、終了日時未満の範囲に限定し、時刻順に並べる。

各イベントの方位角および高度角はCelestialPositionCalculatorによって再計算する。

### 9.4 出没判定と高度角

出没時刻探索ではSkyfieldの標準的な出没判定を使用する。

この判定は、天体の中心が高度角0度を通過する時刻と必ずしも一致しない。

一方、レスポンスに含まれる高度角は大気差未補正の値である。

したがって、日の出や日の入り時刻における高度角が負の値となることは、異常ではない。

### 9.5 制約

現在の出没時刻には、周辺の建物、地形、実際の気象条件による影響を反映していない。

---

## 10. 撮影時間帯探索

### 10.1 クラス

TimeWindowCalculator

実装ファイル：

```text
backend/src/algorithm/astronomy/time_windows.py
```

### 10.2 撮影時間帯の定義

PhotoCycleでは、大気差未補正の太陽高度に基づき、撮影時間帯を以下のように定義する。

| 状態 | 太陽高度 | 種別 |
|---|---|---|
| 0 | -6度未満 | 対象外 |
| 1 | -6度以上、-4度未満 | Blue Hour |
| 2 | -4度以上、6度未満 | Golden Hour |
| 3 | 6度以上 | 対象外 |

これらの閾値はPhotoCycleにおける撮影時間帯の設計値であり、普遍的な天文学上の定義ではない。

### 10.3 状態分類

NumPyのsearchsorted()を使用する。

```python
thresholds = [-6.0, -4.0, 6.0]

states = np.searchsorted(
    thresholds,
    altitudes,
    side="right",
).astype(np.int8)
```

side="right"を指定することで、閾値と一致する高度は上位の状態へ分類する。

### 10.4 状態遷移探索

Skyfieldのalmanac.find_discrete()を使用して、太陽高度が閾値を通過する時刻を探索する。

初期探索間隔の設定値は1分とする。

```python
SEARCH_STEP_DAYS = 1.0 / 1440.0
```

状態遷移を基に、Blue HourおよびGolden Hourの開始・終了日時を生成する。

探索期間の開始時点ですでに対象状態にある場合や、終了時点まで対象状態が継続する場合も処理する。

ただし、初期探索間隔より短い状態変化など、すべての特殊な天文条件で遷移を検出できることを保証するものではない。

---

## 11. メモリ最適化

### 11.1 最適化前の問題

長期間の撮影時間帯探索を一括して実行した場合、SkyfieldおよびNumPyの中間配列によって、一時的なメモリ使用量が増大した。

30日間の撮影時間帯探索では、単独プロセスのサンプリングによる最大RSSが999.72MiBに達した。

### 11.2 分割探索

探索期間を最大24時間の区間に分割する。

```python
SEARCH_CHUNK_DURATION = timedelta(days=1)
```

処理手順：

1. 探索期間全体を検証する。
2. 観測者ベクトルと太陽の状態判定関数を生成する。
3. 探索期間を最大24時間の区間に分割する。
4. 各区間で状態遷移を探索する。
5. 各区間の撮影時間帯を収集する。
6. 分割境界で連続する同種の時間帯を結合する。
7. 最終結果を返す。

分割はUTC上の経過時間に基づく。現地時刻の午前0時を基準とする分割ではない。

### 11.3 境界結合

前後の時間帯が以下の条件を両方満たす場合に結合する。

- 時間帯の種別が一致する。
- 前の終了日時と次の開始日時が完全に一致する。

長さが0以下の時間帯は除外する。

### 11.4 最適化結果

30日間の撮影時間帯探索における単独プロセスの計測結果：

| 項目 | 最適化前 | 最適化後 |
|---|---:|---:|
| 最大RSS | 999.72MiB | 100.05MiB |
| 処理時間 | 3.708秒 | 4.458秒 |

最大RSSは約90%減少した。一方で、処理時間は約20%増加した。

PhotoCycleの主要な利用場面では比較的短期間の撮影機会探索を想定しているため、長期間探索における処理速度よりもメモリ使用量の抑制を優先した。

詳細な計測条件およびAPI性能評価はastronomy_benchmark.mdに記載する。

---

## 12. Service層

### 12.1 クラス

AstronomyService

実装ファイル：

```text
backend/src/service/astronomy_service.py
```

### 12.2 インターフェース

| メソッド | 役割 |
|---|---|
| get_ephemeris_info() | 天体暦情報を取得する |
| get_position() | 単一時刻の天体位置を取得する |
| get_positions() | 複数時刻の天体位置を取得する |
| get_events() | 天体イベントを取得する |
| get_time_windows() | 撮影時間帯を取得する |
| get_daily_summary() | 指定日の天体情報を取得する |
| is_ready | Serviceの利用可能状態を確認する |

### 12.3 処理上限

| 項目 | 上限 |
|---|---:|
| Service層の一括位置計算 | 10,000時刻 |
| HTTP APIの一括位置計算 | 1,000時刻 |
| イベント探索期間 | 31日 |
| 撮影時間帯探索期間 | 31日 |

Service層とHTTP APIで異なる上限を設けている。

内部アルゴリズムでは空の日時配列に対して空の結果を返すが、HTTP APIでは1件以上の日時を必須とする。

### 12.4 日別情報

get_daily_summary()では、指定された現地日付の午前0時から翌日の午前0時までを対象とする。

IANAタイムゾーンを用いて対象期間をUTCに変換し、以下の処理を実行する。

- 太陽イベントの探索
- 月イベントの探索
- 撮影時間帯の探索

夏時間のある地域では、対象期間のUTC上の長さが24時間と異なる場合がある。

---

## 13. REST API仕様

### 13.1 共通仕様

ベースパス：

```text
/api/astronomy
```

データ形式：JSON

日時にはタイムゾーン情報を含める。日時文字列にはISO 8601形式の使用を推奨する。

未定義のリクエストフィールドおよび非有限の数値は許可しない。

### 13.2 エンドポイント一覧

| Method | Path | 機能 |
|---|---|---|
| GET | /status | 利用可能状態および天体暦情報 |
| POST | /position | 単一時刻の天体位置 |
| POST | /positions | 複数時刻の天体位置 |
| POST | /events | 天体イベント |
| POST | /time-windows | 撮影時間帯 |
| POST | /daily-summary | 日別天体情報 |

すべてのPathはベースパスからの相対表記である。

### 13.3 ステータスAPI

```http
GET /api/astronomy/status
```

主なレスポンスフィールド：

| フィールド | 意味 |
|---|---|
| ready | 天体計算機能が利用可能か |
| ephemeris | 天体暦情報。利用不可の場合はnull |
| supported_bodies | 対応天体 |
| max_position_batch_size | APIの一括計算上限 |
| max_search_days | 最大探索日数 |

天体暦が存在しない場合も、ステータスAPI自体はHTTP 200を返す。

### 13.4 単一時刻の天体位置

```http
POST /api/astronomy/position
```

リクエスト例：

```json
{
  "body": "sun",
  "observer": {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "ellipsoid_height_m": 10.0
  },
  "datetime_value": "2027-01-01T12:00:00+09:00"
}
```

レスポンス例（数値は説明用に丸めている）：

```json
{
  "body": "sun",
  "observer": {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "ellipsoid_height_m": 10.0
  },
  "datetime_utc": "2027-01-01T03:00:00Z",
  "azimuth_deg": 184.115221,
  "altitude_deg": 31.404772,
  "distance_km": 147102562.022709,
  "angular_diameter_deg": 0.541946,
  "phase_angle_deg": null,
  "illumination_percent": null,
  "refraction_applied": false,
  "above_geometric_horizon": true
}
```

### 13.5 複数時刻の天体位置

```http
POST /api/astronomy/positions
```

リクエスト例：

```json
{
  "body": "sun",
  "observer": {
    "latitude": 35.4549,
    "longitude": 139.6314
  },
  "datetimes": [
    "2027-01-01T06:00:00+09:00",
    "2027-01-01T07:00:00+09:00",
    "2027-01-01T08:00:00+09:00"
  ]
}
```

レスポンスはcountおよびpositionsを持つ。

positionsの各要素は単一時刻の天体位置APIと同じ形式である。

### 13.6 天体イベント

```http
POST /api/astronomy/events
```

リクエスト例：

```json
{
  "body": "moon",
  "observer": {
    "latitude": 35.4549,
    "longitude": 139.6314
  },
  "start": "2027-01-01T00:00:00+09:00",
  "end": "2027-01-02T00:00:00+09:00"
}
```

レスポンスはcountおよびeventsを持つ。

eventsの各要素は以下のフィールドを持つ。

- event_type
- datetime_utc
- azimuth_deg
- altitude_deg

対象期間にイベントが存在しない場合は空の配列を返す。

### 13.7 撮影時間帯

```http
POST /api/astronomy/time-windows
```

リクエスト例：

```json
{
  "observer": {
    "latitude": 35.4549,
    "longitude": 139.6314
  },
  "start": "2027-01-01T00:00:00+09:00",
  "end": "2027-01-02T00:00:00+09:00"
}
```

レスポンスはcountおよびtime_windowsを持つ。

time_windowsの各要素は以下のフィールドを持つ。

- window_type
- start_utc
- end_utc
- duration_seconds

### 13.8 日別天体情報

```http
POST /api/astronomy/daily-summary
```

リクエスト例：

```json
{
  "observer": {
    "latitude": 35.4549,
    "longitude": 139.6314
  },
  "local_date": "2027-01-01",
  "timezone_name": "Asia/Tokyo"
}
```

レスポンスフィールド：

| フィールド | 内容 |
|---|---|
| observer | 観測地点 |
| local_date | 対象日 |
| timezone_name | タイムゾーン |
| start_utc | 対象期間の開始日時 |
| end_utc | 対象期間の終了日時 |
| sun_events | 太陽イベント |
| moon_events | 月イベント |
| time_windows | 撮影時間帯 |
| terrain_checked | 地形考慮の有無 |
| buildings_checked | 建物考慮の有無 |
| weather_checked | 気象考慮の有無 |

### 13.9 HTTPステータスコード

| コード | 意味 |
|---|---|
| 200 | 正常終了 |
| 422 | 入力値または計算条件が不正 |
| 503 | 天体計算Serviceが利用不可 |
| 500 | 未処理の内部例外など |

HTTP 422の主な発生条件：

- 緯度・経度・楕円体高がAPIの許容範囲外
- 未対応の天体
- タイムゾーン情報のない日時
- 天体暦の安全な計算期間外
- 開始日時が終了日時以上
- 探索期間が31日を超過
- 一括計算件数が1,000件を超過
- 一括計算件数が0件
- 無効なタイムゾーン名
- 未定義のリクエストフィールド

DTOの検証エラーとService由来のValueErrorでは、detailのデータ構造が異なる場合がある。

フロントエンドはdetailが文字列の場合と配列の場合の両方を考慮する必要がある。

### 13.10 OpenAPI

バックエンド起動後、以下のURLからAPI仕様を確認できる。

```text
http://127.0.0.1:8000/docs
http://127.0.0.1:8000/redoc
http://127.0.0.1:8000/openapi.json
```

実際のAPIスキーマについては、FastAPIが生成するOpenAPI仕様を参照する。

---

## 14. アプリケーションのライフサイクル

### 14.1 起動処理

FastAPIのLifespanを使用する。

起動時に以下の処理を実行する。

1. アプリケーション設定を読み込む。
2. Visibility Serviceの状態をNoneに設定する。
3. Astronomy Serviceの状態をNoneに設定する。
4. PLATEAU建物モデルを読み込む。
5. Raycasting Engineを初期化する。
6. Raycasting Engineのウォームアップを実行する。
7. Visibility Serviceを登録する。
8. EphemerisRepositoryを初期化する。
9. 天体暦の検証および読み込みを行う。
10. AstronomyServiceを生成する。
11. Astronomy Serviceを登録する。
12. APIリクエストの受付を開始する。

### 14.2 データ欠損時の処理

必要なデータファイルが存在しない場合は、該当するServiceを利用不可としてバックエンドの起動を継続する。

これにより、天体暦やPLATEAUデータをまだ取得していない開発環境でも、ヘルスチェックなどを利用できる。

一方、データの破損や整合性検証の失敗など、FileNotFoundError以外の初期化例外は再送出し、アプリケーションの起動を失敗させる。

### 14.3 終了処理

Lifespanのfinallyブロックで以下を実行する。

- Visibility Serviceの参照を解除する。
- Astronomy Serviceの参照を解除する。
- EphemerisRepositoryを閉じる。

### 14.4 ヘルスチェックとReadiness

```http
GET /api/health
```

ヘルスチェックはアプリケーションがHTTPリクエストに応答できることを示す。

個別の計算機能の利用可能状態は以下で確認する。

```http
GET /api/astronomy/status
GET /api/visibility/status
```

ヘルスチェックが正常でも、各Serviceが利用可能とは限らない。

---

## 15. 設定管理

設定はbackend/src/config/settings.pyで管理する。

backend/.envを環境設定ファイルとして読み込む。

データディレクトリの設定例：

```dotenv
DATA_DIR=../data
```

相対パスはbackendディレクトリを基準として解決する。

天体計算関連の設定プロパティ：

| プロパティ | 内容 |
|---|---|
| resolved_data_dir | 解決済みデータディレクトリ |
| astronomy_data_dir | 天体暦格納ディレクトリ |
| ephemeris_path | DE440sファイルのパス |
| astronomy_metadata_path | 天体暦メタデータのパス |

設定インスタンスはlru_cacheによって再利用する。

---

## 16. 並行処理

天体暦はアプリケーション起動時に読み込み、同一プロセス内の計算機能で共有する。

各APIエンドポイントは同期関数として実装しており、FastAPIのスレッドプールを通じて実行される。

天体計算Serviceには、現時点で計算全体を直列化する独自の排他ロックを設けていない。

直接的な天体位置計算、複数種類のService処理、HTTP APIの並行実行について検証を行い、検証範囲内で計算結果の不一致や予期しない例外は確認されなかった。

ただし、有限回の並行処理テストによって、すべての実行条件でのスレッド安全性が証明されたわけではない。

初期の運用ではUvicornのワーカー数を1とする方針である。

複数ワーカーを使用する場合、各プロセスが独自に天体暦や建物モデルを初期化するため、メモリ使用量の増加を考慮する必要がある。

---

## 17. テスト

### 17.1 検証対象

- 天体暦の正常読み込み
- ファイル欠損および破損
- ハッシュ値の不一致
- 天体位置計算
- 月相および月面照明率
- 天体イベント探索
- 撮影時間帯探索
- タイムゾーンおよび夏時間
- API入力値検証
- 天体暦の境界値
- 並行処理
- Lifespan
- 分割探索および境界結合
- 実天体暦を使用した統合処理

### 17.2 テスト実行

backendディレクトリで実行する。

```bash
.venv/bin/python -m pytest -q
```

実データを必要としないCI対象テスト：

```bash
.venv/bin/python -m pytest -q -m "not integration"
```

依存関係の検証：

```bash
.venv/bin/python -m pip check
```

### 17.3 最終検証結果

2026年12月25日時点のローカル検証結果：

| 項目 | 結果 |
|---|---:|
| バックエンド全テスト | 406件成功 |
| CI対象テスト | 271件成功 |
| 統合テスト | 135件成功 |
| テスト失敗 | 0件 |
| 依存関係の不整合 | 0件 |
| 非推奨警告 | 1件 |

上記は天体計算だけでなく、建物遮蔽判定などを含むバックエンド全体のテスト結果である。

GitHub Actions上での実行結果とは区別する。

---

## 18. 制約および残存課題

### 18.1 天文学的制約

- 天体位置の高度角には大気差補正を適用していない。
- 太陽および月を球体として視直径を計算する。
- 実際の地形や建物による地平線の変化を考慮していない。
- 雲量、大気の透明度、実際の光量を考慮していない。
- Skyfieldの組み込み時刻系データを使用しているため、将来の時刻系情報の更新について管理方針が必要である。

### 18.2 実装上の制約

- APIのステータス情報に安全マージン適用後の計算可能期間を直接含めていない。
- 極端な日付入力における日付加算のオーバーフロー対策が必要である。
- 高緯度地域などにおける短時間の状態変化を完全に検出できる保証はない。
- 計算結果の永続キャッシュは実装していない。
- 計算リクエストの独自の同時実行数制限は実装していない。
- 長時間の連続稼働におけるメモリ安定性は追加検証が必要である。
- Starlette TestClientに関する非推奨警告が残存している。

### 18.3 性能上の制約

分割探索により長期間探索のメモリ使用量は大幅に減少したが、長期間探索の処理時間は増加した。

30日間の撮影時間帯探索では、追加設定したAPI応答時間の目標値をわずかに超過した。

本番環境のリソース制限下での性能および安定性は未検証である。

---

## 19. 今後の統合

### 19.1 建物遮蔽判定との統合

天体計算エンジンから得られる方位角および高度角を、建物遮蔽判定エンジンへの入力として利用する。

```mermaid
flowchart TD
    Observer[観測地点・撮影日時]
    Astronomy[天体計算エンジン]
    Angles[真北基準の方位角・高度角]
    Conversion[座標系・高さ基準の変換]
    Visibility[建物遮蔽判定エンジン]
    Result[建物モデル上の天体遮蔽判定]

    Observer --> Astronomy
    Astronomy --> Angles
    Angles --> Conversion
    Conversion --> Visibility
    Visibility --> Result
```

統合時には、WGS84の楕円体高とPLATEAU建物モデルの高さ基準、真北と座標北の差を考慮する。

また、天体には視直径があるため、中心方向のみのレイキャスティングでは部分遮蔽を完全には評価できない。必要に応じて天体円盤内の複数方向を評価する。

### 19.2 地形との統合

DEMを利用して、地形による天体の遮蔽や局所的な地平線の変化を評価する。

### 19.3 気象情報との統合

雲量、降水、視程などの気象情報を用いて、天体が実際に視認できる可能性を評価する。

### 19.4 撮影地点探索との統合

複数地点および複数時刻の天体位置、遮蔽状態、景観情報を評価し、撮影に適した地点を探索する。

### 19.5 ルート最適化との統合

撮影時間帯、移動時間、シェアサイクルの利用可能状況を考慮し、利用者が適切な時刻に撮影地点へ到着できるルートを生成する。

---

## 20. 参考資料

- NASA JPL / NAIF
  https://naif.jpl.nasa.gov/

- Skyfield Documentation
  https://rhodesmill.org/skyfield/

- JPL Planetary Ephemerides
  https://ssd.jpl.nasa.gov/planets/eph_export.html

- FastAPI Documentation
  https://fastapi.tiangolo.com/

- NumPy Documentation
  https://numpy.org/doc/

- Python zoneinfo
  https://docs.python.org/3/library/zoneinfo.html

---

Document: PhotoCycle Astronomy Engine
Application Version: 0.1.0
Last Updated: 2026-12-25
Status: Implemented and locally tested; integration pending
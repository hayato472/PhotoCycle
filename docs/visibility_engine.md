# PhotoCycle Visibility Engine

## 1. 概要

PhotoCycleのVisibility Engineは、Project PLATEAUの3D都市モデルを利用し、指定された観測地点から特定の方向を見た際に、建築物による遮蔽が発生するかを判定するバックエンド機能である。

将来的には、太陽・月の位置計算、地形による遮蔽判定、撮影候補地点の探索と組み合わせる。

## 2. 使用技術

| 技術 | 用途 |
|---|---|
| Python 3.12 | バックエンド開発 |
| FastAPI | REST APIの提供 |
| Pydantic | 入出力データの検証 |
| NumPy | 数値計算・配列処理 |
| Trimesh | 三角形メッシュの管理 |
| Embree / embreex | 高速なレイキャスティング |
| PyProj | 座標変換・真北補正 |
| jismesh | 地域メッシュコードの計算 |
| pytest | 自動テスト |
| GitHub Actions | 継続的インテグレーション |

## 3. 使用データ

Project PLATEAU 横浜市2024年度版のCityGMLデータを使用する。

LOD2の形状が利用可能かつ正常な建築物にはLOD2を採用し、それ以外にはLOD1を採用するハイブリッドモデルを構築している。

| 項目 | 値 |
|---|---:|
| 地域メッシュ数 | 19 |
| 建築物数 | 32,700 |
| LOD1建築物数 | 23,446 |
| LOD2建築物数 | 9,254 |
| 頂点数 | 1,693,501 |
| 三角形数 | 960,952 |
| 統合NPZ容量 | 約13.63 MiB |

使用する生成済みファイル：

- `data/processed/buildings/yokohama_hybrid_mesh.npz`
- `data/processed/buildings/yokohama_hybrid_report.json`

これらの生成済みデータはGitの管理対象外とする。

データ取得および前処理については `docs/plateau_preprocessing.md` を参照する。

## 4. アーキテクチャ

```text
HTTP Request
    |
Controller
    |
DTO / Input Validation
    |
Visibility Service
    |
    +-- Coordinate Converter
    +-- Mesh Coverage
    +-- Raycasting Engine
              |
         Building Mesh
              |
      Building Repository
              |
         NPZ / JSON
```

Building Repositoryによるデータ読み込みとRaycasting Engineの初期化は、FastAPIの起動時に実施する。

## 5. ファイル構成

| ファイル | 役割 |
|---|---|
| `src/main.py` | FastAPIの起動・終了処理 |
| `src/config/settings.py` | 環境変数・データ保存先の管理 |
| `src/model/building_mesh.py` | 建築物メッシュのデータモデル |
| `src/model/visibility.py` | 観測条件・遮蔽判定結果のモデル |
| `src/repository/building_repository.py` | NPZ・JSONの読み込みと整合性検証 |
| `src/algorithm/raycasting.py` | レイと建築物の交差判定 |
| `src/utils/coordinates.py` | 座標変換・方向ベクトルの計算 |
| `src/utils/coverage.py` | 地域メッシュによる対象範囲判定 |
| `src/service/visibility_service.py` | 各処理を統合した遮蔽判定 |
| `src/dto/visibility_dto.py` | APIの入力・出力データの検証 |
| `src/controller/visibility_controller.py` | 遮蔽判定APIの提供 |

各ファイルのパスはbackendディレクトリを基準とする。

## 6. 座標系

入力座標は緯度・経度・標高とする。

PLATEAUの建築物座標は平面直角座標系第IX系（EPSG:6677）を利用し、共通原点からの相対座標に変換している。

| 項目 | 定義 |
|---|---|
| 原点緯度 | 35.455 |
| 原点経度 | 139.635 |
| 原点標高 | 0.0 m |
| X軸 | 東方向 |
| Y軸 | 北方向 |
| Z軸 | 上方向 |
| 座標単位 | メートル |
| 方位角 | 真北を0度とする時計回り |
| 高度角 | 水平を0度とする角度 |

真北基準の方位角は、子午線収差を利用して方眼北基準の方位角に補正する。

標高にはPLATEAUと整合する標高値を使用する。GPSの楕円体高をそのまま使用することは想定していない。

## 7. 遮蔽判定の処理手順

1. 観測条件の入力値を検証する。
2. 観測地点の地域メッシュコードを取得する。
3. 建築物モデルの収録対象地域か確認する。
4. 高度角が負の場合は地平線より下と判定する。
5. 観測地点をローカル座標に変換する。
6. 真北基準の方位角を補正する。
7. 方位角と高度角から単位方向ベクトルを生成する。
8. Embreeを利用して建築物との交差判定を実行する。
9. 交差した場合は建築物ID、LOD、交差距離、交差地点を取得する。
10. 遮蔽判定結果をAPIレスポンスとして返す。

## 8. API仕様

| HTTPメソッド | エンドポイント | 用途 |
|---|---|---|
| GET | `/api/health` | サーバーの稼働確認 |
| GET | `/api/visibility/status` | 遮蔽判定エンジンの状態確認 |
| POST | `/api/visibility/check` | 単一観測条件の遮蔽判定 |
| POST | `/api/visibility/batch` | 複数観測条件の遮蔽判定 |

### リクエストパラメータ

| パラメータ | 型 | 条件 |
|---|---|---|
| latitude | float | -90〜90度 |
| longitude | float | -180〜180度 |
| elevation | float | 有限の標高値（m） |
| azimuth | float | 0度以上360度未満 |
| altitude | float | -90〜90度 |

### リクエスト例

```json
{
  "latitude": 35.4549,
  "longitude": 139.6314,
  "elevation": 10.0,
  "azimuth": 90.0,
  "altitude": 0.0
}
```

### 主なレスポンス項目

| 項目 | 内容 |
|---|---|
| status | 遮蔽判定状態 |
| observation | 入力された観測条件 |
| mesh_code | 地域メッシュコード |
| inside_coverage | 観測地点の対象地域内判定 |
| building_blocked | 建築物による遮蔽の有無 |
| grid_azimuth | 補正後の方位角 |
| local_origin | ローカル座標での観測地点 |
| direction | 単位方向ベクトル |
| building_id | 交差した建築物ID |
| building_lod | 交差した建築物のLOD |
| distance | 交差距離（m） |
| hit_latitude | 交差地点の緯度 |
| hit_longitude | 交差地点の経度 |
| hit_elevation | 交差地点の標高 |
| terrain_checked | 地形遮蔽判定の実施有無 |
| full_visibility_confirmed | 完全な可視性の確認有無 |

### 遮蔽判定状態

| 状態 | 意味 |
|---|---|
| blocked | 収録された建築物と交差する |
| clear_in_model | 収録された建築物と交差しない |
| below_horizon | 入力された高度角が負である |
| outside_coverage | 観測地点が対象地域外である |

`clear_in_model` は、実際に天体が見えることを保証するものではない。

### バッチAPI

`observations` 配列に1〜1,000件の観測条件を指定できる。

現在の実装では各観測条件を順番に処理し、入力順に結果を返す。

### HTTPステータスコード

- 200：正常な処理
- 422：不正なリクエスト
- 503：遮蔽判定エンジンが利用できない

## 9. 起動・終了処理

FastAPIのlifespanを利用して、起動時に以下を実施する。

- 建築物モデルの読み込み
- データの整合性検証
- Raycasting Engineの生成
- Embreeのウォームアップ
- Visibility Serviceの登録

データファイルが存在しない場合は、サーバーの起動を許可する。ただし、遮蔽判定APIは503を返す。

データが破損している場合は、起動を中止する。

終了時には、アプリケーションが保持するVisibility Serviceへの参照を解除する。

## 10. 起動方法

リポジトリのルートディレクトリから以下を実行する。

```bash
cd backend
```

```bash
.venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port 8000
```

Swagger UIは `/docs` から利用できる。

## 11. 性能検証

現在の横浜広域モデルを使用したCodespaces上での測定結果を以下に示す。

| 項目 | 測定値 |
|---|---:|
| 建築物モデル読み込み | 約0.51秒 |
| エンジンのウォームアップ | 約2.33秒 |
| 10,000本のバッチ交差判定 | 約2.66 ms（中央値） |
| 建築物モデルの配列容量 | 約71.48 MiB |

これらは開発環境での測定値であり、HTTP通信、レスポンスの生成、座標変換などを含むAPI全体の性能を保証するものではない。

## 12. 自動テスト

| テスト対象 | 件数 |
|---|---:|
| Building Repository | 27 |
| 座標変換 | 23 |
| DTO | 21 |
| Visibility API | 17 |
| Visibility Service | 15 |
| Raycasting Engine | 15 |
| 地域メッシュ判定 | 11 |
| FastAPI Lifespan | 9 |
| PLATEAU実データ統合 | 9 |
| 合計 | 147 |

Codespaces上で147件すべてのテストが成功した。

全テストの実行時間は4.63秒であった。

### 通常テスト

```bash
.venv/bin/python -m pytest -m "not integration" -q
```

### PLATEAU実データ統合テスト

```bash
.venv/bin/python -m pytest -m integration -v
```

### 全テスト

```bash
.venv/bin/python -m pytest -q
```

上記のコマンドはbackendディレクトリで実行する。

実データが存在しない環境では、実データ統合テストはスキップされる。

## 13. CI

`.github/workflows/backend-ci.yml` にGitHub Actionsの設定を記述する。

PushおよびPull Requestに対して、Python環境の構築、依存ライブラリのインストール、依存関係の確認、通常テストを実行する。

大容量のPLATEAUデータに依存する統合テストはCIの対象外とする。

GitHub Actions上での動作確認は今後実施する。

## 14. 現在の制約

- 地形による遮蔽判定は未実装。
- 太陽・月の位置計算は未実装。
- 樹木や一時的な障害物は考慮していない。
- PLATEAUに収録されていない建築物は判定できない。
- 対象地域外まで伸びるレイの完全な可視性は保証しない。
- 観測地点が建築物内部にある場合の判定は未実装。
- 地域メッシュ53391552の建築物データは未収録。
- 大量の同時アクセスに対する性能は未検証。
- Starlette TestClientのHTTPX利用に関する非推奨警告が残っている。

## 15. 今後の拡張

- NASA JPL天体暦データの取得
- Skyfieldによる太陽・月の位置計算
- 天体位置計算と建築物遮蔽判定の統合
- 国土地理院DEMを利用した地形遮蔽判定
- バッチAPIのベクトル化・高速化
- 撮影候補地点の自動探索
- CesiumJSによる3Dプレビューとの連携
- 実際の撮影地点における判定精度の検証
# PhotoCycle Backend — Runtime and Operations Guide

## 1. 概要

本ドキュメントは、PhotoCycleのバックエンドに関する環境構築、データ準備、起動、動作確認、性能管理、障害対応およびデプロイ時の運用方針をまとめたものである。

共同開発者が同一の開発環境を再現し、安定した状態で開発を継続できることを目的とする。

### 1.1 対象機能

現時点で実装および動作検証を行っている主な機能は以下のとおりである。

- PLATEAU建物データの取得および前処理
- LOD1・LOD2の建物モデル統合
- 建物遮蔽判定
- NASA JPL天体暦の取得および整合性検証
- 太陽および月の位置計算
- 天体イベント探索
- 天体の可視時間帯探索
- ジオイドモデルによる高さ基準の変換
- DEMによる撮影候補地点の標高取得
- 撮影候補地点の生成および空間検索
- 天体計算と建物遮蔽判定を統合した可視性評価
- ランドマークの可視性評価
- 撮影構図の評価および総合スコアリング
- 気象情報を用いた撮影条件評価
- 高精度カメラフレーミング
- 撮影検索および個別撮影条件評価API
- 実行用データパッケージの生成・検証・導入
- 独立データ環境でのAPI動作検証
- REST API
- 自動テストおよびCI

高精度フレーミングでは、カメラ方向、必要画角、
推奨画角および画像内の対象物の境界矩形を計算する。

ただし、DEMを用いた地形遮蔽判定、詳細遮蔽形状の提供、
シェアサイクルとの連携および到着時刻を考慮した
撮影ルート推薦については、今後の開発対象とする。

天体の可視時間帯探索と、構図・気象・移動時間を
統合した撮影可能時間帯探索は区別する。

### 1.2 関連ドキュメント

| ファイル | 内容 |
|---|---|
| plateau_preprocessing.md | PLATEAUデータの取得・前処理 |
| plateau_frontend.md | フロントエンドの3D地図表示 |
| visibility_engine.md | 建物遮蔽判定エンジン |
| astronomy_engine.md | 天体計算エンジン |
| astronomy_benchmark.md | 天体計算の精度・性能評価 |
| geoid_preprocessing.md | ジオイドデータの前処理 |
| geoid_benchmark.md | ジオイド計算の検証 |
| vertical_datum_engine.md | 高さ基準の変換 |
| elevation_engine.md | 標高取得エンジン |
| celestial_visibility_api.md | 天体可視性評価API |
| shooting_candidates.md | 撮影候補地点の生成・検索 |
| weather_engine.md | 気象情報取得・評価 |
| shooting_search_api.md | 撮影検索・個別評価API |
| shooting_composition_engine.md | 撮影構図・総合スコアリング |
| shooting_framing_engine.md | 高精度フレーミング |
| runtime_data_package.md | 実行用データの生成・検証・導入 |
| data_licenses.md | 外部データの出典・ライセンス管理 |
| backend_runtime.md | バックエンドの環境構築・運用 |

---

## 2. バックエンドの実行構成

### 2.1 システム構成

```text
Frontend
  React / TypeScript / Vite
          |
          | HTTP / JSON
          v
Backend
  Uvicorn / FastAPI
          |
          +-- Controller
          |
          +-- DTO
          |
          +-- Service
          |     |
          |     +-- VisibilityService
          |     |
          |     +-- AstronomyService
          |
          +-- Algorithm
          |     |
          |     +-- Geometry
          |     +-- Astronomy
          |
          +-- Repository
                |
                +-- BuildingRepository
                |
                +-- EphemerisRepository
```

### 2.2 各層の役割

| 層 | 役割 |
|---|---|
| Controller | HTTPリクエストの受付とレスポンスの返却 |
| DTO | 入出力データの形式定義と検証 |
| Service | ユースケースに対応する処理の統合 |
| Algorithm | 天体計算、座標変換、レイキャスティングなどの計算 |
| Repository | データファイルの読み込みと整合性検証 |
| Model | ドメインモデルの定義 |
| Config | 環境変数および設定値の管理 |
| Client | 外部APIとの通信を担当するための層 |

Client層による外部サービスの本格的な統合は今後実施する。

### 2.3 データ保持方式

現在のバックエンドは、建物モデルおよび天体暦を起動時に読み込み、同一プロセス内で再利用する。

リクエストごとに大容量のデータファイルを読み込み直す構成にはしない。

現段階では、リレーショナルデータベースを必要としない。

---

## 3. 必要な実行環境

### 3.1 ソフトウェア

| 項目 | 使用環境 |
|---|---|
| 開発環境 | GitHub Codespaces |
| OS | Debian GNU/Linux 12 |
| Python | 3.12系 |
| Node.js | 24系 |
| Pythonパッケージ管理 | pip |
| JavaScriptパッケージ管理 | npm |
| バージョン管理 | Git |
| APIフレームワーク | FastAPI |
| ASGIサーバー | Uvicorn |

Pythonライブラリのバージョンはbackend/requirements.txtで管理する。

フロントエンドの依存関係はfrontend/package.jsonおよびfrontend/package-lock.jsonで管理する。

### 3.2 開発環境のリソース

性能評価に使用したCodespacesの構成：

| 項目 | 内容 |
|---|---|
| CPU | AMD EPYC 7763 |
| 論理CPU数 | 2 |
| メモリ | 7.8GiB |
| Swap | なし |
| glibc | 2.36 |
| Python | 3.12.11 |

### 3.3 初期デプロイの推奨候補

| 項目 | 推奨候補 |
|---|---|
| CPU | 2 vCPU |
| メモリ | 2GiB以上 |
| OS | Linux |
| メモリアロケータ | glibc |
| Uvicornワーカー数 | 1 |

これらは現在のバックエンドの性能評価に基づく暫定的な構成である。

2GiBのメモリ制限を実際に適用した環境での負荷試験は未実施であり、将来的な全機能の動作を保証するものではない。

PLATEAUの前処理を実行する開発環境では、実行時に必要なデータ容量よりも多くのストレージを確保する必要がある。

---

## 4. 新規Codespacesの環境構築

### 4.1 Codespacesの作成

GitHub上のPhotoCycleリポジトリを開く。

https://github.com/hayato472/PhotoCycle

以下の手順でCodespacesを作成する。

1. 開発対象のブランチを選択する。
2. Codeメニューを開く。
3. Codespacesタブを選択する。
4. 新しいCodespaceを作成する。
5. DevContainerの初期化が完了するまで待つ。

通常はmainブランチを基準とする。

未統合の機能を開発する場合は、必要な機能が含まれているブランチを選択する。

### 4.2 DevContainer

設定ファイル：

```text
.devcontainer/devcontainer.json
```

主な設定：

| 項目 | 設定値 |
|---|---|
| コンテナ名 | PhotoCycle Development |
| ベースイメージ | mcr.microsoft.com/devcontainers/python:1-3.12-bookworm |
| Node.js | 24 |
| バックエンドポート | 8000 |
| フロントエンドポート | 5173 |
| 初期化スクリプト | bash .devcontainer/setup.sh |

VS CodeのPythonインタープリタには、以下の仮想環境が指定されている。

```text
${workspaceFolder}/backend/.venv/bin/python
```

### 4.3 自動セットアップ

DevContainerの作成後、以下のスクリプトが実行される。

```text
.devcontainer/setup.sh
```

実行内容：

1. Python 3.12の仮想環境を作成する。
2. pipを更新する。
3. backend/requirements.txtの依存関係をインストールする。
4. backend/.envが存在しない場合に.env.exampleをコピーする。
5. frontendでnpm ciを実行する。
6. frontend/.envが存在しない場合に.env.exampleをコピーする。

既存の.envファイルは上書きしない。

### 4.4 初期化結果の確認

リポジトリのルートディレクトリで実行する。

```bash
cd /workspaces/PhotoCycle
```

```bash
backend/.venv/bin/python --version
```

```bash
node --version
```

```bash
npm --version
```

```bash
backend/.venv/bin/python -m pip check
```

依存関係が正常な場合：

```text
No broken requirements found.
```

### 4.5 手動セットアップ

自動セットアップが失敗した場合は、原因を確認したうえで以下を実行する。

```bash
cd /workspaces/PhotoCycle
```

```bash
bash .devcontainer/setup.sh
```

この処理はPythonの依存関係のインストールおよびnpm ciを再実行する。

既存の仮想環境に含まれる不要なパッケージを完全に削除する処理ではない。

---

## 5. Python仮想環境と依存関係

### 5.1 仮想環境

仮想環境の配置場所：

```text
backend/.venv/
```

有効化する場合：

```bash
cd /workspaces/PhotoCycle/backend
```

```bash
source .venv/bin/activate
```

無効化する場合：

```bash
deactivate
```

### 5.2 仮想環境を直接使用する方法

仮想環境を有効化せずにPythonを実行することもできる。

backendディレクトリから実行する場合：

```bash
.venv/bin/python --version
```

リポジトリのルートディレクトリから実行する場合：

```bash
backend/.venv/bin/python --version
```

PhotoCycleの運用手順では、使用するPythonインタープリタを明確にするため、仮想環境内のPythonを直接指定する方法を主に使用する。

### 5.3 依存関係の同期

requirements.txtが更新された場合：

```bash
cd /workspaces/PhotoCycle/backend
```

```bash
.venv/bin/python -m pip install -r requirements.txt
```

```bash
.venv/bin/python -m pip check
```

### 5.4 ライブラリ追加時の注意

新しいライブラリを導入する場合は、以下を確認する。

- Python 3.12との互換性
- 既存ライブラリとの依存関係
- ライセンス
- CI環境でのインストール可否
- メモリおよび実行性能への影響

依存関係の更新後は、自動テストを実行する。

仮想環境そのものをGitHubへアップロードしない。

---

## 6. 環境変数の設定

### 6.1 バックエンド

設定例：

```text
backend/.env.example
```

現在の内容：

```dotenv
ODPT_API_KEY=
MAPBOX_ACCESS_TOKEN=
WEATHER_API_BASE_URL=https://api.open-meteo.com/v1
DATA_DIR=../data
```

実際の設定は以下に記述する。

```text
backend/.env
```

| 環境変数 | 役割 |
|---|---|
| ODPT_API_KEY | 公共交通オープンデータAPIの認証情報 |
| MAPBOX_ACCESS_TOKEN | バックエンドからMapbox APIを利用する際のトークン |
| WEATHER_API_BASE_URL | 気象APIのベースURL |
| DATA_DIR | データディレクトリの配置場所 |

現在の建物遮蔽判定および天体計算では、ODPTやMapboxのAPIキーを必要としない。

### 6.2 フロントエンド

設定例：

```text
frontend/.env.example
```

現在の内容：

```dotenv
VITE_API_BASE_URL=/api
VITE_MAPBOX_ACCESS_TOKEN=
VITE_PLATEAU_TILESET_URL=
```

| 環境変数 | 役割 |
|---|---|
| VITE_API_BASE_URL | バックエンドAPIのベースパス |
| VITE_MAPBOX_ACCESS_TOKEN | フロントエンドのMapbox用公開トークン |
| VITE_PLATEAU_TILESET_URL | PLATEAUの3D Tiles参照先 |

VITE_で始まる環境変数は、ブラウザ側のコードから参照可能になる。

秘密情報やサーバー専用の認証情報を設定してはならない。

### 6.3 設定管理

バックエンドの設定管理ファイル：

```text
backend/src/config/settings.py
```

Pydantic Settingsを使用して環境変数を読み込む。

設定値はget_settings()によって取得され、lru_cacheによりプロセス内で再利用される。

.envの変更を確実に反映するため、設定変更後はAPIサーバーを再起動する。

### 6.4 DATA_DIRの解決方法

DATA_DIRが絶対パスの場合、そのパスを使用する。

相対パスの場合、backendディレクトリを基準として解決する。

デフォルトのDATA_DIR=../dataは、以下を参照する。

```text
PhotoCycle/data/
```

DATA_DIRを変更する場合、必要なデータファイルを変更後の配置先に用意する必要がある。

前処理スクリプトは標準のリポジトリ内データ配置を使用するため、DATA_DIRを変更するだけで前処理の出力先も変更されるとは限らない。

---

## 7. データ管理

### 7.1 ディレクトリ構成

```text
PhotoCycle/
├── backend/
├── frontend/
├── preprocessing/
├── docs/
└── data/
    ├── raw/
    │   ├── plateau/
    │   └── astronomy/
    │       └── de440s.bsp
    ├── processed/
    │   └── buildings/
    │       ├── yokohama_hybrid_mesh.npz
    │       └── yokohama_hybrid_report.json
    ├── metadata/
    │   ├── plateau.json
    │   └── astronomy.json
    ├── visualization/
    └── cache/
```

### 7.2 各ディレクトリの役割

| ディレクトリ | 役割 |
|---|---|
| data/raw | ダウンロードした元データ |
| data/processed | アルゴリズムが利用する加工済みデータ |
| data/metadata | データの出典・仕様・整合性情報 |
| data/visualization | 可視化によって生成された画像やHTML |
| data/cache | ベンチマーク結果や一時的なキャッシュ |

### 7.3 Git管理方針

以下のディレクトリはGit管理対象外である。

```text
data/raw/
data/processed/
data/visualization/
data/cache/
```

前処理コード、設定、メタデータおよびドキュメントはGitで管理する。

新しいCodespacesを作成した場合、大容量データは自動的には取得されない。

実行用データは専用ZIPパッケージから導入できる。
ZIP自体は通常のGitコミットに含めない。

導入方法については第22章および
[実行用データパッケージ仕様](runtime_data_package.md)を参照する。
正式配布は再配布条件の確認後に行う。

### 7.4 データの保存容量

PLATEAUの元ZIPファイルは約2.78GBである。

さらに、抽出されたCityGML、中間生成ファイル、加工済みモデルなどの保存領域が必要となる。

ディスク容量の確認：

```bash
df -h /workspaces
```

データディレクトリの使用量：

```bash
du -sh data/raw data/processed data/cache
```

前処理の実行前に十分な空き容量を確認する。

横浜エリアの実行用データパッケージの実測容量は以下のとおりである。

| 項目 | 容量 |
|---|---:|
| 開発用データ全体 | 約4.2 GiB |
| 実行用データ15ファイル | 約47.79 MiB |
| 圧縮済みZIP | 約43.37 MiB |

ZIPの導入時には展開先および一時ファイル用の空き容量も必要となる。

---

## 8. PLATEAUデータの取得と生成

### 8.1 使用データ

| 項目 | 内容 |
|---|---|
| 提供元 | 国土交通省 Project PLATEAU |
| 対象地域 | 横浜市みなとみらい周辺 |
| データ年度 | 2024年度 |
| 形式 | CityGML |
| 使用LOD | LOD1・LOD2 |
| 取得メッシュ数 | 19 |
| 建物数 | 32,700 |
| 三角形数 | 960,952 |

詳細はplateau_preprocessing.mdを参照する。

### 8.2 元データのダウンロード

リポジトリのルートディレクトリで実行する。

```bash
cd /workspaces/PhotoCycle
```

```bash
backend/.venv/bin/python -u preprocessing/plateau/download.py
```

正常なZIPファイルが既に存在する場合は、ダウンロードを省略する。

### 8.3 整合性検証

```bash
backend/.venv/bin/python -u preprocessing/plateau/verify_archive.py
```

期待するファイルサイズ：

```text
2777093929 bytes
```

期待するMD5：

```text
2c99b5e91db110c36a65160a9b12735a
```

### 8.4 建物データの抽出

```bash
backend/.venv/bin/python -u preprocessing/plateau/extract.py
```

### 8.5 全メッシュの前処理

```bash
backend/.venv/bin/python -u preprocessing/plateau/build_all.py --all
```

処理内容：

- CityGML解析
- LOD1およびLOD2の形状取得
- 建物形状の検証
- 座標変換
- 三角形分割
- 建物単位のLOD統合

### 8.6 整合性検証

```bash
backend/.venv/bin/python -u preprocessing/plateau/validate_all_meshes.py
```

### 8.7 広域モデルの生成

```bash
backend/.venv/bin/python -u preprocessing/plateau/merge_all_meshes.py
```

必要な生成ファイル：

```text
data/processed/buildings/yokohama_hybrid_mesh.npz
data/processed/buildings/yokohama_hybrid_report.json
```

NPZファイルのサイズは現在の生成結果で約13.63MiBである。

### 8.8 レイキャスティングの検証

```bash
backend/.venv/bin/python -u preprocessing/plateau/test_region_raycast.py
```

建物モデルの整合性およびレイキャスティングの動作を確認する。

### 8.9 注意事項

対象メッシュ20件のうち、53391552は取得対象データに含まれていない。

欠落理由は未確認である。

現在のモデルは対象地域内の建物を表現したものであり、横浜市全域の建物モデルではない。

---

## 9. NASA JPL天体暦の取得と検証

### 9.1 使用データ

| 項目 | 内容 |
|---|---|
| 提供元 | NASA JPL / NAIF |
| データセット | DE440s |
| ファイル名 | de440s.bsp |
| 形式 | SPICE SPK |
| サイズ | 32,726,016 bytes |
| 使用天体 | 太陽・地球・月 |

### 9.2 ダウンロード

リポジトリのルートディレクトリで実行する。

```bash
backend/.venv/bin/python preprocessing/astronomy/download.py
```

### 9.3 整合性検証

```bash
backend/.venv/bin/python preprocessing/astronomy/verify_ephemeris.py
```

期待するMD5：

```text
3917ee56769db332790c751e2168843d
```

期待するSHA-256：

```text
c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2
```

MD5は提供元のチェックサムと照合した値であり、SHA-256は検証済みファイルから算出した値である。

### 9.4 必要ファイル

```text
data/raw/astronomy/de440s.bsp
data/metadata/astronomy.json
```

### 9.5 動作診断

```bash
backend/.venv/bin/python preprocessing/astronomy/inspect_sun.py
```

```bash
backend/.venv/bin/python preprocessing/astronomy/inspect_moon.py
```

```bash
backend/.venv/bin/python preprocessing/astronomy/inspect_events.py
```

天体暦の収録期間の両端には1日ずつの安全マージンを設けている。

詳細はastronomy_engine.mdを参照する。

---

## 10. バックエンドの起動と停止

### 10.1 開発時の起動

backendディレクトリに移動する。

```bash
cd /workspaces/PhotoCycle/backend
```

自動リロードを有効にする場合：

```bash
.venv/bin/python -m uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

ソースコードが変更された場合、アプリケーションプロセスが再起動される。

建物モデルおよび天体暦の初期化も再実行される。

### 10.2 通常起動

性能評価や安定動作の確認では、自動リロードを無効にする。

```bash
.venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 1
```

### 10.3 メモリ最適化設定による起動

Linux/glibc環境では、以下の起動方法を初期運用候補とする。

```bash
MALLOC_ARENA_MAX=2 .venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 1
```

MALLOC_ARENA_MAXはPythonアプリケーションの起動前に設定する。

この環境変数はglibcのメモリアリーナ数の上限を制御するものであり、プロセス全体のメモリ使用量に上限を設定するものではない。

### 10.4 ベンチマーク時の起動

アクセスログの出力による影響を抑える場合：

```bash
MALLOC_ARENA_MAX=2 .venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log
```

通常の開発および運用では、障害調査に必要なログを確保する。

### 10.5 起動時の処理

FastAPIのlifespanによって以下の初期化処理を実行する。

1. アプリケーション設定の取得
2. 建物モデルの読み込み
3. 建物モデルの整合性検証
4. レイキャスティングエンジンの初期化
5. レイキャスティングのウォームアップ
6. 天体暦の読み込み
7. 天体暦の整合性検証
8. AstronomyServiceの初期化

必要なデータファイルが存在しない場合は、対応するServiceを利用不可の状態とし、他の利用可能な機能の起動を継続する。

データの破損など、単純なファイル欠落以外の初期化エラーでは、起動に失敗する場合がある。

### 10.6 停止方法

サーバーを起動したターミナルでCtrl+Cを押す。

正常終了時にはlifespanの終了処理が実行され、天体暦Repositoryなどのリソースが解放される。

### 10.7 起動中のプロセス確認

別のターミナルで実行する。

```bash
pgrep -af uvicorn
```

ポート8000の使用状況：

```bash
ss -ltnp | grep ':8000'
```

同じポートで複数のAPIサーバーを起動しない。

---

## 11. APIの動作確認

### 11.1 Health API

```bash
curl -sS http://127.0.0.1:8000/api/health
```

期待するレスポンス：

```json
{
  "status": "ok"
}
```

Health APIの成功は、HTTPサーバーが応答可能であることを示す。

すべてのServiceが利用可能であることを保証するものではない。

### 11.2 建物遮蔽判定の状態確認

```bash
curl -sS http://127.0.0.1:8000/api/visibility/status
```

レスポンスのreadyがtrueであることを確認する。

### 11.3 天体計算の状態確認

```bash
curl -sS http://127.0.0.1:8000/api/astronomy/status
```

レスポンスのreadyがtrueであることを確認する。

### 11.4 太陽位置計算

```bash
curl -sS -X POST http://127.0.0.1:8000/api/astronomy/position -H 'Content-Type: application/json' -d '{"body":"sun","observer":{"latitude":35.4549,"longitude":139.6314,"ellipsoid_height_m":10},"datetime_value":"2027-01-01T12:00:00+09:00"}'
```

期待する主要な計算結果：

| 項目 | 期待値 |
|---|---:|
| 方位角 | 約184.115221度 |
| 高度角 | 約31.404772度 |
| 視直径 | 約0.541946度 |

浮動小数点演算やライブラリのバージョンによって微小な差が生じる可能性がある。

### 11.5 建物遮蔽判定

```bash
curl -sS -X POST http://127.0.0.1:8000/api/visibility/check -H 'Content-Type: application/json' -d '{"latitude":35.4549,"longitude":139.6314,"elevation":10,"azimuth":90,"altitude":0}'
```

現在の建物モデルでは、建物による遮蔽が検出されることを確認している。

### 11.6 Swagger UI

FastAPIの自動生成APIドキュメント：

```text
http://127.0.0.1:8000/docs
```

OpenAPI仕様：

```text
http://127.0.0.1:8000/openapi.json
```

Codespaces外部のブラウザからアクセスする場合は、Portsタブに表示されるポート8000の転送URLを使用する。

### 11.7 主なHTTPステータス

| ステータス | 意味 |
|---|---|
| 200 | 正常処理 |
| 404 | 指定されたエンドポイントが存在しない |
| 422 | 入力値の検証に失敗した |
| 503 | 必要なServiceが利用できない |
| 500 | 予期しないサーバー内部エラー |

ステータスAPIでは、Serviceが利用不可の場合でもHTTP 200でready=falseを返す設計となっている。

---

## 12. フロントエンドとの接続

### 12.1 起動方法

バックエンドとは別のターミナルを使用する。

```bash
cd /workspaces/PhotoCycle/frontend
```

```bash
npm run dev
```

開発時のフロントエンドポートは5173である。

### 12.2 API接続

開発時はViteのプロキシ設定を利用し、フロントエンドから/api以下のリクエストをバックエンドへ転送する構成を基本とする。

想定する接続：

```text
Browser
    |
    v
Vite :5173
    |
    | /api/*
    v
FastAPI :8000
```

フロントエンドの環境変数：

```dotenv
VITE_API_BASE_URL=/api
```

Viteのプロキシ設定はfrontend/vite.config.tsを確認する。

### 12.3 フロントエンドの依存関係

package-lock.jsonが更新された場合：

```bash
npm ci
```

ビルド確認：

```bash
npm run build
```

### 12.4 Codespacesのポート転送

Portsタブで以下のポートを確認する。

| ポート | 用途 |
|---|---|
| 8000 | PhotoCycle Backend |
| 5173 | PhotoCycle Frontend |

開発時は必要のないポートをPublicに設定しない。

本番環境ではViteの開発サーバーをそのまま使用せず、ビルド済みのフロントエンドを適切な配信環境から提供する。

---

## 13. メモリ管理と最適化

### 13.1 現在のメモリ構成

バックエンドでは、以下のデータおよび実行環境がメモリを使用する。

- Pythonインタープリタ
- FastAPIおよびUvicorn
- PLATEAU建物メッシュ
- レイキャスティング用の空間加速構造
- Skyfieldおよび天体暦
- NumPyなどの数値計算ライブラリ
- リクエスト処理中の中間配列
- スレッドプール
- JSONレスポンス

データファイルのサイズと、読み込み後のメモリ使用量は一致しない。

### 13.2 起動時のメモリ使用量

建物遮蔽判定および天体計算の両エンジンを初期化した状態の計測例：

| 指標 | 使用量 |
|---|---:|
| RSS | 339.63MiB |
| PSS | 330.93MiB |
| USS | 326.34MiB |
| HWM | 366.63MiB |

### 13.3 撮影時間帯の分割探索

撮影時間帯探索は最大24時間単位に分割する。

30日間の探索における単独プロセスの最大RSS：

| 条件 | 最大RSS |
|---|---:|
| 分割探索導入前 | 999.72MiB |
| 分割探索導入後 | 100.05MiB |

削減率は約89.99%である。

長期間探索では処理時間が増加するが、メモリ使用量の抑制を優先して採用する。

### 13.4 メモリアロケータ設定

新規起動したAPIサーバーに対して同一の負荷試験を実施した結果：

| 指標 | Default | Arena 2 |
|---|---:|---:|
| 同時実行数8の最大RSS | 801.43MiB | 666.14MiB |
| 負荷試験終了時RSS | 794.98MiB | 557.58MiB |
| 負荷試験終了時USS | 780.90MiB | 543.50MiB |
| ウォームアップ後USS増加量 | 300.01MiB | 43.73MiB |

Arena 2設定では、負荷試験終了時のRSSが約29.86%減少した。

ただし、同時実行数1の条件では最大RSSがわずかに増加している。

### 13.5 運用方針

Linux/glibc環境ではMALLOC_ARENA_MAX=2を初期設定候補とする。

この設定はアプリケーションコードに固定されていない。

現在のDevContainerおよびセットアップスクリプトにも自動適用されていないため、必要に応じて起動コマンドまたはデプロイ環境で設定する。

### 13.6 メモリリークに関する注意

反復負荷試験では、2回目のメモリ増加量が初回より大幅に減少した。

メモリの再利用が行われている可能性を支持する結果であるが、長期間にわたるメモリリークの不存在を証明したものではない。

詳細な評価結果はastronomy_benchmark.mdを参照する。

---

## 14. 並行処理とワーカー設定

### 14.1 Uvicornワーカー

初期運用ではUvicornワーカー数を1とする。

複数ワーカーを使用すると、各プロセスで建物モデルや天体暦の初期化が行われる。

共有可能なファイルページなどを除き、メモリ使用量が増加する可能性がある。

### 14.2 スレッドとプロセス

Uvicornワーカー数1は、すべてのリクエストを逐次処理することを意味しない。

FastAPIの同期エンドポイントはスレッドプールを利用するため、単一ワーカープロセス内でも複数リクエストが並行して処理される。

### 14.3 天体計算エンジン

天体計算エンジンでは、読み込み済みの天体暦Repositoryを複数の処理で共有する。

現在の検証範囲では、並行処理による計算結果の不一致は確認されていない。

そのため、天体計算全体を直列化する独自の排他ロックは導入していない。

### 14.4 建物遮蔽判定エンジン

レイキャスティングエンジンでは、共有する交差判定処理に対する排他制御を実装している。

この排他制御は現時点では維持する。

### 14.5 同時実行数

負荷試験では、同時実行数を4から8へ増加させても、重い混合ワークロードのスループットは大きく改善しなかった。

一方で、メモリ使用量は増加した。

このため、重い計算処理の同時実行数4程度を初期検討値とする。

ただし、現時点ではアプリケーション内にこの同時実行制限を実装していない。

### 14.6 計算量の制限

| 項目 | 現在の上限 |
|---|---:|
| 天体位置APIの一括計算 | 1,000時刻 |
| AstronomyServiceの位置一括計算 | 10,000時刻 |
| 天体イベント探索 | 31日間 |
| 撮影時間帯探索 | 31日間 |
| 撮影時間帯の分割単位 | 24時間 |
| 建物遮蔽判定APIの一括計算 | 1,000件 |

APIの入力制限は、内部Serviceの処理上限と必ずしも一致しない。

### 14.7 今後の検討

複数利用者によるアクセスを想定した段階で、以下を検討する。

- 重い計算処理の同時実行制限
- リクエストキュー
- レートリミット
- タイムアウト
- 計算結果のキャッシュ
- 重い処理のバックグラウンドジョブ化

---

## 15. ログおよびリソース監視

### 15.1 APIサーバーの確認

```bash
pgrep -af uvicorn
```

### 15.2 システム全体のメモリ

```bash
free -h
```

### 15.3 CPU情報

```bash
lscpu
```

### 15.4 ディスク容量

```bash
df -h /workspaces
```

### 15.5 プロセス単位のメモリ

まず、pgrepなどで対象となるUvicornプロセスのPIDを確認する。

対象PIDを入力して監視する場合：

```bash
read -rp "Uvicorn PID: " SERVER_PID
```

```bash
ps -p "$SERVER_PID" -o pid,ppid,%cpu,%mem,rss,vsz,etime,args
```

```bash
grep -E '^(VmRSS|VmHWM|VmSize|VmSwap|Threads):' "/proc/$SERVER_PID/status"
```

```bash
cat "/proc/$SERVER_PID/smaps_rollup"
```

PIDはサーバーを再起動するたびに変化する。

### 15.6 主な監視指標

| 指標 | 意味 |
|---|---|
| RSS | 物理メモリ上に存在するページの総量 |
| PSS | 共有ページを按分したメモリ量 |
| USS | プロセス専有のメモリ量 |
| HWM | カーネルが記録する最大RSS |
| VmSwap | スワップされたメモリ量 |
| Threads | スレッド数 |

### 15.7 コンテナのメモリ制限

cgroup v2環境の場合：

```bash
cat /sys/fs/cgroup/memory.max
```

```bash
cat /sys/fs/cgroup/memory.current
```

memory.maxがmaxの場合、当該cgroupに明示的なメモリ上限が設定されていないことを示す。

親cgroupやホスト環境による制約が存在しないことを保証するものではない。

memory.currentはUvicorn単体ではなく、対象cgroup全体のメモリ使用量を示す。

### 15.8 ログ管理

開発時はUvicornの起動ログ、アクセスログおよびエラーログをターミナルから確認する。

本番環境では以下の情報を記録できる構成を検討する。

- リクエストID
- エンドポイント
- HTTPステータス
- 処理時間
- 例外情報
- Serviceの初期化状態

APIキー、認証情報、利用者の正確な位置情報などを不要にログへ記録しない。

---

## 16. 自動テストとCI

### 16.1 全テストの実行

```bash
cd /workspaces/PhotoCycle/backend
```

```bash
.venv/bin/python -m pytest -q
```

PLATEAU建物モデルおよび天体暦を準備した環境で実行する。

2026年12月25日の最終回帰テスト結果：

```text
406 passed, 1 warning in 55.91s
```

### 16.2 データ不要のテスト

```bash
.venv/bin/python -m pytest -q -m "not integration"
```

最終確認結果：

```text
271 passed, 135 deselected, 1 warning in 2.91s
```

大容量データを必要とする統合テストを除外する。

### 16.3 統合テスト

```bash
.venv/bin/python -m pytest -q -m integration
```

実際の建物モデルおよび天体暦を利用するテストを対象とする。

必要なデータが存在しない場合は、データを準備してから実行する。

### 16.4 依存関係の確認

```bash
.venv/bin/python -m pip check
```

### 16.5 GitHub Actions

設定ファイル：

```text
.github/workflows/backend-ci.yml
```

現在の設定：

| 項目 | 内容 |
|---|---|
| Workflow名 | Backend CI |
| 実行契機 | Push / Pull Request |
| Runner | ubuntu-24.04 |
| Python | 3.12 |
| タイムアウト | 15分 |
| pipキャッシュ | 有効 |
| 依存関係の検証 | pip check |
| 統合テストの除外 | 有効 |
| リポジトリ権限 | contents: read |

CIでは以下を実行する。

```bash
python -m pytest -m "not integration" -v
```

CIが成功しても、実データを使用する統合テストが成功したことを意味しない。

### 16.6 残存警告

Starlette TestClientにおけるHTTPXの使用に関する非推奨警告が1件残存している。

現在のテストはすべて成功している。

ライブラリの更新時には互換性を確認し、警告への対応を検討する。

---

## 17. 障害発生時の対処方法

### 17.1 Pythonが実行できない

確認：

```bash
ls -l backend/.venv/bin/python
```

仮想環境が存在しない場合は、リポジトリのルートからセットアップを実行する。

```bash
bash .devcontainer/setup.sh
```

### 17.2 ModuleNotFoundError

正しいPythonインタープリタを使用しているか確認する。

```bash
backend/.venv/bin/python --version
```

依存関係を再同期する。

```bash
backend/.venv/bin/python -m pip install -r backend/requirements.txt
```

```bash
backend/.venv/bin/python -m pip check
```

### 17.3 ポート8000が使用中

以下を実行する。

```bash
pgrep -af uvicorn
```

```bash
ss -ltnp | grep ':8000'
```

既に起動しているAPIサーバーが存在する場合は、対象のターミナルでCtrl+Cを押して停止する。

他の開発者やシステムが使用しているプロセスを確認せずに終了しない。

### 17.4 Health APIに接続できない

確認項目：

- Uvicornが起動しているか
- 起動時に例外が発生していないか
- ポート番号が正しいか
- ホストが0.0.0.0に設定されているか
- Codespacesのポート転送が有効か

### 17.5 Visibility Serviceが利用できない

以下のファイルを確認する。

```bash
ls -lh data/processed/buildings/yokohama_hybrid_mesh.npz
```

```bash
ls -lh data/processed/buildings/yokohama_hybrid_report.json
```

ファイルが存在しない場合は、第8章のPLATEAU前処理を実行する。

存在する場合は、起動ログ、DATA_DIRおよびモデルの整合性を確認する。

### 17.6 Astronomy Serviceが利用できない

以下を確認する。

```bash
ls -lh data/raw/astronomy/de440s.bsp
```

```bash
ls -lh data/metadata/astronomy.json
```

整合性を再確認する。

```bash
backend/.venv/bin/python preprocessing/astronomy/verify_ephemeris.py
```

### 17.7 HTTP 422が返る

入力値の検証に失敗している可能性がある。

確認項目：

- 必須フィールドの不足
- 緯度・経度の範囲
- 日時のタイムゾーン
- 天体暦の安全な計算期間
- 一括計算件数の上限
- 探索期間の上限
- 不正な数値
- 未定義のフィールド

レスポンスのdetailを確認する。

### 17.8 HTTP 503が返る

必要なServiceが初期化されていない可能性がある。

対応するステータスAPIおよび起動ログを確認する。

### 17.9 メモリ使用量が大きい

以下を確認する。

- Uvicornワーカー数
- 同時リクエスト数
- 長期間の撮影時間帯探索
- 一括計算件数
- 他の開発プロセスのメモリ使用量
- glibcのメモリアリーナ設定

RSSが処理終了後に低下しないことだけを根拠に、メモリリークと判断しない。

反復負荷における増加傾向、USS、匿名メモリなども確認する。

### 17.10 プロセスが突然終了する

コンテナのメモリ不足やOOMによる終了の可能性がある。

cgroup v2環境では、利用可能であれば以下を確認する。

```bash
cat /sys/fs/cgroup/memory.events
```

oomやoom_killのカウンタを確認する。

これらのカウンタは対象cgroup全体の情報であるため、個別プロセスの終了原因はログなどと合わせて判断する。

### 17.11 フロントエンドからAPIへ接続できない

以下を確認する。

- バックエンドの起動状態
- フロントエンドの起動状態
- VITE_API_BASE_URL
- Viteのプロキシ設定
- ブラウザの開発者ツールに表示される通信エラー

.envの変更後はフロントエンドを再起動する。

---

## 18. デプロイ時の推奨構成

### 18.1 初期構成

```text
Frontend Hosting
        |
        | HTTPS
        v
Reverse Proxy / Managed Ingress
        |
        v
FastAPI / Uvicorn
        |
        +-- Visibility Engine
        |
        +-- Astronomy Engine
        |
        +-- Runtime Data
```

### 18.2 推奨候補

| 項目 | 初期設定候補 |
|---|---|
| CPU | 2 vCPU |
| メモリ | 2GiB以上 |
| Uvicornワーカー | 1 |
| 自動リロード | 無効 |
| MALLOC_ARENA_MAX | 2 |
| 通信 | HTTPS |
| データ配置 | 永続ストレージまたはビルド時配置 |

MALLOC_ARENA_MAXはLinux/glibc環境を前提とする。

### 18.3 本番用データ

現在の撮影検索機能を動作させるための主要な
実行時データは以下のとおりである。

```text
data/
├── raw/
│   ├── astronomy/
│   │   └── de440s.bsp
│   └── geoid/
│       └── jp_gsi_gsigeo2011.tif
├── processed/
│   ├── buildings/
│   │   ├── yokohama_hybrid_mesh.npz
│   │   └── yokohama_hybrid_report.json
│   ├── terrain/
│   │   ├── yokohama_dem.tif
│   │   └── yokohama_dem_source.tif
│   ├── candidates/
│   │   └── shooting_candidates.parquet
│   └── landmarks/
│       ├── landmarks.json
│       └── cosmo_clock_21.npz
└── metadata/
    ├── astronomy.json
    ├── geoid.json
    ├── dem.json
    ├── candidates.json
    ├── landmarks.json
    └── cosmo_clock_21.json
```

各ファイルの詳細およびデータ依存関係については、
第21節および関連する個別仕様書を参照する。

上記15ファイルは、現行の横浜エリアにおける
実行用データパッケージの構成である。

一時ディレクトリに展開したデータを使用し、
主要APIの独立データ環境検証13項目に成功している。

ただし、完全に新規の実行環境での検証や、
全機能に対する必要最小構成の証明は行っていない。

本番環境で毎回PLATEAUの大容量ZIPをダウンロードし、
全前処理を実行する構成は避ける。

事前生成した実行時データを配置する方式を実装済みである。

パッケージ生成、整合性検証、導入および
独立データ環境での主要API検証は完了している。

本番環境への導入と正式配布については、
ライセンス確認および追加の運用検証後に行う。

### 18.4 起動コマンド例

backendディレクトリを作業ディレクトリとする場合：

```bash
MALLOC_ARENA_MAX=2 .venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 1
```

デプロイ先がポート番号を環境変数で指定する場合は、そのサービスの仕様に合わせる。

### 18.5 ヘルスチェックとReadiness

現在のHealth API：

```text
GET /api/health
```

Serviceの状態確認：

```text
GET /api/visibility/status
GET /api/astronomy/status
```

Health APIだけでは必要なデータの読み込みが完了していることを保証できない。

本番運用では、必要なServiceがすべて利用可能かを判定する統合Readiness APIの導入を検討する。

### 18.6 本番環境での追加検証

- コンテナメモリ制限下での起動
- 長時間の連続負荷
- 複数利用者の同時アクセス
- レートリミット
- リクエストタイムアウト
- 異常終了後の復旧
- HTTPS経由の応答時間
- 外部APIの障害時動作
- ログおよび監視機能
- データ更新手順

現時点ではデプロイ先を確定していない。

---

## 19. セキュリティと共同開発

### 19.1 APIキー管理

以下のファイルをGitHubへアップロードしない。

```text
backend/.env
frontend/.env
```

設定例のみをGitで管理する。

```text
backend/.env.example
frontend/.env.example
```

.env.exampleには実際の認証情報を記述しない。

### 19.2 Git除外設定の確認

```bash
git check-ignore -v backend/.env frontend/.env backend/.venv frontend/node_modules
```

データファイルの除外確認：

```bash
git check-ignore -v data/raw/astronomy/de440s.bsp data/processed/buildings/yokohama_hybrid_mesh.npz
```

.gitignoreは既にGitで追跡されているファイルを自動的に追跡対象から除外するものではない。

誤って追跡された秘密情報は、現在のファイルから削除するだけでなく、認証情報の失効・再発行などの対応が必要となる。

### 19.3 Git管理対象外

現在の主な除外対象：

- Python仮想環境
- Pythonキャッシュ
- node_modules
- フロントエンドのビルド成果物
- 環境変数ファイル
- 元データ
- 加工済みデータ
- 可視化データ
- キャッシュ
- ログ

### 19.4 ブランチ管理

mainブランチを安定した開発基盤として使用する。

機能開発はfeatureブランチで実施する。

例：

```text
feature/plateau-data
feature/visibility-engine
feature/astronomy
feature/visibility-integration
```

### 19.5 コミット前の確認

```bash
git status --short
```

```bash
git diff --check
```

```bash
git diff --stat
```

意図しないファイルや秘密情報が含まれていないことを確認する。

### 19.6 Pull Request

機能開発が完了した場合はPull Requestを作成する。

Pull Requestには以下を記載する。

- 実装した機能
- 変更したファイル
- 設計上の判断
- テスト結果
- 性能評価結果
- 既知の制約
- 共同開発者が追加で実施する作業

CIの結果とレビュー内容を確認してからmainへ統合する。

### 19.7 ベンチマーク結果の保存

ベンチマークのJSONファイルはdata/cache/astronomy/に保存される。

このディレクトリはGit管理対象外である。

Codespacesの削除によって計測結果が失われる可能性があるため、必要な結果は別途バックアップする。

主要な評価結果はastronomy_benchmark.mdに記録する。

### 19.8 公開時のセキュリティ

現時点では利用者認証や本番用レートリミットを実装していない。

公開前に以下を検討する。

- APIの入力制限
- リクエストサイズ制限
- レートリミット
- 重い計算処理の同時実行制限
- HTTPS
- CORS
- APIキーの権限制限
- 依存ライブラリの脆弱性管理
- 利用者の位置情報の取り扱い

---

## 20. 運用上の残存課題

### 20.1 性能

従来の天体計算・建物遮蔽判定APIに関する
主要性能目標は12件すべて達成した。

追加性能目標を含めると14件中13件を達成している。

30日間の撮影時間帯探索では、
p95が4,099.86msとなり、
追加目標の4,000msを超過した。

高精度フレーミングAPI統合後の追加ベンチマークでは、
以下の平均応答時間を計測した。

| 処理 | 平均応答時間 |
|---|---:|
| 通常撮影検索 | 3,050.309ms |
| 上位1件のフレーミング付き検索 | 3,240.620ms |
| 上位3件のフレーミング付き検索 | 4,319.861ms |
| 上位5件のフレーミング付き検索 | 5,180.428ms |
| 通常個別評価 | 11.684ms |
| フレーミング付き個別評価 | 234.324ms |

通常検索の暫定目標2秒および上位1件の
フレーミング付き検索の暫定目標3秒は未達成である。

計測は気象情報取得を無効化し、
ウォームアップ後に直列実行した結果である。
実ネットワーク通信時間および同時アクセス時の
性能は含まない。

今後は通常検索の高速化、計算結果の再利用、
キャッシュ導入および同時実行時の性能検証を行う。

詳細はshooting_search_api.mdおよび第21節を参照する。

### 20.2 メモリ

MALLOC_ARENA_MAX=2によるメモリ使用量の改善を確認した。

ただし、比較回数は限定的であり、本番環境での再評価が必要である。

長時間負荷におけるメモリリークの不存在は確認していない。

### 20.3 実装

今後の主な実装課題は以下のとおりである。

- DEMによる地形遮蔽判定
- 建物モデルの対象範囲外における遮蔽評価
- 天体およびランドマークの詳細遮蔽形状の提供
- フロントエンド表示とバックエンド幾何モデルの整合性検証
- 撮影候補地点の実際の立入可否および安全性の検証
- 構図・可視性・気象条件を統合した撮影可能時間帯探索
- シェアサイクル情報の統合
- 移動経路および到着時刻の計算
- 到着時刻を考慮した撮影地点・構図の推薦
- 撮影ルートの最適化

天体計算と建物遮蔽判定の統合、高さ基準の変換、
撮影候補地点検索、撮影構図評価、気象情報の統合、
高精度フレーミングおよび関連APIは実装済みである。

ただし、実装済みであることは、
現実の撮影可能性や完全な可視性を保証するものではない。

### 20.4 運用

- 統合Readiness APIの実装
- 重い処理の同時実行制限
- 計算結果のキャッシュ
- 長時間負荷試験
- 本番環境のメモリ制限下での検証
- 外部APIの障害対応
- データ更新およびバックアップ手順
- 外部データの再配布条件確認
- 実行用データパッケージの正式配布
- 新規Codespacesおよび本番環境での導入検証
- 本番環境のログ・監視機能

### 20.5 既知の技術的課題

- Starlette TestClientの非推奨警告
- 天頂付近のPowell法におけるSciPy RuntimeWarning
- 天体暦の安全な計算期間のステータスAPIへの明示
- 極端な日付入力に対するオーバーフロー対策
- 高緯度地域における短時間の状態遷移の追加検証
- 全テストを単一プロセスで実行した際の途中終了原因の調査

関連テストを個別プロセスで実行した回帰検証では、
全対象ファイルの正常終了を確認している。

ただし、単一プロセスでの全件実行における
途中終了原因は特定できていない。

### 20.6 現段階の評価

現在のバックエンドでは、天体計算、建物遮蔽判定、
高さ基準の変換、撮影候補地点検索、構図評価、
気象評価および高精度フレーミングを統合している。

指定地点・指定日時における天体可視性評価と、
撮影候補地点の検索・個別評価をAPIとして提供する。

実行用データ管理機能についても、生成、検証、導入、
独立データ環境での主要API検証を完了している。

今後はデータ配布条件の確認、共同開発環境での導入、
詳細遮蔽形状の提供および検索性能の改善を進める。

本ドキュメントは現在の実装に対応する開発・運用手順書であり、PhotoCycle全体の本番運用が完成していることを示すものではない。

---

Document: PhotoCycle Backend Runtime and Operations Guide
Last Updated: 2026-12-30
Status: Runtime packaging implemented; distribution and production validation pending
## 21. 撮影検索・高精度フレーミング機能

本節は撮影検索APIおよび高精度フレーミング統合後の
バックエンド構成を記録する。

既存セクションに記載された開発状況や必要データの一覧と
差異がある場合、撮影検索機能については本節を優先する。

### 21.1 実装済み機能

- 撮影候補地点の検索
- 太陽および月の位置計算
- PLATEAU建物メッシュによる遮蔽判定
- 天体可視性評価
- ランドマーク可視性評価
- 通常構図評価
- 詳細構図評価
- 気象評価
- 総合撮影スコア
- 撮影候補ランキング
- 高精度フレーミング
- 推奨水平・垂直画角
- 画像内の投影境界矩形

### 21.2 必要なデータ

デフォルトのDATA_DIRをリポジトリ直下のdataとした場合、
撮影検索サービスおよび関連サービスが使用する主なファイルは
以下のとおりである。

| 用途 | ファイル |
|---|---|
| 建物メッシュ | data/processed/buildings/yokohama_hybrid_mesh.npz |
| 建物メッシュ情報 | data/processed/buildings/yokohama_hybrid_report.json |
| 天体暦 | data/raw/astronomy/de440s.bsp |
| 天体暦情報 | data/metadata/astronomy.json |
| ジオイド | data/raw/geoid/jp_gsi_gsigeo2011.tif |
| ジオイド情報 | data/metadata/geoid.json |
| DEM | data/processed/terrain/yokohama_dem.tif |
| DEM出典情報 | data/processed/terrain/yokohama_dem_source.tif |
| DEMメタデータ | data/metadata/dem.json |
| 撮影候補地点 | data/processed/candidates/shooting_candidates.parquet |
| 候補地点情報 | data/metadata/candidates.json |
| ランドマーク定義 | data/processed/landmarks/landmarks.json |
| 合成ランドマーク | data/processed/landmarks/cosmo_clock_21.npz |
| ランドマーク情報 | data/metadata/landmarks.json |
| 合成モデル情報 | data/metadata/cosmo_clock_21.json |

実際の参照パスはバックエンドの設定を正とする。

上記は実行時に使用するデータの一覧であり、
全ファイルが撮影検索サービスの必須依存関係であることを
意味しない。

### 21.3 データ共有上の注意

以下のディレクトリはGit管理対象外である。

- data/raw/
- data/processed/
- data/visualization/
- data/cache/

したがって、GitHubからリポジトリを取得しただけでは、
実データによる撮影検索を実行できない場合がある。

必要なデータは、別途取得・生成するか、
実行用データパッケージを使用して導入する。

パッケージの生成、整合性検証、導入および
独立データ環境での主要API検証は完了している。

共同開発者への正式配布と新規Codespacesでの
動作確認は今後の作業とする。

詳細は第22章を参照する。

### 21.4 サービス依存関係

撮影検索サービスは主に以下の機能を利用する。

- 建物メッシュおよびレイキャスティング
- 天体位置計算
- ジオイドによる高さ変換
- 撮影候補地点リポジトリ
- ランドマークリポジトリ
- 天体可視性評価
- 気象評価

気象情報が利用できない場合でも、
撮影検索は継続可能である。

### 21.5 起動

```bash
cd /workspaces/PhotoCycle/backend
source .venv/bin/activate

python -m uvicorn src.main:app \
    --host 0.0.0.0 \
    --port 8000
```

### 21.6 準備状態の確認

```bash
curl -sS \
    http://127.0.0.1:8000/api/shooting/status \
    | python -m json.tool
```

実データをロードした環境での確認値:

- ready: true
- candidate_count: 6692
- landmark_count: 11
- synthetic_model_count: 1

ready=falseの場合、起動ログおよびデータファイルの
存在を確認する。

/api/healthが正常でも、
撮影検索サービスが利用できるとは限らない。

### 21.7 撮影検索の動作確認

```bash
curl -sS --max-time 120 \
    -X POST \
    http://127.0.0.1:8000/api/shooting/search \
    -H "Content-Type: application/json" \
    -d '{
        "latitude": 35.4549,
        "longitude": 139.6314,
        "radius_m": 2000,
        "body": "sun",
        "datetime_value": "2026-12-29T16:00:00+09:00",
        "quality": "standard",
        "limit": 3,
        "include_framing": true,
        "framing_limit": 3
    }' | python -m json.tool
```

### 21.8 テスト

```bash
cd /workspaces/PhotoCycle/backend

python -m pytest \
    tests/test_shooting_framing_api.py \
    tests/test_shooting_framing_service.py \
    -v --tb=short
```

確認結果:

- APIテスト: 26件成功
- 専用サービステスト: 12件成功
- 合計: 38件成功

既存アルゴリズムの回帰テスト:

```bash
python -m pytest \
    tests/test_camera_framing.py \
    tests/test_framed_composition.py \
    tests/test_framing_optimizer.py \
    tests/test_framing_verification.py \
    -q
```

確認結果: 450件成功

バックエンド全体のテストについては、
全テストファイルの個別実行に成功した実績がある。

全件を単一プロセスで実行した際の途中終了については、
原因を確定できていない。

### 21.9 性能ベンチマーク

起動中のバックエンドサーバーを停止してから実行する。

```bash
cd /workspaces/PhotoCycle/backend

/usr/bin/time -v env PYTHONPATH=. python \
    ../preprocessing/validation/benchmark_shooting_framing_api.py \
    --repeat 5 \
    --output /tmp/photocycle-framing-benchmark.json
```

計測結果:

| 項目 | 実測値 |
|---|---:|
| バックエンド起動 | 3.049秒 |
| 通常検索 | 3.050秒 |
| 詳細検索1件 | 3.241秒 |
| 詳細検索3件 | 4.320秒 |
| 詳細検索5件 | 5.180秒 |
| 通常個別評価 | 11.684ms |
| 詳細個別評価 | 234.324ms |
| 最大RSS | 707764 KiB |
| 全体実行時間 | 90.32秒 |
| スワップ発生回数 | 0 |
| 終了ステータス | 0 |

外部気象API無効、FastAPI TestClient、
ウォームアップ済み、各条件5回の逐次実行である。

実際のネットワーク通信や同時アクセス性能は含まない。

### 21.10 フロントエンドとの推奨連携

通常検索で候補一覧を取得し、
候補選択時に高精度個別評価を実行する方式を推奨する。

詳細仕様:

- shooting_search_api.md
- shooting_composition_engine.md
- shooting_framing_engine.md

### 21.11 残存課題

- 通常検索2秒以内の暫定性能目標
- リクエスト間キャッシュの導入
- 詳細な遮蔽形状のAPI提供
- 地形遮蔽の評価
- 実行用データの再配布条件確認および正式共有
- 共同開発者の新規環境での再現性検証
- 外部通信を含む性能評価
- 同時アクセスおよび長時間稼働の検証
- Starlette TestClientに関する非推奨警告
- 実際の撮影画像との比較検証


### 21.12 API統合後の最終回帰検証

高精度フレーミングAPI統合後に、
関連する17個のテストファイルを個別プロセスで実行した。

| 項目 | 結果 |
|---|---:|
| 対象テストファイル | 17 |
| 成功ファイル | 17 |
| 失敗ファイル | 0 |
| 成功テスト | 1304 |
| 失敗テスト | 0 |
| 警告 | 11 |

検証対象:

- 撮影候補地点API
- 天体可視性および可視性API
- 通常・詳細構図評価
- カメラフレーミング
- 最適化目的関数
- カメラ方向最適化
- 天頂付近の最適化
- 投影境界および幾何学的検証
- バッチレイカバレッジ判定
- 高精度フレーミングサービス
- 高精度フレーミングAPI

Starlette TestClientに関する非推奨警告3件と、
天頂付近のPowell法に関するSciPy RuntimeWarning
8件が発生したが、全テストが成功した。

本検証は関連テストの回帰検証であり、
バックエンド全テストの一括実行結果ではない。

## 22. 実行用データパッケージ

### 22.1 概要

バックエンドの実行に必要なデータを、
専用のZIPパッケージとして管理する。

共同開発者が大容量の元データを取得し、
前処理を再実行する負担を削減する。

パッケージ名:

photocycle-runtime-yokohama-v1

詳細仕様:

- [実行用データパッケージ](runtime_data_package.md)
- [外部データライセンス管理](data_licenses.md)

### 22.2 実装構成

実行用データ管理機能は preprocessing/runtime/
に配置する。

| ファイル | 役割 |
|---|---|
| manifest.py | パッケージ構成定義 |
| build_package.py | ZIP生成 |
| verify_package.py | 整合性検証 |
| install_package.py | データ導入 |
| verify_runtime.py | 独立データ環境でのAPI検証 |
| test_verify_package.py | 異常系パッケージ検証 |
| test_install_package.py | 導入機能の自動テスト |

バックエンドの計算アルゴリズムから独立した
データ管理モジュールとして実装する。

### 22.3 データ規模

| 項目 | 数値 |
|---|---:|
| 実行用データファイル数 | 15 |
| マニフェスト数 | 1 |
| 展開データサイズ | 50108416 bytes |
| ZIPサイズ | 45476627 bytes |
| ZIPサイズ | 約43.37 MiB |
| 建物数 | 32700 |
| 建物メッシュ頂点数 | 1693501 |
| 建物メッシュ三角形数 | 960952 |
| 撮影候補地点数 | 6692 |
| ランドマーク数 | 11 |

従来の開発用データ全体は約4.2 GiBであり、
実行に必要なファイルに限定することで、
転送容量を約99%削減した。

### 22.4 パッケージ生成

リポジトリルートで実行する。

```bash
python -m preprocessing.runtime.build_package     --output /tmp/photocycle-runtime-yokohama-v1.zip
```

既存のZIPは上書きしない。

生成時には対象ファイルのサイズとSHA-256を
マニフェストに記録する。

### 22.5 パッケージ検証

```bash
python -m preprocessing.runtime.verify_package     /tmp/photocycle-runtime-yokohama-v1.zip
```

ZIP内の構成、サイズ、重複エントリ、
シンボリックリンク、SHA-256を検証する。

検証結果:

- 実行用データ: 15/15成功
- 異常系パッケージ: 5/5拒否成功

### 22.6 データ導入

事前確認:

```bash
python -m preprocessing.runtime.install_package     /tmp/photocycle-runtime-yokohama-v1.zip     --dry-run
```

正式導入:

```bash
python -m preprocessing.runtime.install_package     /tmp/photocycle-runtime-yokohama-v1.zip
```

既存ファイルと内容が一致する場合はスキップする。

異なる内容のファイルが存在する場合は、
上書きせずに導入を中止する。

処理中に例外が発生した場合は、
新規配置ファイルのロールバックを試みる。

### 22.7 独立データ環境での動作確認

```bash
python -m preprocessing.runtime.verify_runtime     /tmp/photocycle-runtime-yokohama-v1.zip
```

ZIPを一時ディレクトリに展開し、
子プロセスのDATA_DIRを切り替えて検証する。

検証対象:

- データディレクトリの分離
- 実行用ファイル構成
- Health API
- 撮影候補地点API
- 天体可視性API
- 撮影検索サービスの準備状態
- ランドマーク取得
- 通常撮影検索
- 高精度フレーミング付き検索
- 検索順位とスコアの一致
- 個別撮影評価

検証結果: 13/13成功。

検証終了後に一時ディレクトリを削除する。

### 22.8 性能検証

| 項目 | 計測値 |
|---|---:|
| バックエンド起動 | 3296.313 ms |
| 近傍撮影候補地点検索 | 37.848 ms |
| 天体可視性判定 | 25.009 ms |
| 通常撮影検索 | 3430.013 ms |
| フレーミング付き検索3件 | 4292.872 ms |
| 個別撮影評価 | 222.289 ms |
| 検証全体 | 15.63秒 |
| 最大RSS | 708496 KiB |
| 終了コード | 0 |

既存のPython仮想環境を使用し、
外部気象APIを無効化した状態で検証した。

FastAPI TestClientによる単回計測であり、
実ネットワークの通信時間は含まない。

### 22.9 導入プログラムのテスト

```bash
python -m pytest     preprocessing/runtime/test_install_package.py -v
```

結果: 16件成功、失敗0件、0.35秒。

検証内容:

- 新規導入
- 再導入
- ドライラン
- 一部導入済みデータへの対応
- 既存ファイルとの競合
- ディレクトリ競合
- シンボリックリンクの拒否
- 破損パッケージの拒否
- 導入途中のロールバック
- 導入後検証失敗時のロールバック
- 既存ファイルの保護

実データを用いた導入検証でも、
15ファイルの新規配置と再導入時の
15ファイルのスキップを確認した。

### 22.10 共同開発環境への配布

ソースコードと実行用データを分離して管理する。

実行用ZIPを通常のGitコミットに含めない。

データの再配布条件を確認した後、
正式な配布方法を決定する。

共同開発者は導入プログラムを使用し、
バックエンドの起動とAPIの準備状態を確認する。

### 22.11 制約と残存課題

- 外部データの再配布条件確認は未完了。
- 共同開発者の新規Codespacesでは未検証。
- 実行用ZIPの正式配布は未実施。
- パッケージの電子署名は未実装。
- 導入記録の永続保存は未実装。
- 強制終了や同時導入への完全な保護は未実装。
- ハードリンク対応ファイルシステムが必要。
- 外部気象APIを有効化した統合検証は未実施。
- バックエンド全テストの再実行は未実施。
- 詳細な遮蔽形状のAPI提供は未実装。

## 23. 実行用データのライセンス管理

### 23.1 目的

実行用データの取得元、ライセンス、
出典表記、加工内容および配布承認状態を管理する。

### 23.2 実装内容

- data/metadata/runtime_licenses.json
- preprocessing/runtime/verify_licenses.py
- preprocessing/runtime/generate_attributions.py
- preprocessing/runtime/test_verify_licenses.py
- preprocessing/runtime/test_generate_attributions.py

6提供元および15実行用ファイルを管理する。

構造検証、共同開発者向け配布承認確認、
一般公開向け配布承認確認を実装した。

出典表記文書をMarkdown形式で生成できる。

### 23.3 関連仕様書

- docs/data_licenses.md
- docs/runtime_data_package.md

### 23.4 検証結果

| 項目 | 結果 |
|---|---|
| 新規自動テスト | 69/69 |
| 既存導入機能を含むテスト | 85/85 |
| ZIP整合性 | 15/15 |
| パッケージ異常系 | 5/5 |
| 独立データ環境API検証 | 13/13 |
| 撮影候補地点 | 6692 |
| 建物 | 32700 |
| ランドマーク | 11 |
| 検索順位・スコア | 変更なし |

### 23.5 性能計測

| 項目 | 計測値 |
|---|---:|
| バックエンド起動 | 3874.666 ms |
| 通常撮影検索 | 5826.334 ms |
| フレーミング付き検索3件 | 13615.813 ms |
| 個別撮影評価 | 448.041 ms |

単回計測であり、以前との性能差の原因は未特定。
今後の性能改善工程で再計測する。

### 23.6 配布状態

- 共同開発者向け配布: pending
- 一般公開向け配布: pending

管理機能の実装完了は、
実行用データの正式な配布許可を意味しない。

### 23.7 バックエンドへの影響

計算アルゴリズム、API仕様、
実行用ZIPの構成および導入処理は変更していない。

今回の回帰検証では既存機能の動作を確認した。
バックエンド全テストの一括実行は行っていない。

## 24. 共同開発環境のセットアップ

共同開発者向けの環境構築、実行用データの導入、
サーバー起動、API接続検証およびトラブルシューティングは、
[共同開発環境セットアップ仕様書](developer_setup.md)を参照する。

Viteのプロキシを経由した主要6 APIの通信検証は成功している。

ただし、共同開発者へのデータ配布条件の確定、
独立した開発環境への導入およびフロントエンドの
実撮影地点検索との接続検証は未完了である。

## 撮影検索のキャッシュ運用

建物やランドマーク、標高データの差し替え時は全ワーカーを再起動する。
キャッシュはワーカーごとに独立しており、複数ワーカーではプロセス数に応じてメモリを消費する。
上限と再測定の手順は[撮影地点検索の性能と検証方法](shooting_search_performance.md)を参照。

## 撮影可能時間帯検索（B11）

既存の撮影評価サービスを再利用し、
時間方向の天体位置バッチ計算と区間抽出を行う。

エンドポイント: POST /api/shooting/windows

追加の実行時データは不要である。
既存の撮影検索用実行時データを使用する。

地形評価を有効にする場合はDEMが必要となる。
気象情報を有効にする場合は既存WeatherServiceを利用する。

- [技術仕様](shooting_time_search.md)
- [API連携ガイド](frontend_shooting_time_guide.md)
- [性能検証報告](shooting_time_performance.md)

## シェアサイクル連携（B12）

### 概要

HELLO CYCLINGおよびドコモ・バイクシェアの
GBFS 2.3公開フィードを利用する。

座標または撮影候補IDから
周辺のシェアサイクルポートを検索できる。

### 関連ドキュメント

- [API仕様書](bikeshare_api.md)
- [フロントエンド連携ガイド](frontend_bikeshare_guide.md)
- [アーキテクチャ](bikeshare_architecture.md)
- [データ仕様](bikeshare_data_sources.md)
- [性能検証](bikeshare_performance.md)

### 起動条件

既存のバックエンド依存関係を使用する。

シェアサイクル専用の実行用データファイルは不要である。

検証済みの公開GBFSエンドポイントでは
APIキーなしでデータを取得できた。

撮影候補IDによる検索には
既存の撮影候補データが必要である。

座標検索は撮影候補データに依存しない。

### 起動方法

リポジトリ直下から以下を実行する。

    cd backend
    MALLOC_ARENA_MAX=2 .venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 1

FastAPIのlifespanでシェアサイクルサービスを初期化する。

初期化時にGBFSへの外部通信は行わない。

### 状態確認

    curl -s http://127.0.0.1:8000/api/bikeshare/status

readyはサービス初期化状態を示す。

ready=trueはGBFSの取得成功を意味しない。

初回取得前のフィードキャッシュ状態はemptyである。

### 動作確認

    curl -s http://127.0.0.1:8000/api/bikeshare/providers

    curl -s 'http://127.0.0.1:8000/api/bikeshare/stations/nearby?latitude=35.45&longitude=139.64&radius_m=500&purpose=all'

状態確認と事業者一覧では外部通信は発生しない。

検索ではキャッシュ状態に応じて
外部GBFS通信が発生する。

### キャッシュ運用

基本情報と稼働状況のキャッシュは独立して管理する。

フィードのTTLをキャッシュ有効期間として使用する。

TTLが0の場合は60秒を使用する。

取得失敗後の再試行待機時間は既定値60秒である。

更新失敗時は正常な取得済みデータを保持する。

個別ポートの情報鮮度はキャッシュの
有効期間とは別に判定する。

キャッシュおよび空間インデックスは
プロセス内メモリに保持される。

複数ワーカー間では共有されない。

複数ワーカーの利用はメモリ消費量と
外部通信回数を増加させる可能性がある。

現段階では1ワーカー構成を推奨する。

### 障害対応

一部事業者のデータ取得に問題がある場合、
partial=trueの検索結果が返されることがある。

全対象事業者の基本情報が利用不能の場合は
HTTP 503となる。

古い稼働情報は現在の利用可能性として扱わない。

障害時に短時間で連続再試行しない。

### テスト

リポジトリ直下から以下を実行する。

    cd backend
    MALLOC_ARENA_MAX=2 .venv/bin/python -m pytest tests/test_bikeshare_api.py -q

保存済み実データを用いた検証は
リポジトリ直下で以下を実行する。

    MALLOC_ARENA_MAX=2 backend/.venv/bin/python preprocessing/validation/validate_bikeshare_api.py

保存済みの検証データが必要である。

### 性能と制約

保存済み実データによるHTTP API測定では、
キャッシュ利用時のP95は5ms未満であった。

公開GBFSを使用した別測定では
初回検索約2.55秒、再検索3.83msであった。

通信環境によって応答時間は変動する。

本番環境における負荷耐性は追加検証が必要である。

貸出・返却可能性は保証しない。

道路距離、経路探索、到着時刻連携は
後続の開発工程で実装する。

データ提供元の利用条件および公開条件は
一般公開前に確認する必要がある。

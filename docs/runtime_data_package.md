# PhotoCycle Runtime Data Package

## 1. 目的

PhotoCycleのバックエンドを動作させるために必要な
実行時データを、小規模なZIPパッケージとして管理する。

共同開発者が大容量の元データを取得したり、
前処理を再実行したりする必要を削減する。

## 2. パッケージ仕様

| 項目 | 内容 |
|---|---|
| パッケージ名 | photocycle-runtime-yokohama-v1 |
| スキーマバージョン | 1 |
| ファイル形式 | ZIP |
| 圧縮方式 | DEFLATE |
| 対象地域 | 横浜市の対象エリア |
| 実行用ファイル数 | 15 |
| マニフェスト数 | 1 |
| 整合性検証 | SHA-256 |
| 最大展開サイズ | 512 MiB |

## 3. パッケージ構成

```text
photocycle-runtime-yokohama-v1.zip
├── runtime_manifest.json
└── data/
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

## 4. 実装構成

| ファイル | 役割 |
|---|---|
| manifest.py | パッケージ名・対象ファイル定義 |
| build_package.py | ZIP生成 |
| verify_package.py | ZIP構成・SHA-256検証 |
| verify_runtime.py | 独立データ環境でのAPI検証 |
| install_package.py | 実行用データ導入 |
| test_verify_package.py | パッケージ異常系検証 |
| test_install_package.py | 導入機能の自動テスト |

実装は preprocessing/runtime/ に配置する。

## 5. マニフェスト

runtime_manifest.json は以下の情報を保持する。

- schema_version
- package_name
- created_at_utc
- source_git_commit
- file_count
- total_size_bytes
- files

files の各要素は以下の情報を保持する。

- path
- size_bytes
- sha256

source_git_commit はパッケージ生成時の
リポジトリのHEADを示す。

元データの生成履歴や配布元の真正性を
単独で保証するものではない。

## 6. パッケージ生成

リポジトリルートで実行する。

```bash
python -m preprocessing.runtime.build_package \
    --output /tmp/photocycle-runtime-yokohama-v1.zip
```

既存の出力ZIPは上書きしない。

必要な実行用ファイルが不足している場合は
生成を中止する。

## 7. パッケージ検証

```bash
python -m preprocessing.runtime.verify_package \
    /tmp/photocycle-runtime-yokohama-v1.zip
```

検証項目:

- ZIP内のファイル構成
- 重複エントリ
- 不足ファイル
- 未定義ファイル
- シンボリックリンク
- 展開サイズ上限
- マニフェスト形式
- 各ファイルのサイズ
- 各ファイルのSHA-256
- 全ファイルの合計サイズ

## 8. 共同開発者向け導入手順

### 8.1 前提条件

- 対応するPhotoCycleのソースコード
- Python 3.12の実行環境
- バックエンドの依存ライブラリ
- 正式に共有された実行用ZIP
- 配布元から別途提供されたチェックサム

### 8.2 チェックサム確認

```bash
sha256sum /tmp/photocycle-runtime-yokohama-v1.zip
```

正式な配布元から取得したSHA-256と比較する。

### 8.3 ドライラン

```bash
python -m preprocessing.runtime.install_package \
    /tmp/photocycle-runtime-yokohama-v1.zip \
    --dry-run
```

### 8.4 データ導入

```bash
python -m preprocessing.runtime.install_package \
    /tmp/photocycle-runtime-yokohama-v1.zip
```

### 8.5 独立環境でのAPI検証

```bash
python -m preprocessing.runtime.verify_runtime \
    /tmp/photocycle-runtime-yokohama-v1.zip
```

このコマンドはZIPを一時ディレクトリに展開し、
DATA_DIRを切り替えてAPIを検証する。

通常の導入先データを直接検証する処理ではない。

### 8.6 バックエンド起動

既存の docs/backend_runtime.md に従って起動する。

### 8.7 動作確認

バックエンドの起動後、以下のAPIを確認する。

- GET /api/health
- GET /api/candidates/status
- GET /api/celestial-visibility/status
- GET /api/shooting/status
- GET /api/shooting/landmarks

候補地点数6692、ランドマーク数11、
撮影検索サービスのready状態を確認する。

## 9. 導入時のデータ保護

| 導入先の状態 | 動作 |
|---|---|
| ファイルなし | 新規配置 |
| 同一ファイル | スキップ |
| 異なるファイル | 導入中止 |
| ディレクトリ競合 | 導入中止 |
| シンボリックリンク | 導入中止 |
| 破損ZIP | 導入中止 |

一時領域でファイルを検証した後、
ハードリンクを使用して上書きせずに配置する。

処理中に例外が発生した場合は、
今回新規配置したファイルのロールバックを試みる。

既存ファイルおよび無関係なファイルは維持する。

## 10. 初回パッケージ生成結果

生成日: 2026-12-29 UTC

| 項目 | 結果 |
|---|---|
| Source commit | 01728b71c473067476db952fc70f135c2f332ef1 |
| 実行用ファイル数 | 15 |
| 展開データサイズ | 50,108,416 bytes |
| ZIPサイズ | 45,476,627 bytes |
| ZIPサイズ（MiB） | 約43.37 |
| 元の開発用データ容量 | 約4.2 GiB |
| 容量削減率 | 約99% |

初回生成ZIPのSHA-256:

```text
bb5a2e4feea43b4e000f36e0f5d10cff845e68dc384c5261124404d402d90711
```

上記は初回生成物の記録であり、
再生成したZIPのチェックサムとは異なる場合がある。

## 11. 実行用データの規模

| 項目 | 数量 |
|---|---:|
| 建物 | 32700 |
| 頂点 | 1693501 |
| 三角形 | 960952 |
| 撮影候補地点 | 6692 |
| ランドマーク | 11 |
| 独自生成ランドマーク | 1 |

## 12. 検証結果

### 12.1 整合性検証

- 実データ検証: 15/15成功
- パッケージ異常系検証: 5/5成功

### 12.2 独立データ環境での検証

- API動作検証: 13/13成功
- 通常検索とフレーミング付き検索の順位一致
- 既存ベンチマークの上位5件とID・スコア一致
- 一時ディレクトリの削除成功
- 終了コード: 0

### 12.3 性能

| 項目 | 計測値 |
|---|---:|
| バックエンド起動 | 3296.313 ms |
| 撮影候補地点検索 | 37.848 ms |
| 天体遮蔽判定 | 25.009 ms |
| 通常撮影検索 | 3430.013 ms |
| フレーミング付き検索3件 | 4292.872 ms |
| 個別撮影評価 | 222.289 ms |
| 検証全体 | 15.63 s |
| 最大RSS | 708496 KiB |

天気APIを無効化したFastAPI TestClientによる
単回計測であり、ネットワーク通信時間は含まない。

### 12.4 導入検証

- 新規導入: 15ファイル成功
- 再導入: 15ファイルスキップ
- ドライラン: 書き込みなし
- 導入後の整合性検証: 成功
- 自動テスト: 16/16成功
- 自動テスト実行時間: 0.35秒

## 13. テスト実行方法

```bash
python -m pytest \
    preprocessing/runtime/test_install_package.py -v
```

パッケージ異常系検証:

```bash
python -m preprocessing.runtime.test_verify_package
```

異常系検証スクリプトは /tmp にある
初回パッケージを必要とする。

## 14. 配布方針

ソースコードと実行用データは分離して管理する。

実行用ZIPを通常のGitコミットには含めない。

GitHub Releasesを配布候補とするが、
再配布条件の確認が完了するまで公開しない。

外部データの利用条件は
docs/data_licenses.md を参照する。

## 15. 制約と残存課題

- 新規Codespacesでの動作は未検証。
- 独立データ検証では既存Python環境を使用している。
- 天気APIを有効化した状態は未検証。
- ハードリンク対応ファイルシステムを必要とする。
- ロールバック後に空ディレクトリが残る場合がある。
- 強制終了や同時導入に対する完全な保護は未実装。
- 導入記録の永続保存は未実装。
- SHA-256は配布元の真正性を単独では保証しない。
- 外部データの再配布条件確認は未完了。
- 通常撮影検索2秒以内の性能目標は未達成。

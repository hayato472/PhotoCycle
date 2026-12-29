# PhotoCycle 共同開発環境セットアップ仕様書

## 1. 目的

本仕様書は、PhotoCycleの共同開発者が同一の実行用データと
バックエンドAPIを利用して開発を行うための手順を定義する。

## 2. 開発環境

| 項目 | 設定 |
| --- | --- |
| 開発環境 | GitHub Codespaces |
| OS | Debian Bookworm |
| Python | 3.12 |
| Node.js | 24 |
| バックエンド | FastAPI / Uvicorn |
| フロントエンド | React / TypeScript / Vite |
| 3D描画 | Cesium |
| 地図描画 | MapLibre GL / Mapbox GL |
| バックエンドポート | 8000 |
| フロントエンドポート | 5173 |

## 3. 初期セットアップ

Codespacesの作成時に、以下の設定が使用される。

- `.devcontainer/devcontainer.json`
- `.devcontainer/setup.sh`

postCreateCommandにより以下の処理が実行される。

1. Python仮想環境の作成
2. requirements.txtに基づく依存関係の導入
3. npm ciによるフロントエンド依存関係の導入
4. .env.exampleからの環境設定ファイル作成

既存の.envは上書きしない。

手動でセットアップする場合は、両サーバーを停止してから実行する。

```bash
cd /workspaces/PhotoCycle
bash .devcontainer/setup.sh
```

## 4. 最新コードの取得

```bash
cd /workspaces/PhotoCycle
git switch main
git pull --ff-only origin main
```

未コミットの変更が存在する場合は、
変更内容を確認してからブランチを切り替える。

## 5. 実行用データ

### 5.1 データ構成

バックエンドの主要機能には以下のデータが必要となる。

- 建物3Dメッシュ：32,700棟
- 建物三角形メッシュ：960,952面
- 撮影候補地点：6,692件
- ランドマーク：11件
- JPL DE440s天体暦
- GSIGEO2011ジオイドモデル
- 数値標高モデル
- 各データのメタデータ

実行用パッケージには15ファイルが収録される。

### 5.2 配布条件

実行用データはGitリポジトリに含めない。

外部データの利用条件については、以下を参照する。

- docs/data_licenses.md
- docs/runtime_data_package.md
- data/metadata/runtime_licenses.json

共同開発者への配布承認状態を確認する。

```bash
cd /workspaces/PhotoCycle

backend/.venv/bin/python \
    -m preprocessing.runtime.verify_licenses \
    --mode team
```

終了コードの意味：

- 0：管理情報上の配布条件を満たしている
- 1：管理情報の検証エラー
- 2：未解決の配布条件が存在する

現時点では配布条件は未確定である。
配布承認が得られるまでZIPの共有を行わない。

検証プログラムは法的な許可そのものを与えるものではない。

### 5.3 データパッケージの保存先

```text
data/cache/runtime/
    photocycle-runtime-yokohama-v1.zip
```

このディレクトリはGit管理対象外である。

Codespacesを削除した場合にはデータも消失するため、
恒久的なバックアップとしては使用しない。

### 5.4 パッケージの検証

正規に取得したパッケージに対して以下を実行する。

```bash
cd /workspaces/PhotoCycle

backend/.venv/bin/python \
    -m preprocessing.runtime.verify_package \
    data/cache/runtime/photocycle-runtime-yokohama-v1.zip
```

全15ファイルの検証成功を確認する。

### 5.5 データの導入

最初にdry-runを実行する。

```bash
backend/.venv/bin/python \
    -m preprocessing.runtime.install_package \
    data/cache/runtime/photocycle-runtime-yokohama-v1.zip \
    --root /workspaces/PhotoCycle \
    --dry-run
```

競合が存在しないことを確認してから導入する。

```bash
backend/.venv/bin/python \
    -m preprocessing.runtime.install_package \
    data/cache/runtime/photocycle-runtime-yokohama-v1.zip \
    --root /workspaces/PhotoCycle
```

既存の異なるデータは自動的に上書きしない。

## 6. サーバーの起動

3つのターミナルを使用する。

### 6.1 ターミナル1：バックエンド

```bash
cd /workspaces/PhotoCycle/backend

MALLOC_ARENA_MAX=2 .venv/bin/python -m uvicorn \
    src.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers 1
```

Application startup complete. の表示を確認する。

### 6.2 ターミナル2：フロントエンド

```bash
cd /workspaces/PhotoCycle/frontend
npm run dev
```

ポート5173で起動することを確認する。

CodespacesのPORTSタブから、
ポート5173のOpen in Browserを選択する。

開発用ポートは原則としてPrivateに設定する。

### 6.3 ターミナル3：開発・テスト

Git操作、APIテスト、pytest等に使用する。

バックエンドとフロントエンドを起動している
ターミナルは閉じない。

## 7. API通信構成

```text
Browser
  |
  v
Vite :5173
  |
  | /api/*
  v
FastAPI :8000
  |
  v
Runtime Data
```

frontend/vite.config.tsにおいて、
/apiへのリクエストは127.0.0.1:8000へ転送される。

フロントエンドからは原則として相対URLを使用する。

例：

```typescript
fetch("/api/health")
```

Viteのプロキシを利用する開発構成では、
ブラウザからバックエンドへの直接通信は不要である。

## 8. API接続確認

### 8.1 ヘルスチェック

```bash
curl -i http://127.0.0.1:8000/api/health

curl -i http://127.0.0.1:5173/api/health
```

両方がHTTP 200となることを確認する。

### 8.2 実データの起動確認

```bash
for endpoint in \
    candidates/status \
    celestial-visibility/status \
    shooting/status \
    shooting/landmarks
do
    echo "=== /api/$endpoint ==="
    curl -fsS "http://127.0.0.1:5173/api/$endpoint" \
        | python -m json.tool
done
```

確認項目：

- candidate_count：6692
- landmark_count：11
- 各サービスのready：true

### 8.3 撮影検索API

```bash
curl -fsS \
    -X POST \
    http://127.0.0.1:5173/api/shooting/search \
    -H "Content-Type: application/json" \
    -d '{
        "latitude": 35.4549,
        "longitude": 139.6314,
        "datetime_value": "2026-12-29T16:00:00+09:00",
        "body": "sun",
        "radius_m": 2000,
        "quality": "standard",
        "limit": 3,
        "include_framing": true,
        "framing_limit": 3
    }' | python -m json.tool
```

撮影候補地点、ランドマーク、可視率、評価スコア、
フレーミング情報が返却されることを確認する。

気象情報の取得状態によって評価スコアが変化する場合がある。

## 9. フロントエンド連携API

| 機能 | HTTP | エンドポイント |
| --- | --- | --- |
| ヘルスチェック | GET | /api/health |
| 撮影候補地点取得 | POST | /api/candidates/nearby |
| ランドマーク取得 | GET | /api/shooting/landmarks |
| 撮影地点検索 | POST | /api/shooting/search |
| 個別撮影地点評価 | POST | /api/shooting/evaluate |
| 天体位置計算 | POST | /api/astronomy/position |
| 観測者標高取得 | POST | /api/elevation/observer |
| 天体遮蔽判定 | POST | /api/celestial-visibility/check |
| 気象情報取得 | POST | /api/weather/at |

詳細なAPI仕様については以下を参照する。

- docs/shooting_candidates.md
- docs/shooting_search_api.md
- docs/shooting_composition_engine.md
- docs/shooting_framing_engine.md
- docs/celestial_visibility_api.md
- docs/backend_runtime.md

撮影地点一覧では通常検索を使用し、
ユーザーが詳細表示を選択した際に高精度フレーミングを
取得する方式を推奨する。

## 10. トラブルシューティング

### 10.1 HTTP 502 / ECONNREFUSED

バックエンドのポート8000に接続できていない。

バックエンドの起動状態を確認する。

```bash
pgrep -af uvicorn
curl -i http://127.0.0.1:8000/api/health
```

停止している場合はバックエンドを再起動する。

### 10.2 HTTP 503

対象サービスの初期化状態を確認する。

実行用データの不足や設定の不一致が原因となり得る。

### 10.3 HTTP 422

リクエストの入力値がAPI仕様に適合しているか確認する。

特に緯度経度、日時のタイムゾーン、天体種別、
検索半径、品質設定を確認する。

### 10.4 JSON解析エラー

HTTPステータスと応答本文を先に確認する。

502等の非JSON応答をJSONとして解析すると
エラーが発生する場合がある。

### 10.5 フロントエンドがモックデータを表示する

バックエンドの起動だけでは、
既存のモックデータが自動的に実データへ切り替わることはない。

フロントエンド側で対象APIとの接続実装が必要となる。

## 11. 開発上の注意事項

- 実際の.envやAPIキーをGitに含めない。
- 実行用ZIPをGitに含めない。
- 依存関係の導入には原則npm ciを使用する。
- APIの後方互換性を維持する。
- データの出典とライセンスを保持する。
- 機能変更時はテストと仕様書を更新する。

## 12. 接続検証記録

検証日：2026年12月30日（JST）

検証対象コミット：02facab

| 項目 | 結果 |
| --- | --- |
| 実行用データ | 15/15 |
| バックエンド起動 | 成功 |
| フロントエンド起動 | 成功 |
| Vite経由のAPI通信 | 6/6成功 |
| 検索範囲内の撮影候補地点 | 6,185 |
| 推薦条件を満たした組み合わせ | 14 |
| 撮影検索結果 | 3件 |
| 高精度フレーミング | 3/3成功 |
| バックエンド検索時間 | 6474.135 ms |
| HTTP応答時間 | 6481.682 ms |
| フレーミング処理時間 | 1239.048 ms |

実行用パッケージ：

- ファイル数：15
- 圧縮前容量：50,108,416 bytes
- ZIP容量：45,476,622 bytes
- SHA-256：
  4931486412cfcbd5127d20a834843ffcf0387c8c61d2fff1d30c4ec120fc2b24

## 13. 現在の制約

- 外部データの正式な共有条件は未確定である。
- 共同開発者の独立したCodespacesでの検証は未実施である。
- フロントエンドの実撮影地点検索への接続は未確認である。
- 詳細な天体遮蔽形状の計算は未実装である。
- 撮影地点の現地アクセス可否は未検証である。
- 建物形状と実際の写真との比較検証は未実施である。
- 天体可視率はモデルとサンプリングに基づく推定値である。
- 地形や天候を含む完全な可視性は保証しない。
- 記録した検索時間は単一試行の結果であり、
  性能保証値ではない。

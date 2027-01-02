# PhotoCycle クラウドデプロイ設計

## 1. 目的

PhotoCycleバックエンドをGoogle Cloud Run上で稼働させ、運用費用を抑えながら撮影計画サービスを提供する。

## 2. インフラ構成

| 項目 | 設定 |
|---|---|
| クラウド | Google Cloud |
| リージョン | asia-northeast1 |
| コンテナ実行環境 | Cloud Run |
| ビルド環境 | Cloud Build |
| コンテナ保管 | Artifact Registry |
| ビルドソース保管 | Cloud Storage |
| Python | 3.12.11 |
| CPU | 2 vCPU |
| メモリ | 2 GiB |
| 最小インスタンス数 | 0 |
| 最大インスタンス数 | 1 |
| 同時リクエスト数 | 1 |
| Uvicornワーカー数 | 1 |
| タイムアウト | 120秒 |
| 初期公開方式 | IAM認証必須 |

上記は初期デプロイ時の予定構成であり、Cloud Run上の実測結果に基づいて調整する。

## 3. ローカル性能計測

計測環境：GitHub Codespaces

### 経路探索

- 初回応答時間：11.941秒
- 徒歩経路：取得成功
- シェアサイクル経路：3件
- 評価組合せ数：20件
- 部分失敗：なし

### 統合撮影計画

| 計測回 | 応答時間 | 結果数 |
|---|---:|---:|
| 1 | 3.228秒 | 5 |
| 2 | 0.431秒 | 5 |
| 3 | 0.599秒 | 5 |

- 平均応答時間：1.419秒
- 再実行平均：0.515秒
- HTTPエラー：0件
- 経路取得失敗：0件
- 到着時間超過：0件

経路探索を事前に実行した状態で撮影計画APIを計測したため、完全なコールドスタート性能ではない。

### メモリ使用量

| 状態 | RSS |
|---|---:|
| 起動完了 | 531.0 MiB |
| 経路探索実行後 | 725.5 MiB |
| 撮影計画実行後 | 865.1 MiB |
| ピークRSS | 900.8 MiB |

以上の結果から、初期メモリ割当量を2 GiBとする。

## 4. 実行時データ

クラウド用ライセンス管理ファイル：

`data/metadata/cloud_runtime_licenses.json`

- 管理対象：24ファイル
- 合計容量：128.96 MiB
- 提供元管理：6種類
- ファイル単位のSHA-256記録

既存の15ファイル構成の実行用ZIPとは独立して管理する。

## 5. セキュリティ方針

- コンテナを非rootユーザーで実行する。
- ビルド専用サービスアカウントを使用する。
- IAM権限は必要最小限とする。
- 環境変数ファイルをビルド対象から除外する。
- Artifact Registryを一般公開しない。
- ビルドソース保管バケットを一般公開しない。
- 初回デプロイはIAM認証を必須とする。
- 最大インスタンス数と同時リクエスト数を制限する。

## 6. 未解決事項

- 外部データのクラウド利用条件
- 公開API提供時のライセンス条件
- コンテナ内での依存ライブラリ動作検証
- Cloud Run上でのコールドスタート性能
- 最大負荷時のメモリ使用量
- APIの負荷制限
- Readinessチェック
- CORS設定
- コンテナの脆弱性検査
- 実際のクラウド利用料金

外部データの利用条件が確認されるまで、実行時データを含むコンテナのクラウドへの転送および一般公開を保留する。
## Production-like local validation (2027-01-02 JST)

### Test environment

- GitHub Codespaces
- Python 3.12.11
- FastAPI / Uvicorn
- Single worker
- Runtime data enabled
- Terrain relief bounds enabled
- Road network lazy initialization enabled

### Regression tests

| Test group | Passed | Time |
|---|---:|---:|
| Readiness and CORS | 17 | 3.84 s |
| Lifespan, routing and shooting plan | 37 | 3.22 s |
| Total | 54 | 7.06 s |

All selected tests passed.

A Starlette TestClient deprecation warning remains.
Dependency migration is deferred to a separate maintenance task.

### Runtime validation

| Check | Result |
|---|---|
| Health endpoint | HTTP 200 |
| Readiness endpoint | HTTP 200 |
| Required readiness checks | 10/10 |
| Allowed CORS origin | HTTP 200 |
| Disallowed CORS preflight | HTTP 400 |
| Terrain relief bounds | Enabled |
| Routing before first request | Not initialized |
| Routing after first request | Initialized |

### Shooting plan performance

| Request | HTTP status | Duration | Results |
|---|---:|---:|---:|
| First | 200 | 8.574 s | 5 |
| Second | 200 | 0.424 s | 5 |
| Third | 200 | 0.423 s | 5 |

- Warm request mean: 0.4235 seconds
- Maximum RSS: 914476 KiB (893.04 MiB)
- Threads: 13
- API errors: 0
- Too-late locations: 0
- Locations without routes: 0
- Search truncated: true

### Deployment decision

Retain the initial Cloud Run configuration:

- CPU: 2 vCPU
- Memory: 2 GiB
- Minimum instances: 0
- Maximum instances: 1
- Concurrency: 1
- Uvicorn workers: 1
- Request timeout: 120 seconds
- Startup probe: /api/ready
- Liveness probe: /api/health
- Initial access: authenticated only

### Limitations

- Cloud Run cold-start latency has not been measured.
- Process RSS is not equivalent to total container memory usage.
- Worst-case high-quality searches have not been validated.
- Search results are not guaranteed to be globally optimal.
- Readiness does not verify live external API availability.
- CORS is not an authentication or rate-limiting mechanism.
- External data licensing review remains pending.
- Container build and cloud deployment have not been performed.

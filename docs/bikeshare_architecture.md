# シェアサイクル連携アーキテクチャ

## 1. 開発フェーズ

B12: シェアサイクル情報連携

B13の移動経路計算およびB14の到着時間を考慮した
撮影地点推薦に必要なデータ基盤を構築する。

## 2. 設計原則

- 既存のバックエンドのレイヤー構造を維持する。
- 撮影検索サービスと外部GBFS通信を分離する。
- アプリケーション起動時に外部通信を行わない。
- 外部API障害を事業者単位で分離する。
- 既存の依存ライブラリを活用する。
- 不明な情報を利用可能と判定しない。

## 3. モジュール構成

| Layer | Module | Responsibility |
|---|---|---|
| Client | client/gbfs_client.py | HTTP通信・フィード検証・正規化 |
| Model | model/bikeshare.py | 共通データモデル |
| Repository | repository/bikeshare_repository.py | キャッシュ・更新管理 |
| Algorithm | algorithm/search/nearby_stations.py | 空間検索・距離計算 |
| Service | service/bikeshare_service.py | 検索・利用可否判定 |
| DTO | dto/bikeshare_dto.py | API入出力検証 |
| Controller | controller/bikeshare_controller.py | HTTP API |

## 4. 共通データモデル

### StationInformation

- provider
- station_id
- station_key
- name
- latitude
- longitude
- capacity

### StationStatus

- provider
- station_id
- num_bikes_available
- num_docks_available
- is_installed
- is_renting
- is_returning
- station_reported_at_utc

### FeedMetadata

- provider
- version
- ttl_seconds
- fetched_at_utc
- feed_updated_at_utc

### StationSnapshot

ポート基本情報と稼働状況を組み合わせた
読み取り専用のスナップショット。

欠損している稼働状況はNoneとして扱う。

## 5. ポート識別

station_key = provider + ":" + station_id

例:

- hellocycling:9788
- docomo-cycle:4516

事業者をまたいだIDの衝突を防止する。

## 6. キャッシュ

必要時に取得するLazy Refresh方式を採用する。

- 初回リクエスト時に外部APIへアクセスする。
- 基本情報と稼働状況を個別にキャッシュする。
- フィードのTTLを再取得間隔の基準とする。
- monotonic clockでキャッシュ経過時間を管理する。
- 事業者単位の排他制御を行う。
- 排他制御取得後にキャッシュ有効性を再確認する。
- 更新成功時にスナップショットを置き換える。
- 更新失敗時に正常な既存データを破棄しない。
- 更新失敗後は暫定60秒の再試行抑制を設ける。
- バックグラウンドでの常時ポーリングは行わない。

TTLが不正な場合は検証エラーとする。
TTLが0の場合は暫定60秒の再取得間隔を使用し、
過剰な外部APIアクセスを防止する。

キャッシュはプロセス単位で保持する。
複数ワーカー間でのキャッシュ共有は対象外とする。

## 7. データ鮮度

キャッシュの有効期間と情報の鮮度を区別する。

現在UTC時刻からフィード更新時刻および
個別ポート報告時刻までの経過時間を算出する。

両方が有効な場合、古い方の経過時間を
利用可否判定に使用する。

| Age | Freshness |
|---|---|
| 0 - 180 seconds | fresh |
| Over 180 - 600 seconds | stale |
| Over 600 seconds | expired |
| Missing or invalid timestamp | unknown |

未来の更新時刻はunknownとして扱う。

閾値は2026-12-30の実測に基づく暫定値であり、
事業者による保証値ではない。

## 8. 貸出・返却判定

貸出可能条件:

- freshness == fresh
- is_installed == True
- is_renting == True
- num_bikes_available > 0

返却可能条件:

- freshness == fresh
- is_installed == True
- is_returning == True
- num_docks_available > 0

必要な情報が欠損している場合は不明とする。

古い情報を現在の利用可能性として扱わない。
availability_guaranteedは常にFalseとする。

## 9. 周辺ポート検索

全国ポート情報を対象とする。

空間インデックスによる候補抽出と、
WGS84測地線距離による最終距離判定を行う。

- cKDTreeによる候補抽出
- pyproj.Geodによる測地線距離計算
- 半径条件による絞り込み
- 事業者・利用目的による絞り込み
- 距離による昇順ソート
- 同距離の場合はstation_keyで安定ソート
- 最終段階でlimitを適用

空間インデックスにはWGS84のECEF座標を使用する。
地球中心を原点とする三次元座標で候補を抽出し、
WGS84測地線距離によって最終判定する。

道路距離と所要時間はB13で扱う。

## 10. API仕様

Base path: /api/bikeshare

| Method | Endpoint |
|---|---|
| GET | /status |
| GET | /providers |
| GET | /stations/nearby |
| GET | /stations/{provider}/{station_id} |
| GET | /candidates/{candidate_id}/nearby |

周辺検索のパラメータ:

| Parameter | Default | Constraint |
|---|---|---|
| latitude | Required | -90 to 90 |
| longitude | Required | -180 to 180 |
| radius_m | 500 | 0 < radius <= 10000 |
| purpose | all | all, rent, return |
| provider | All | Supported provider ID |
| limit | 20 | 1 to 100 |

purpose=rentまたはreturnの場合、
鮮度条件を満たした利用可能ポートのみ返す。

purpose=allの場合は利用可否不明のポートも返す。

レスポンスには事業者ごとの取得状態を含め、
検索結果0件とデータ取得失敗を区別する。

## 11. 障害時の処理

- HTTPタイムアウト
- HTTPエラーレスポンス
- JSON解析失敗
- 非対応GBFSバージョン
- 不正なフィード構造
- 重複ポートID
- 基本情報と稼働状況の不一致

不正な更新によって正常なキャッシュを上書きしない。

一方の事業者が利用できない場合も、
他方の事業者の検索結果を返す。

全対象事業者が利用できず、
利用可能なキャッシュも存在しない場合は
HTTP 503を返す。

## 12. アプリケーション統合

FastAPIのlifespanでサービスを初期化する。

外部GBFS通信は初回利用時まで実行しない。

終了時にHTTPクライアントをcloseする。

既存の撮影検索、天体計算、気象APIの
動作を変更しない。

## 13. 性能目標

| Metric | Target |
|---|---|
| Cached nearby search | <= 10 ms |
| Cached HTTP API | <= 50 ms |
| Normalization and index construction | <= 500 ms |
| Initial external fetch and processing | <= 3000 ms |
| External fetch during valid cache | 0 |
| Duplicate concurrent refresh | 0 |

上記は暫定目標であり、実測値ではない。

初回取得時間は外部APIと通信環境に依存する。

## 14. テスト方針

- GBFS正常系・異常系
- 事業者別フィールド正規化
- 欠損値と不正値
- TTL境界
- データ鮮度境界
- 外部API障害
- キャッシュ再利用
- 同時更新の排他制御
- 測地線距離の正確性
- 検索半径境界
- 事業者別フィルタリング
- 貸出・返却条件
- HTTP API入力検証
- 既存機能の回帰テスト

単体テストでは外部APIをモックし、
実データ検証は独立した検証スクリプトで実施する。

## 15. 対象外

- 自転車の予約
- 将来の空き台数予測
- 料金計算
- 事業者間の相互返却
- 道路経路探索
- 到着時間を考慮した撮影地点ランキング

## キャッシュ・Repositoryの実装仕様

### 実装ファイル

- `backend/src/model/bikeshare.py`
- `backend/src/client/gbfs_client.py`
- `backend/src/algorithm/bikeshare/availability.py`
- `backend/src/repository/bikeshare_feed_cache.py`
- `backend/src/repository/bikeshare_repository.py`

### フィードキャッシュ

BikeShareFeedCacheは事業者別・フィード別に
GBFSデータを管理する。

- TTLによるキャッシュ有効期限管理
- monotonic clockによる経過時間管理
- TTLが0の場合の既定値60秒
- 排他制御による重複取得防止
- 障害時の正常取得済みデータ保持
- 60秒の再取得クールダウン
- キャッシュ状態と統計情報の取得
- バックグラウンドポーリングなし

### Repository

BikeShareRepositoryは事業者ごとに
基本情報キャッシュと稼働状況キャッシュを保持する。

ProviderSnapshotは以下の情報を保持する。

- 事業者
- 基本情報フィードのキャッシュ結果
- 稼働状況フィードのキャッシュ結果
- 基本情報のID辞書
- 稼働状況のID辞書
- フィード間のID一致状況

ID辞書はMappingProxyTypeによって読み取り専用とする。

フィードオブジェクトの同一性を利用して更新を検出し、
変更されたフィードに対応する辞書のみを再構築する。

キャッシュヒット時は既存の辞書を再利用する。

### ポート情報の遅延結合

全国ポートのStationSnapshotを一括生成せず、
要求されたポートについてのみ生成する。

ID辞書の構築はO(N)、
ポートID検索は平均O(1)である。

基本情報のみ存在するポートは保持する。
稼働状況のみ存在するIDは検索対象外とし、
診断情報に件数を記録する。

事業者間でポートIDを混合しない。

### 鮮度判定

StationAvailabilityは要求時点の現在時刻に基づいて
算出する。

フィードキャッシュの有効期限と、
稼働状況データそのものの鮮度は区別する。

期限切れ・不明な稼働状況を利用可能として扱わない。

### 排他制御

事業者ごとに独立したロックを使用する。

同一事業者の更新処理は直列化する。
異なる事業者への個別要求は独立して処理できる。

全事業者の一括取得は現時点では逐次実行する。

キャッシュはプロセスローカルであり、
複数ワーカー間で共有されない。

### 単体テスト

| テスト対象 | 成功数 |
| --- | ---: |
| GBFSクライアント | 116 |
| 鮮度・利用可否判定 | 48 |
| フィードキャッシュ | 41 |
| Repository | 28 |
| 合計 | 233 |

関連テストは全件成功した。

バックエンド全体の回帰テストはB12の最終工程で実施する。

## 周辺ポート検索（B12-6）

BikeShareService.search_nearby は緯度・経度から、search_nearby_candidate は
CandidateService が取得した撮影候補の緯度・経度から検索する。半径の既定値は
500 m、最大値は 10 km。返却件数は既定 20 件、最大 100 件。

1. 事業者ごとに、標高を 0 m とした WGS84 の地心直交座標で cKDTree を作る。
   基本情報の辞書が同一の間は空間インデックスを再利用する。
2. 弦長で候補を抽出し、WGS84 楕円体上の測地線距離で半径を再判定する。
   境界許容差は 1e-6 m。表示距離は道路の経路長や移動時間を表さない。
3. 距離、station_key の順に並べた事業者別の結果を heapq.merge で統合する。
   同じ座標でも事業者が異なるポートは別々に扱う。
4. all は全件を対象とし、rent と return はそれぞれ貸出可、返却可が明示的に
   True の場合に採用する。条件を満たす件数が上限に達した時点で評価を終える。
   空き状況は評価時点の情報であり、到着時の利用は保証しない。

## HTTP API統合（B12-7、B12-8）

実装基準コミット: 396319f

### 実装ファイル

- backend/src/controller/bikeshare_controller.py
- backend/src/dto/bikeshare_dto.py
- backend/src/service/bikeshare_service.py
- backend/src/main.py
- backend/tests/test_bikeshare_api.py
- preprocessing/validation/validate_bikeshare_api.py

### API契約

実装済みのGET APIは5本である。

全国ポートを一括取得する /stations API は
現段階では実装しない。

正式なリクエストおよびレスポンス仕様は
[bikeshare_api.md](bikeshare_api.md)を参照する。

フロントエンドとの連携方法は
[frontend_bikeshare_guide.md](frontend_bikeshare_guide.md)
を参照する。

### サービスのライフサイクル

FastAPIのlifespanでGBFSClient、
BikeShareRepository、BikeShareServiceを初期化する。

起動時には外部GBFS通信を行わない。

状態確認と事業者一覧の取得でも
外部GBFS通信は発生しない。

検索または詳細取得時に必要なフィードを取得する。

終了時にGBFSClientをcloseする。

座標による検索は撮影候補サービスに依存しない。

候補IDによる検索には撮影候補サービスが必要である。

### レスポンスと障害処理

検索結果には事業者別のキャッシュ状態、
個別ポートの鮮度および利用可否を含める。

サービスの初期化状態、キャッシュ状態、
個別ポートの鮮度はそれぞれ独立して扱う。

一部事業者の障害時も取得可能な結果を返す。

全対象事業者の基本情報が利用不能の場合は
HTTP 503を返す。

検索結果0件はHTTP 200として扱う。

### 利用可否判定の補足

fresh以外の場合は貸出・返却可否をnullとする。

freshの場合、明確な利用不可条件は
他の欠損情報より優先する。

稼働停止または利用可能台数0はfalseとする。

必要な情報が揃い、利用可能条件を満たす場合のみ
trueとする。

その他の場合はnullとする。

### 性能検証

保存済み実データを用いたHTTP API検証では、
キャッシュ利用時のP95は全検索条件で5ms未満であった。

公開GBFSを使用した別測定では、
初回検索2551.11ms、再検索3.83msであった。

詳細な測定条件および制約は
[bikeshare_performance.md](bikeshare_performance.md)
を参照する。

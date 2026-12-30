# PhotoCycle シェアサイクル API仕様書

## 1. 概要

PhotoCycleのシェアサイクルAPIは、GBFSを利用して
シェアサイクルポートの位置、稼働状況、貸出・返却可否を提供する。

撮影候補地点の周辺ポート検索にも対応する。

- 実装基準コミット: 396319f
- 対応GBFSバージョン: 2.3
- Base path: /api/bikeshare
- HTTPメソッド: GET
- レスポンス形式: JSON
- 座標系: WGS84
- 距離単位: m
- 時刻: UTC

本APIは読み取り専用であり、予約、決済、車両の確保、
経路探索、将来の在庫予測は行わない。

## 2. 対応事業者

| Provider ID | 事業者 |
|---|---|
| hellocycling | HELLO CYCLING |
| docomo-cycle | ドコモ・バイクシェア |

ポートは事業者IDとポートIDの組み合わせで識別する。

station_key = provider + ":" + station_id

同一地点に異なる事業者のポートが存在する場合も、
別々のポートとして管理する。

事業者間の相互利用可否は保証しない。

## 3. エンドポイント一覧

| Method | Endpoint | 機能 |
|---|---|---|
| GET | /status | サービス・キャッシュ状態 |
| GET | /providers | 対応事業者一覧 |
| GET | /stations/nearby | 座標による周辺検索 |
| GET | /stations/{provider}/{station_id} | ポート詳細 |
| GET | /candidates/{candidate_id}/nearby | 撮影候補周辺検索 |

すべてのエンドポイントにBase pathを付加する。

全国ポートを一括取得する /stations API は未実装である。

## 4. サービス状態

GET /api/bikeshare/status

外部GBFS通信を行わず、現在のサービスと
キャッシュの状態を返す。

### Response

| Field | Type | Description |
|---|---|---|
| ready | boolean | サービス初期化状態 |
| providers | ProviderDataState[] | 事業者別データ状態 |

サービス未初期化時もHTTP 200を返す。

    {
      "ready": false,
      "providers": []
    }

ready=trueはデータ取得成功を意味しない。

初回検索前のキャッシュ状態はemptyとなる。

## 5. 対応事業者一覧

GET /api/bikeshare/providers

外部GBFS通信は発生しない。

### Response

    {
      "providers": [
        "hellocycling",
        "docomo-cycle"
      ]
    }

サービス未初期化時はHTTP 503を返す。

## 6. 周辺ポート検索

GET /api/bikeshare/stations/nearby

指定座標を中心とした周辺ポートを検索する。

### Query parameters

| Parameter | Type | Default | Constraint |
|---|---|---|---|
| latitude | number | Required | -90 <= value <= 90 |
| longitude | number | Required | -180 <= value <= 180 |
| radius_m | number | 500 | 0 < value <= 10000 |
| purpose | string | all | all, rent, return |
| provider | string | All providers | Supported provider ID |
| limit | integer | 20 | 1 <= value <= 100 |

providerを省略した場合は全対応事業者を検索する。

NaN、Infinity、未定義のクエリパラメータは許可しない。

### Purpose

| Value | Description |
|---|---|
| all | 利用可否不明を含む全ポート |
| rent | rentable=trueのポートのみ |
| return | returnable=trueのポートのみ |

### Request example

    GET /api/bikeshare/stations/nearby?latitude=35.45&longitude=139.64&radius_m=500&purpose=rent&limit=20

### Response fields

| Field | Type | Description |
|---|---|---|
| latitude | number | 検索中心緯度 |
| longitude | number | 検索中心経度 |
| radius_m | number | 検索半径 |
| purpose | string | 検索用途 |
| limit | integer | 最大取得件数 |
| count | integer | 実際の取得件数 |
| partial | boolean | データ取得・整合性の問題 |
| availability_guaranteed | false | 利用保証なし |
| evaluated_at_utc | string | 利用可否評価時刻 |
| providers | ProviderDataState[] | 対象事業者の状態 |
| stations | NearbyItem[] | 検索結果 |

countは返却されたstationsの件数であり、
検索範囲内の全ポート数ではない。

検索結果はdistance_mの昇順とし、
同距離の場合はstation_keyの昇順とする。

用途による絞り込み後にlimitを適用する。

distance_mはWGS84測地線距離であり、
道路距離や徒歩移動距離ではない。

## 7. ポート詳細

GET /api/bikeshare/stations/{provider}/{station_id}

### Path parameters

| Parameter | Description |
|---|---|
| provider | 対応事業者ID |
| station_id | ポートID |

station_idは1文字以上128文字以下とし、
空白文字のみのIDは許可しない。

### Request example

    GET /api/bikeshare/stations/hellocycling/17

上記IDはリクエスト形式の説明用であり、
実在ポートの存在を保証しない。

### Response fields

| Field | Type |
|---|---|
| station | StationView |
| availability | StationAvailability |
| provider | ProviderDataState |
| evaluated_at_utc | string |

存在しないポートはHTTP 404を返す。

ポート基本情報が取得できず、
利用可能なキャッシュもない場合はHTTP 503を返す。

## 8. 撮影候補周辺検索

GET /api/bikeshare/candidates/{candidate_id}/nearby

撮影候補Repositoryに登録された座標を使用する。

candidate_idは1文字以上128文字以下とし、
空白文字のみのIDは許可しない。

### Query parameters

radius_m、purpose、provider、limitは
座標による周辺検索と同一仕様である。

latitude、longitudeは指定しない。

### Request example

    GET /api/bikeshare/candidates/5b2154e06a7bdcb7119d8514/nearby?radius_m=500&purpose=return

### Response

周辺ポート検索のレスポンスに
candidate_idフィールドを追加した構造となる。

撮影候補が存在しない場合はHTTP 404を返す。

撮影候補サービスが利用できない場合はHTTP 503を返す。

## 9. 共通レスポンスモデル

### 9.1 NearbyItem

| Field | Type |
|---|---|
| station | StationView |
| distance_m | number |
| availability | StationAvailability |

### 9.2 StationView

| Field | Type |
|---|---|
| station_key | string |
| information | StationInformation |
| status | StationStatus or null |

### 9.3 StationInformation

| Field | Type | Description |
|---|---|---|
| provider | string | 事業者ID |
| station_id | string | ポートID |
| name | string | ポート名称 |
| latitude | number | 緯度 |
| longitude | number | 経度 |
| capacity | integer or null (optional) | 収容台数 |

capacityは事業者の提供値を正規化したものである。

貸出可能台数と返却可能台数の合計が
capacityと一致することは保証しない。

### 9.4 StationStatus

| Field | Type |
|---|---|
| provider | string |
| station_id | string |
| num_bikes_available | integer or null |
| num_docks_available | integer or null |
| is_installed | boolean or null |
| is_renting | boolean or null |
| is_returning | boolean or null |
| station_reported_at_utc | string or null |

statusがnullの場合は個別ポートの
稼働状況を取得できていない。

負の返却可能台数などの不正値はnullに正規化する。

nullを0やfalseに置換してはならない。

### 9.5 StationAvailability

| Field | Type |
|---|---|
| freshness | string |
| data_age_seconds | number or null |
| rentable | boolean or null |
| returnable | boolean or null |
| availability_guaranteed | boolean (optional, default false) |

### 9.6 ProviderDataState

| Field | Type |
|---|---|
| provider | string |
| information_state | string |
| status_state | string |
| has_information | boolean |
| has_status | boolean |
| station_count | integer |
| matched_count | integer |
| information_only_count | integer |
| status_only_count | integer |
| information_updated_at_utc | string or null |
| status_updated_at_utc | string or null |
| information_cache_age_seconds | number or null |
| status_cache_age_seconds | number or null |
| information_refresh_failed | boolean |
| status_refresh_failed | boolean |

station_countは事業者の基本情報件数であり、
検索範囲内のポート数ではない。

matched_countは基本情報と稼働状況の
両方が存在するポート数である。

information_only_countは基本情報のみ、
status_only_countは稼働状況のみ存在する件数である。

内部のdegradedプロパティはpartialの算出に使用する。
独立したHTTPレスポンスフィールドではない。

## 10. データ鮮度

稼働状況フィードの更新時刻と
個別ポート報告時刻の古い方を採用する。

評価時刻との差をdata_age_secondsとする。

| Freshness | Age |
|---|---|
| fresh | 0 <= age <= 180 |
| stale | 180 < age <= 600 |
| expired | age > 600 |
| unknown | Missing or invalid timestamp |

未来時刻はunknownとする。

unknownの場合、data_age_secondsはnullとなる。

鮮度閾値はPhotoCycle独自の暫定値であり、
事業者による保証値ではない。

## 11. 貸出・返却可否

fresh以外の場合はrentableとreturnableを
ともにnullとする。

freshの場合は以下の優先順位で判定する。

1. is_installed=false、対応する稼働フラグ=false、
   または対応する利用可能台数=0の場合はfalse。
2. is_installed=true、対応する稼働フラグ=true、
   対応する利用可能台数が正の整数の場合はtrue。
3. それ以外の場合はnull。

貸出判定にはis_rentingとnum_bikes_availableを使用する。

返却判定にはis_returningとnum_docks_availableを使用する。

| Value | Meaning |
|---|---|
| true | 取得情報に基づき利用可能と判定 |
| false | 取得情報に基づき利用不可と判定 |
| null | 利用可否不明 |

availability_guaranteedは常にfalseである。

## 12. キャッシュ

事業者別・フィード別にキャッシュを管理する。

基本情報と稼働状況は独立して更新する。

フィードのTTLをキャッシュ有効期間として使用する。

TTL=0の場合は既定値60秒を使用する。

取得失敗後の再試行待機時間は既定値60秒とする。

正常な取得済みデータは更新失敗時も保持する。

| State | Description |
|---|---|
| empty | 未取得 |
| ready | 有効なキャッシュあり |
| degraded | 期限切れまたは更新失敗 |
| unavailable | 取得失敗かつキャッシュなし |

キャッシュ経過時間とデータ鮮度は異なる。

キャッシュはプロセス内メモリに保持される。

サーバー再起動後は初回検索時に再取得する。

定期的なバックグラウンド取得は行わない。

## 13. 部分的な取得失敗

一部事業者が利用できない場合も、
利用可能な事業者の検索結果を返す。

対象事業者に以下のいずれかが存在する場合、
partial=trueとなる。

- 基本情報が存在しない
- 稼働状況が存在しない
- 基本情報または稼働状況のキャッシュ状態がready以外
- 基本情報と稼働状況のID集合が一致しない

partial=falseは全ポートの鮮度が
freshであることを保証しない。

個別ポートの鮮度と利用可否は
availabilityを参照する。

全対象事業者の基本情報が利用できない場合は
HTTP 503を返す。

稼働状況のみ取得できない場合は、
基本情報が存在すればpurpose=allで検索できる。

## 14. HTTPステータスコード

| Code | Description |
|---|---|
| 200 | 正常応答。0件および部分的な取得失敗を含む |
| 404 | ポートまたは撮影候補が存在しない |
| 422 | リクエストパラメータが不正 |
| 503 | 必要なサービスまたは基本情報が利用不能 |

### Error messages

| Code | detail |
|---|---|
| 404 | Unknown station |
| 404 | Unknown shooting candidate |
| 503 | Bikeshare service unavailable |
| 503 | Shooting candidates unavailable |
| 503 | Station information unavailable |

422ではFastAPIのバリデーションエラー形式を使用する。

検索結果0件とHTTP 503は区別する。

partial=trueの場合、0件でも全対象事業者に
該当ポートが存在しないとは断定できない。

## 15. アプリケーション統合

FastAPIのlifespanで以下を初期化する。

- GBFSClient
- BikeShareRepository
- BikeShareService

撮影候補サービスをBikeShareServiceに渡す。

初期化時に外部GBFS通信は行わない。

ポート検索または詳細取得時に必要なデータを取得する。

終了時にGBFSClientをcloseする。

座標検索は撮影候補サービスに依存しない。

撮影候補IDによる検索には
撮影候補サービスの準備完了が必要となる。

## 16. 動作確認

バックエンド起動後に以下を実行する。

    curl -s http://127.0.0.1:8000/api/bikeshare/status

    curl -s http://127.0.0.1:8000/api/bikeshare/providers

    curl -s 'http://127.0.0.1:8000/api/bikeshare/stations/nearby?latitude=35.45&longitude=139.64&radius_m=500&purpose=all'

最後のコマンドではキャッシュ状態に応じて
外部GBFS通信が発生する。

OpenAPI仕様:

    http://127.0.0.1:8000/openapi.json

Swagger UI:

    http://127.0.0.1:8000/docs

## 17. 性能検証

2026-12-30の保存データ22,315件を用いた
FastAPI TestClientによる測定結果:

| Scenario | P95 |
|---|---:|
| all | 4.65 ms |
| rent | 4.45 ms |
| return | 3.79 ms |

各条件100回のキャッシュ利用時測定である。

外部通信時間およびクライアント側のJSON解析は含まない。

公開GBFSを使用した別測定では、
初回検索2551.11ms、再検索3.83msであった。

いずれも測定値であり、性能保証値ではない。

詳細はbikeshare_performance.mdを参照する。

## 18. データ利用条件

データ提供元は公共交通オープンデータセンターの
HELLO CYCLINGおよびドコモ・バイクシェアである。

PhotoCycleではCC BY 4.0を採用する方針とする。

公開前にクレジット表記、API利用条件、
アクセス頻度制限、加工表示、再配布条件を確認する。

データ取得成功は公開承認を意味しない。

詳細はbikeshare_data_sources.mdを参照する。

## 19. 制約・残存課題

- 貸出・返却可能性は取得時点の情報に基づく。
- 将来の在庫や現地での利用可能性は保証しない。
- ポートまでの徒歩アクセスは未検証である。
- 道路距離、移動時間、経路探索はB13で扱う。
- 事業者間の相互利用可否は未確認である。
- 予約、決済、車両確保には対応しない。
- 本番環境での負荷耐性と運用条件は追加検証が必要である。

## 20. 関連ドキュメント

- bikeshare_architecture.md
- bikeshare_data_sources.md
- bikeshare_performance.md
- frontend_bikeshare_guide.md
- backend_runtime.md

# シェアサイクルデータ仕様書

## 1. 目的

PhotoCycleの撮影地点検索と移動経路推薦に、
シェアサイクルのポート位置および貸出・返却状況を活用する。

## 2. データ提供元

公共交通オープンデータセンター（ODPT）が公開する
GBFS v2.3形式のデータを使用する。

### HELLO CYCLING

- Provider ID: hellocycling
- Organization: OpenStreet Co., Ltd.
- Base URL:
  https://api-public.odpt.org/api/v4/gbfs/hellocycling/
- Catalog:
  https://ckan.odpt.org/dataset/c_bikeshare_gbfs-openstreet
- License:
  https://d1yl7kw204zjxn.cloudfront.net/gbfs/v2/public/hellocycling_gbfs_licence.txt

### ドコモ・バイクシェア

- Provider ID: docomo-cycle
- Base URL:
  https://api-public.odpt.org/api/v4/gbfs/docomo-cycle/
- Catalog:
  https://ckan.odpt.org/dataset/c_bikeshare_gbfs-d-nationwide-bikeshare
- License:
  https://creativecommons.org/licenses/by/4.0/

## 3. 使用するフィード

| Feed | HELLO CYCLING | DOCOMO | 用途 |
|---|---|---|---|
| gbfs.json | Yes | Yes | フィード一覧 |
| system_information.json | Yes | Yes | システム情報 |
| station_information.json | Yes | Yes | ポート基本情報 |
| station_status.json | Yes | Yes | 貸出・返却状況 |
| vehicle_types.json | Yes | Unverified | 車両種別 |

通常のポート検索ではstation_informationと
station_statusを使用する。

2026-12-30の検証では全9フィードを
APIキーなしで取得できた。

## 4. 実データ検証結果

検証日: 2026-12-30

| Metric | HELLO CYCLING | DOCOMO |
|---|---:|---:|
| 全国ポート数 | 16091 | 6224 |
| ポートID結合率 | 100% | 100% |
| 重複ID | 0 | 0 |
| 不正座標 | 0 | 0 |
| GBFS version | 2.3 | 2.3 |
| Station information TTL | 60s | 60s |
| Station status TTL | 60s | 60s |
| 撮影対象エリア内 | 61 | 98 |
| 拡張エリア内 | 192 | 216 |
| 取得時のstatusフィード経過時間 | 131.38s | 65.33s |
| 個別報告遅延中央値 | 23s | 0s |
| 個別報告遅延最大値 | 47s | 0s |

上記は取得時点のスナップショットであり、
将来のデータ品質を保証するものではない。

## 5. 対象地域

撮影候補地点の既存範囲:

- Latitude: 35.440 - 35.470
- Longitude: 139.620 - 139.660

調査用拡張範囲:

- Latitude: 35.420 - 35.490
- Longitude: 139.600 - 139.680

これらはデータ品質の検証範囲である。
全国ポートの取得や周辺検索を制限するものではない。

## 6. 事業者別正規化

| 共通フィールド | HELLO CYCLING | DOCOMO |
|---|---|---|
| station_id | station_id | station_id |
| name | name | name |
| latitude | lat | lat |
| longitude | lon | lon |
| capacity | vehicle_capacity | capacity |
| num_bikes_available | num_bikes_available | num_bikes_available |
| num_docks_available | num_docks_available | num_docks_available |
| is_installed | is_installed | is_installed |
| is_renting | is_renting | is_renting |
| is_returning | is_returning | is_returning |
| station_reported_at | last_reported | last_reported |

HELLO CYCLINGのvehicle_capacityは文字列型であり、
非負整数を表す場合に整数へ変換する。

ただし、標準capacityとの意味の完全な同等性は
事業者仕様による追加確認が必要である。

欠損値や不正値は原則として不明として扱う。
欠損した台数を0として補完しない。

## 7. 共同ポート

拡張範囲内のHELLO CYCLINGポート192件のうち、
120件はドコモのポートから5m以内に存在した。

座標と名称が一致する事例も確認された。

ただし、近接や名称一致は相互利用可能性を保証しない。

- 事業者IDとポートIDの組み合わせで識別する。
- 異なる事業者のポートを自動統合しない。
- 貸出可能台数や返却可能台数を合算しない。
- 経路推薦では原則として同一事業者を使用する。

## 8. HTTP通信仕様

GETによるJSON取得を確認済み。

HEADは両事業者ともHTTP 404であったため、
本番処理ではHEADによる事前確認を行わない。

ETag、Last-Modified、圧縮転送、
条件付きGETへの対応状況は未確認。

## 9. ライセンス

HELLO CYCLINGは以下から1種類を選択可能。

- CC BY 4.0
- ODC BY 1.0
- ODbL 1.0

PhotoCycleではCC BY 4.0を採用する方針とする。

ドコモ・バイクシェアはCC BY 4.0。

公開前に以下を確認する。

- 指定クレジット表記
- ODPTのAPI利用条件
- アクセス頻度の制限
- データ加工時の表示要件
- データ再配布条件

GBFSデータの取得成功は、
アプリケーションの公開承認を意味しない。

## 10. 制約

- 貸出・返却状況は取得時点の情報である。
- 将来の空き台数を予測するものではない。
- 予約や現地での利用可能性を保証しない。
- ポートまでの徒歩アクセスは別途検証する。
- 共同ポートの相互利用可否は未確認である。

## 11. 負の返却可能台数への対応

2026-12-30に取得した全国ポートデータの
追加検証で、以下の不正値を確認した。

| Metric | HELLO CYCLING | DOCOMO |
|---|---:|---:|
| Total status records | 16091 | 6224 |
| Negative dock counts | 12 | 0 |
| Dock count -1 | 11 | 0 |
| Dock count -2 | 1 | 0 |
| Invalid docks in expanded area | 0 | 0 |

一部のポートでは貸出可能台数が収容台数を
超過していた。ただし、負の返却可能台数の
正確な発生原因は未確認である。

PhotoCycleでは以下の方針を採用する。

- 非負整数の返却可能台数はそのまま使用する。
- 負の返却可能台数はNoneに正規化する。
- 不明な返却可能台数を0として補完しない。
- 収容台数から返却可能台数を独自に推定しない。
- 返却可能台数が不明なポートは返却推薦から除外する。
- 返却台数の不正値だけを理由に貸出情報を破棄しない。

検証スクリプト:

preprocessing/validation/validate_gbfs_client.py

保存済みの実データを使用し、
外部APIへの追加アクセスなしで検証する。

## 12. HTTP API統合後の実データ検証

2026-12-30に公開GBFSへの接続を再検証した。

| Metric | HELLO CYCLING | DOCOMO |
|---|---:|---:|
| Station information records | 16091 | 6222 |
| Matched information/status IDs | 16091 | 6222 |

取得日時が異なるため、以前の保存データとは
ポート数が異なる。

横浜の座標検索では8件のポートが返され、
評価時点で全件freshであった。

公開フィードを使用した測定結果:

- 初回検索: 2551.11ms
- 再検索: 3.83ms

各1回の測定値であり、性能保証値ではない。

## 13. アプリケーションへの提供方針

フロントエンドはPhotoCycleのAPIを経由して
シェアサイクル情報を取得する。

ブラウザからGBFSへの直接通信は推奨しない。

バックエンドは取得データをプロセス内でキャッシュし、
必要なリクエストに応じて更新する。

定期的なバックグラウンド取得は行わない。

保存済みの検証用GBFSデータは
公開用データセットとして配布しない。

## 14. 公開前の確認事項

以下は公開前に確認する必要がある。

- [ ] 各事業者の指定クレジット表記
- [ ] ODPTのAPI利用条件
- [ ] アクセス頻度の制限
- [ ] データ加工時の表示要件
- [ ] キャッシュおよび再配布条件
- [ ] 事業者名・ロゴの利用条件
- [ ] 本番環境からの外部通信条件

CC BY 4.0を採用する方針であるが、
その他の利用条件の確認完了を意味しない。

事業者間の相互利用可否も未確認である。

公開GBFSへの接続成功と、
PhotoCycleの一般公開可否は区別する。

関連資料:

- [API仕様書](bikeshare_api.md)
- [フロントエンド連携ガイド](frontend_bikeshare_guide.md)
- [性能検証](bikeshare_performance.md)

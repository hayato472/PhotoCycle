# 徒歩・シェアサイクル統合経路 API

## GET /api/routing/status

files_present は data/processed/routing に walk.graphml、walk.json、bike.graphml、bike.json が揃っているかを表す。bikeshare_configured はサービスの設定有無であり、空き状況の保証はない。ready は初回の道路網読み込み完了後に true になる。初回は ready が false でも files_present と bikeshare_configured が true なら検索を送ってよい。状態照会は道路網をロードしない。

## POST /api/routing/search

例（Content-Type は application/json）

```json
{
  "origin": {"latitude": 35.45, "longitude": 139.63},
  "destination": {"latitude": 35.46, "longitude": 139.64},
  "departure_at_utc": "2026-12-30T20:08:01+09:00",
  "station_radius_m": 500,
  "station_limit": 5,
  "route_limit": 5
}
```

日時はタイムゾーン必須でUTCへ変換する。末尾3項目は任意で例の値が既定値。上限は status の max_station_radius_m、max_station_limit、max_route_limit を参照。初回検索時のみロック下で両道路網を検証・読み込みする。プロセスごとに保持するため、初回遅延とワーカー数に応じたメモリ増加に注意する。

- 200 では walking_route（経路なしは null）と bikeshare_routes（候補なしは空配列）を返す。partial と providers で情報欠落も確認する。
- 各経路の estimated_distance_m、estimated_duration_seconds、estimated_arrival_at_utc で比較する。自転車候補には rental_station、return_station と徒歩・自転車・徒歩の segments がある。貸出・返却時間は全体の所要時間に含まれる。
- network_path は道路ノードの緯度経度列。両端の接続は直線距離による推定で、通行可能性は未確認。現在の空き状況から将来の貸出・返却は保証できない。候補数に上限があるため全体最適も保証しない。
- 422 は座標、時刻、件数などの入力不備。503 は依存サービス未設定、道路ファイル欠損・破損など。データ更新後はプロセスを再起動する。
- 422 の `detail` は FastAPI の形式を保つ。詳細中の非有限値は JSON 応答のため `"inf"`、`"-inf"`、`"nan"` に変換する。これは非有限値を入力として許可する意味ではない。

## 検証

リポジトリ直下で backend/.venv を有効化して実行する。

```bash
(cd backend && python -m pytest -q tests/test_routing_api.py)
PYTHONPATH=backend python preprocessing/validation/validate_routing_api.py
```

後者は横浜の道路網と既存の保存済みGBFS・候補地点を使う。20検索で120経路を確認し、モック呼び出しは4回。外部GBFSの稼働確認や本番での速度測定は含まない。

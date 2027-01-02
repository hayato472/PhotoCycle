# 撮影候補の多様化

## 方針
写真スコアは変更せず、適格候補から上限件数を選ぶときに MMR を使う。先頭は最高品質候補、その後は `0.95 * (total_score / 100) - 0.05 * max_similarity` を最大化する。同一ランドマークや同地点を一律に除外しない。

類似度は投影座標の距離 d に対する `exp(-d/50m)` に、異なるランドマークなら 0.5、方位差は 0/360 を循環させ `max(0, 1 - 差/90)`、異なる構図種別なら 0.5 を掛ける。方位が欠ける場合は方位係数を適用しない。
全組行列を作らず最大類似度を逐次更新する。候補 n 件・選択 k 件で O(n log n + nk)、追加メモリ O(n)。同点はスコア、距離、候補 ID、ランドマーク ID で決定する。

検索のレスポンス項目は変更せず、選択後は既存のスコア降順に戻す。選ばれる集合は変わり得る。高精度フレーミングは選択後の上位に実施する。plan は選択集合を再度 MMR 順にして経路評価するが、レスポンスは既存のスコア順のまま。
経路なし・締切超過は既存の計算で除外し、同一地点の経路を再利用する。既存の max_locations 上限を増やさず、外部呼び出しも追加しない。

## パラメータと限界
50m と 0.95 は暫定値。変更前 wide_pool の上位50件から20件を選ぶ単一のオフライン比較では、スコア平均は旧 81.455、λ=0.8 で 79.666、0.95 で 81.032、0.97 で 81.377。最小距離は各 11.78m、28.23m、17.86m、11.78m。
0.95 は品質低下を抑えつつ距離を増やす仮説として採用したが、全シナリオへの一般化は未検証。MMR は移動時間や残余時間を目的関数に組み込まない。候補プールと評価上限により到達可能候補を全探索する保証はない。
経路と GBFS は推定・スナップショットであり、実際の到着、車両の空き、天候や安全を保証しない。相対天体位置、見かけの大きさ、焦点距離は類似度に未使用。方向の違いを持つ同地点も残り得る。

## 実データ比較（2027-01-02）
同一 Codespace、実候補・メッシュ・道路網、保存 GBFS をモック搬送、天気取得を無効化。各ケース3回（初回1、warm 2）で同じ条件を変更前後に実行。推定到達可能な結果のみであり、現地検証ではない。

| plan ケース | 件数 前→後 | 平均スコア | 最小/平均距離 m | ランドマーク数・最大集中率 | 平均移動秒 | 経路呼出 |
|---|---:|---:|---:|---:|---:|---:|
| regular | 5→5 | 82.859→82.724 | 18.06/360.30→44.50/648.13 | 3・0.6→4・0.4 | 986.51→911.26 | 5→5 |
| 指定ランドマーク | 5→5 | 81.685→81.685 | 18.06/57.93→18.06/57.93 | 1・1.0→1・1.0 | 未集計 | 5→5 |

short_slack は前後とも 0 件（経路5回）、small_radius・outside_area は前後とも 0 件（経路0回）。空結果は多様性の改善として扱わない。2 warm サンプルでは P95 を十分評価できず、速度・ピークメモリの 110% 目標は未判定。累積 RSS はケース単位の独立ピークではない。

## 再実行とテスト
保存 GBFS と前処理済みアセットが必要。`benchmark_shooting_plan_diversity.py` は実ネットワークと固定フィードで plan を呼ぶ。検索単体は `benchmark_shooting_search.py`（天気無効、経路なし）。出力ファイルに全レスポンスを記録する。

`MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 PYTHONPATH=backend:preprocessing/validation backend/.venv/bin/python -u benchmark_shooting_plan_diversity.py /tmp/plan.json 3`

`MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 PYTHONPATH=backend backend/.venv/bin/python -u benchmark_shooting_search.py /tmp/search.json 3`

`test_shooting_diversity.py`, `test_shooting_plan.py`, `test_shooting_framing_api.py` の同時実行は 50 passed、`test_routing_service.py`, `test_routing_api.py` は 58 passed（各 warning 1）。未コミットの既存修正を含む作業ツリーで実行した。全テストスイートは未実行。実データ比較は自動テストや現地検証の代わりではない。
実行: `cd backend && OPENBLAS_NUM_THREADS=1 .venv/bin/python -m pytest -q tests/test_shooting_diversity.py tests/test_shooting_plan.py tests/test_shooting_framing_api.py`
実行: `cd backend && OPENBLAS_NUM_THREADS=1 .venv/bin/python -m pytest -q tests/test_routing_service.py tests/test_routing_api.py`
`
## 追加観測
plan の moon_dawn は 5→5 件、平均スコア 82.767→82.234、最小/平均ペア距離 24.95/441.82→25.37/706.80 m、ランドマーク数 3→4、最大集中率 0.6→0.4、平均移動 826.66→866.78 秒、経路呼出 5→5。移動時間は悪化した。

検索単体の sun_sunset は 20→20 件、平均 81.455→81.032、最小/平均距離 11.78/551.43→17.86/590.07 m、ランドマーク 5→6。sun_noon は平均 82.029→81.947、最小距離 16.16→16.16 m、平均距離 915.94→918.41 m、ランドマーク 7→8。moon_dawn と small_radius はこの試行ではほぼ変化なし。wide_pool は平均 77.437→77.384、平均距離 564.82→561.04 m と距離は改善していない。多様性は全ケースで単調に改善する保証ではない。

regular plan の warm 2 サンプルの p50/p95 は 518.84/519.80→731.13/739.92 ms、累積ピーク RSS は 913736→908876 KiB。月ケースは 570.63/574.80→617.83/629.96 ms、RSS 913864→909004 KiB。regular の観測 p95 は 110% を超えるが、サンプル不足と経路先の変化・実行環境の揺れを含み、原因や性能目標達成を判定できない。独立プロセスで反復を増やし、経路別内訳を測る必要がある。

追加で plan 単体 11 passed、routing service/API 58 passed（各 warning 1）。全回帰スイートは未実行。GBFS の保存データはリポジトリに同梱されず、時点・内容が変われば同じ結果とは限らない。固定スナップショットの保存とハッシュ記録が次の課題。

既存 benchmark_shooting_plan.py（保存 GBFS、天気無効、3 origins、cold 1 + warm 12）でも cold 5278→5358 ms、warm median/p95 543.26/634.57→747.16/814.06 ms。平均 shoot/route は 248.67/303.84→254.11/492.45 ms。観測 p95 は基準の 128% で 110% 目標を満たしていない。ルート対象が変わるため同一処理の純粋なオーバーヘッドとは言えない。

plan 側だけ λ=0.97 の試行では regular の選択結果は 0.95 と同じで warm p95 は 689.38 ms、moon_dawn は基準と同じ 3 ランドマーク・平均距離 441.82 m に戻った。2 warm サンプルでは速度差を確定できず、月の多様性も失うため 0.95 に戻した。最終構成の diversity + plan テストは 20 passed（warning 1）。

## 追加計測 (2027-01-02)

保存 GBFS・実ネットワーク・実メッシュ、天気無効で各ケース cold 1 + warm 9 回。
現行を先に計測し、基準は両 rerank を `rows[:limit]` に差し替えた模擬基準を別プロセスで後に計測した。
regular と moon の集計値は変更前実測に一致したが、完全な旧版実行ではない。

| ケース | 模擬基準 warm p50/p95 ms | 現行 warm p50/p95 ms |
|---|---:|---:|
| regular | 534 / 708 | 726 / 890 |
| short_slack | 533 / 660 | 744 / 848 |
| landmark | 318 / 399 | 327 / 368 |
| moon_dawn | 596 / 625 | 612 / 723 |

最大累積 RSS は 913388→918072 KiB（約101%）。現行計測中は軽いエディタ操作があった。
9 warm サンプルと逐次実行では p95 の信頼性は不足し、性能目標の達成は証明できない。

診断として検索側だけ MMR を残し、プランの順序のみスコア順に戻した場合、regular / moon の出力指標は元ベースラインと一致した。warm は各2サンプルにすぎず、経路評価対象の影響を示唆するに留まり、遅延の根本原因は特定できない。この変更では観測されたプラン多様性も失われる。

残課題: 固定スナップショットを用いた独立・交互実行の十分な反復で p95 を検証し、選ばれた経路ごとのコストを調査する。性能目標は未達の可能性があり、運用上の到着や車両の実在は保証しない。

## 交互実行の追加診断 (2027-01-02)

同一プロセスで模擬基準（両 rerank を `rows[:limit]` に置換）と現行を AB/BA 交互に実行。保存 GBFS、実ネットワーク・実メッシュ、天気無効。ケースごと各版ウォームアップ1回の後、各版20回。HTTP時間と各 `RoutingService.search` の時間・目的地を記録した。p50は中央値、p95は nearest-rank 19位、単位ms。

| ケース | 模擬基準 p50/p95 | 現行 p50/p95 | 対応ペア差中央値: 全体 / route |
|---|---:|---:|---:|
| regular | 562.1 / 701.7 | 724.9 / 767.0 | +163.9 / +168.0 |
| short_slack | 562.5 / 614.8 | 732.0 / 768.1 | +175.5 / +185.6 |
| landmark | 340.9 / 498.6 | 334.8 / 368.0 | -9.6 / -1.5 |
| moon_dawn | 597.5 / 650.9 | 619.7 / 709.7 | +19.8 / +19.3 |

各 warm 実行の route 呼び出しは5回。結果数は regular/landmark/moon で5、short_slackで0。route合計の中央値は基準→現行で順に 311.9→485.2、301.0→486.7、244.7→246.6、417.0→437.0 ms。regular と short の対応ペアの増加は主に route 計測内に現れた。route以外には検索やシリアライズ等が含まれる。

regular の目的地は4地点共通、各版に固有の1地点があった。固有地点の route 時間中央値は模擬基準33.1 ms、現行174.4 ms。共通地点でも評価順が異なり、4.0→39.8 msと変動した例がある。選択先や評価順序と関連する手掛かりだが、単一地点が原因と証明する介入実験ではない。

この結果は独立した旧版実行ではなく rerank 差し替えによる模擬比較。プロセス内キャッシュやケース順序を共有し、専用環境でもなく、20サンプルのp95は不安定。short_slack の観測p95は約125%だが、性能目標の達成・未達を一般化できない。版別ピークメモリは測っていない。

固定スナップショットの実現可能性は実際の到着や車両の存在を保証しない。次は独立プロセス・固定資産で反復し、route内部と順序/キャッシュを切り分けてから最適化を検討する。
再実行には保存GBFSと処理済みアセットが必要。出力先は上書きされる:
```sh
MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 PYTHONPATH=backend:preprocessing/validation backend/.venv/bin/python -u benchmark_shooting_plan_ab.py /tmp/photocycle-plan-ab-20.json 20
```

スクリプトは py_compile と各版1 warmのスモークを実施。生JSONは /tmp/photocycle-plan-ab-20.json にあり永続成果物ではない。今回、本番コードやAPIは変更していない。
## route順序の内訳（既存トレースの再集計）

regular の20 warm反復では、各版の各順位の目的地は全反復で固定だった。同じ先頭地点は模擬基準133.0 ms、現行133.8 ms。共通地点の一つは3番目から5番目に移り4.0→39.8 ms、別の共通地点は5番目から3番目に移り72.6→72.5 ms。残る共通地点は4番目から2番目に移り55.6→63.6 ms。基準だけの地点は33.1 ms、現行だけの地点は174.4 ms（各地点の中央値）。

これは同じAB/BAデータの観察であり、独立した再現や順序を固定した介入ではない。中央値は加算できず、地点・順序・キャッシュの因果を分離できない。RoutingService.search 内の歩行・自転車キャッシュは検索ごとに局所的で、_try_route は利用可能なplanスコープの経路再利用を参照する。次は同一地点集合の順序を制御し、経路区間・キャッシュヒットを計測して独立プロセスで検証する。p95目標は未確定。
### 同一地点集合の順序診断（2027-01-02）

`benchmark_shooting_plan_order.py` は現行の search/plan rerank を使い、先頭5つの異なる地点をそのままの順序（forward）と逆順（reverse）で評価するオフライン診断である。reverseは地点単位で行を再グループ化する。固定GBFS・実メッシュ/ネットワーク、天気無効、同一プロセスで各ケース1ペアをウォームアップし、以降20ペアを交互にAB/BAで測定した。

例: `MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 PYTHONPATH=backend:preprocessing/validation backend/.venv/bin/python -u benchmark_shooting_plan_order.py /tmp/photocycle-order-20.json 20`

全42回/ケースでroute呼び出しは5回、結果数はregular/short_slack/landmark/moon_dawnで5/0/5/5。各ペアの地点トレースは正確に逆順、forwardの地点順はケース内で不変だった。結果行を順序無視で比較すると全ペアで一致し、ウォーム20ペアではresults以外のレスポンスも一致した。

| ケース | endpoint中央値 forward / reverse (ms) | route合計中央値 forward / reverse (ms) | ペア差中央値 reverse−forward endpoint / route (ms) |
|---|---:|---:|---:|
| regular | 733.9 / 740.9 | 486.4 / 495.2 | -0.7 / +5.8 |
| short_slack | 753.4 / 746.5 | 503.7 / 497.4 | +1.4 / -0.2 |
| landmark | 347.4 / 345.1 | 248.5 / 249.0 | +2.8 / -0.6 |
| moon_dawn | 624.4 / 604.7 | 444.5 / 420.6 | -17.6 / -19.5 |

regularでは同じ地点のroute時間中央値が、1→5番目で133.9→38.0ms、5→1番目で40.5→134.2msに変わった。一方、全routeの合計ペア差中央値は+5.8ms。この一例は先頭にコストが移るパターンと整合するが、キャッシュヒットを直接計測しておらず原因の証明ではない。逆順だけでは先のbaseline/現行差を説明できないことを示唆するが、他の順序・地点・環境には一般化できない。

同一プロセス・共有キャッシュ、非専用マシン、固定資産、天気無効、サンプル20、reverse側の再グループ化が交絡する。これは本番p95や独立した旧版比較ではない。今後は区間・探索木のヒット/ミスを計測し、独立プロセスで反復してから最適化と品質・互換性を再検証する。p95目標は未確定。

## 区間・探索木キャッシュの観測（診断）

`benchmark_shooting_plan_cache.py` は順序診断に、各 `RoutingService.search` 前後の plan-scoped 区間・探索木 LRU `cache_info()` 差分（hit, miss）を追加する。実サービスの計装ではない。各プロセスでウォームアップ1組後、正順・逆順を2組ずつ交互に実行し、別プロセスで2回逐次再現した（固定4ケース、各呼び出し5経路）。全組で目的地列は逆順、結果行は順序を無視すると一致し、結果件数は regular/short_slack/landmark/moon_dawn = 5/0/5/5。両キャッシュ差分は全経路で取得できた。

regular の各プロセス内 warm 4呼び出しを位置別にまとめると、1番目の経路時間中央値は 141.6 / 131.2 ms、5番目は 37.2 / 37.1 ms。両プロセスでそれぞれ区間の hit/miss 中央値は 1番目 0/45、5番目 40/5、探索木は 1番目 33/12、5番目 0/5。正逆を混合しており、各位置の目的地は同一ではない。先頭でミスが多く後続で区間再利用が見られる観測であって、ミスのコストやキャッシュによる因果的な短縮量を証明しない。

計装オーバーヘッド、同一プロセス内の共有状態、固定ケース、少数サンプル、非専用マシン、逆順での再グループ化に注意。別プロセス2回は独立した本番負荷試験ではない。p95目標は未確定。次はキャッシュ有無・目的地・順序を制御した比較、出力同等性と十分な独立反復、専用環境の性能測定を行ってから最適化を判断する。結果ファイルは `/tmp/photocycle-cache-rep-{1,2}.json`（一時ファイル）。
## route間のplanキャッシュ消去による介入（診断）

benchmark_shooting_plan_clear.py は現行rerankと同一目的地順のまま、planスコープの区間・探索木LRUを各route直前に消すclearと通常reuseを交互に比較する。route内の再利用は残る。固定GBFS、実メッシュ・ネットワーク、天気無効で独立した2プロセスを逐次実行し、各ケースはwarmup 1組とwarm 5組。各プロセスの全12呼出でroute数5、結果数はregular/short_slack/landmark/moon_dawnが5/0/5/5。全ペアの完全なJSON応答が等しく、全呼出の目的地順も同一で、キャッシュ差分は非nullだった。

warmのペア差 clear−reuse の中央値をendpoint/route合計msで示す。プロセス1: regular +211.8/+214.5、short_slack +205.9/+202.8、landmark +448.0/+445.6、moon_dawn +177.1/+178.0。プロセス2: 同順に +239.1/+218.1、+205.4/+205.7、+375.1/+409.1、+213.7/+203.6。regularの最初のwarmペアで区間ヒット/ミスはreuseが 0/45, 24/18, 32/16, 13/47, 40/5、clearが 0/45, 0/42, 0/48, 0/60, 0/45 で両プロセスとも同じ。

これはこの介入条件でのroute間再利用の寄与を示唆するが、本番baseline比較でもregressionの原因特定でもない。両キャッシュを同時に消し、route内再利用は残るため完全なcache-offではない。endpoint時間には消去処理を含み、routeタイマーには含まない。5組、固定資産、非専用ホスト、共有OSキャッシュと計測オーバーヘッドの制約があり、p95目標や一般的な削減量は未確定。生JSONは一時ファイル /tmp/photocycle-clear-rep-1.json と -2.json。

実行例: MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 PYTHONPATH=backend:preprocessing/validation backend/.venv/bin/python -u benchmark_shooting_plan_clear.py /tmp/photocycle-clear-rep-1.json 5

## 2027-01-02 追試　キャッシュの制御実験

### 測定条件と再開方法

基準は 745460a。リアルタイム取得を止め、保存済み GBFS を既存の BenchmarkEnvironment で供給し、時計を 2026-12-30 11:08:01.334474 UTC に固定した。天気取得は無効。外部 HTTP 通信なしで TestClient の POST /api/shooting/plan を計時した。対象は実道路、建物、地形、候補データを使う横浜の推定プランである。

- 基準の出発点は (35.45, 139.63)、撮影時刻は基準日時の19.5時間後。検索中心 (35.45, 139.635)、半径2km、fast、上限20件、最大5地点、準備300秒。
- short_slack は撮影6分前出発、landmark は red_brick_warehouse_1 を指定。moon_dawn は月・2026-12-31 07時 JST。north は出発緯度35.454、noon は太陽・同日12時 JST、出発点 (35.448, 139.638)。詳細は benchmark_plan_trials.py の cases で管理する。
- Linux x86_64 の GitHub Codespaces、論理CPU 2、Python 3.12.11、SciPy 1.18.1、NetworkX 3.7、NumPy 2.5.5、FastAPI 0.168.4。OpenBLAS 1スレッド、MALLOC_ARENA_MAX=2。専用ホストではない。
- 個別レスポンス、GBFS、計測ログは Git 管理外の data/cache/plan_trials に置く。再起動時は PROGRESS、実行ログ末尾と JSONL 件数を確認し、途中のファイルを正常結果に混ぜない。再測定には新しい出力先を使う。データ本体はリポジトリに含めない。

固定入力の SHA-256 は各ディレクトリ以下の通常ファイルをリポジトリ相対パスでバイト順に整列し、sha256sum の出力をさらに sha256sum に通した値。入力ファイル名も対象になる。

~~~text
data/cache/bikeshare/raw 84d4e3ef0b639f3c8abc59c443938507b97a71ff6fe97dd674f9cff8897ed22a
data/processed/buildings 680d1b10a30be9905431d101fb3f78ac53d11e4aa370171919974dfe938a784d
data/processed/routing b7f5af3a757e70db8e2a7f19b8ec0cb48f74a3624367ec5a37a45f8eacf51c31
data/processed/candidates 0870ba5eedfcc18246f9c1075b00b8ba22047131770bf6e5621a13ae7865d2c4
data/processed/landmarks 970216bafc5a69bd6f694078ae6cac84114ecc9f415d3296d0230e5187285fcb
data/processed/terrain 90e75a7e058290d1947fbe932cfb767a9767611b3465ef33c7f89e52fd753ae6
data/raw/astronomy 75c2ea1b58617a0c32deaaf415d31e37ab725b4c569234e298e75f08f82c3788
data/raw/geoid 06a8ee35494dfb4f1e6b0c05fa2866cee5d24ba39a46b6b232b2f07ed16af2b7
~~~

### 再利用の範囲

- build_plan は GeoPoint ごとに最良経路と余裕、または不成立を記録する。経路ごとの RoutingService.search にも始終点ペアをキーにした徒歩・自転車別の辞書がある。この2層は全条件で維持した。
- プラン内の区間 LRU は道路網オブジェクトと向きのある始終点をキーとし、256件まで RoadRoute または経路なしを保持する。同じ貸出ポートへの徒歩、同じ貸出・返却ペアの自転車、同一終点への徒歩が再利用できる。近接していても座標が違えば区間の共有はしない。
- 探索木 LRU は道路網と始点ノードのインデックスをキーにし、有向 CSR 上の秒単位の距離・先行ノード配列を保存する。別目的地でも同じ始点の木から経路を復元できる。基準の容量は8。どちらも上限超過時に最も長く参照されていない項目を追い出す。徒歩と自転車は異なる道路網を使う。
- ContextVar と finally の reset・cache_clear により同期処理の終了や例外で解放する。内側の検索は外側の木を借りる。別プラン間で共有しない。道路網は処理中不変が前提で、ネットワークの差し替えでキーが変わる。インプレース更新への自動追随はない。データ変更時は既存手順でプロセスを再起動する。
- GBFS の空き、時刻、到着判定、経路全体の順位を静的区間キーに混ぜず、サービスが都度評価する。独立リクエストのコンテキストは分離される。将来プラン内部で子タスクへコンテキストをコピーする場合、同じキャッシュ参照を継承し得るため、並行実行や寿命を別途検証する必要がある。

### キャッシュ条件ごとの結果

A は区間256件・木8件、B は区間のみ無効、C は木のみ無効、D は両方無効。T16 と T32 は区間256件を保って木の上限のみ変更した。無効化はベンチマーク専用の容量0の LRU で行い、実際に呼ぶ探索関数は同じ。各条件を独立プロセスで A、B、D、C、T16、T32 の順に実行した。regular の初回1回と warm 3回ずつ、全24応答の JSON、評価順、各最良経路の RouteView が一致した。距離、所要時間、経路形状、到着可否、推薦結果を含む。

以下は各リクエスト内の集計値の warm 中央値。時間は ms、RSS は初回を含むプロセスの最大 KiB。H/M はヒット数とミス数。通常は始点別 Dijkstra、局所は代替ノード探索の開始、再探索は局所打ち切り後の仮想始点 Dijkstra の呼び出し回数。格納数は5経路目終了時点。下表のヒット・ミス時間は各種別の累積で、区間ミス時間には木の処理も含む。中央値や入れ子の時間を合算しない。

| 条件 | API | 経路計 | 区間H/M | 木H/M | 通常 | 局所 | 再探索 | 格納数(区間/木) | RSS_KiB |
|---|---|---|---|---|---|---|---|---|---|
| A | 726.48 | 479.47 | 109/131 | 79/52 | 52 | 29 | 29 | 131/8 | 906716 |
| B | 880.54 | 645.69 | 0/240 | 181/59 | 59 | 53 | 53 | 0/8 | 908780 |
| C | 1015.21 | 784.47 | 109/131 | 0/131 | 131 | 29 | 29 | 131/0 | 906952 |
| D | 1665.19 | 1430.50 | 0/240 | 0/240 | 240 | 53 | 53 | 0/0 | 919192 |
| T16 | 613.69 | 381.87 | 109/131 | 102/29 | 29 | 29 | 29 | 131/16 | 907356 |
| T32 | 560.85 | 327.93 | 109/131 | 108/23 | 23 | 29 | 29 | 131/23 | 906416 |

| 条件 | 経路1 | 経路2 | 経路3 | 経路4 | 経路5 | 区間H | 区間M | 木H | 木M |
|---|---|---|---|---|---|---|---|---|---|
| A | 141.79 | 61.28 | 67.70 | 169.71 | 37.35 | 0.18 | 461.33 | 0.06 | 269.62 |
| B | 129.22 | 76.86 | 130.92 | 180.32 | 121.91 | 0 | 627.53 | 0.15 | 284.53 |
| C | 265.36 | 102.35 | 87.77 | 278.57 | 37.44 | 0.17 | 766.83 | 0 | 575.28 |
| D | 261.22 | 231.74 | 279.40 | 355.12 | 297.32 | 0 | 1410.62 | 0 | 1052.00 |
| T16 | 129.20 | 25.78 | 31.03 | 166.10 | 30.09 | 0.15 | 364.93 | 0.08 | 167.99 |
| T32 | 128.74 | 26.00 | 30.38 | 137.37 | 4.32 | 0.15 | 312.53 | 0.08 | 129.47 |


区間無効で通常探索は52回から59回、代替の再探索は29回から53回に増加した。木無効で通常探索は131回になった。単一プランの始点キーは23種類あり、T32 は通常探索を23回に削減し、経路計は479.47から327.93 msに短縮した。局所・再探索は29回のまま。計装ありの短い単一条件の介入であり、多様化前後の速度差すべてをキャッシュだけに帰属できない。

次の比較はこの診断と分離し、計装を付けずに行う。生ログがなくても同じ入力を用意できる環境で再実行できるよう、手順を以下に示す。

### 再実行の準備と診断

リポジトリ直下の Bash で実行する。ベンチマークの本体はこのブランチ上に置く。データと仮想環境は共通、評価コードは各 worktree 内の backend と preprocessing/validation を使用する。既存の未完了ファイルは上書きしない。

~~~bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 MALLOC_ARENA_MAX=2
export PYTHONPATH=backend:preprocessing/validation
py=backend/.venv/bin/python
out=$(mktemp -d data/cache/plan-rerun.XXXXXX)
wt=$(mktemp -d /tmp/pc-run.XXXXXX)
echo "$wt" > "$out/worktrees"
prepare_version() {
    local path="$wt/$1"
    git worktree add -q --detach "$path" "$2"
    for dir in raw processed cache; do
        if ! test -e "$path/data/$dir"; then
            ln -s "$PWD/data/$dir" "$path/data/$dir"
        fi
    done
}
trial_run() {
    local root="$wt/$1"
    shift
    DATA_DIR="$PWD/data" PYTHONPATH="$root/backend:$root/preprocessing/validation" \
        "$py" -u benchmark_plan_trials.py "$@"
}
prepare_version A 1fa3009
prepare_version B 745460a
for dir in data/cache/bikeshare/raw data/processed/{buildings,routing,candidates,landmarks,terrain} data/raw/{astronomy,geoid}; do
    echo "$dir $(find "$dir" -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)"
done > "$out/assets.txt"
for mode in A B D C T16 T32; do
    trial_run B "$out/control-$mode.jsonl" --cache "$mode" --warm 3
done
"$py" summarize_plan_trials.py "$out" control
PYTHONPATH="$wt/B/backend:$wt/B/preprocessing/validation" DATA_DIR="$PWD/data" \
    "$py" benchmark_plan_grid.py "$out/grid2.jsonl"
"$py" summarize_plan_trials.py "$out" grid
~~~

ここで A・B は比較するコードの版。--cache の A～D は別の軸で、すべて版 B に対して上書きする。計測スクリプトは毎回ロードした routing_service.py のパスを標準出力に記録する。外部提供のデータを再配布する手順は含めない。

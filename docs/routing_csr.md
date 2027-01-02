# Alternative road routing

Nearest-pair routing still uses bidirectional Dijkstra. If that pair is
disconnected, settle up to 128 nodes locally. If the optimum is still
unknown, restart from all eligible origins using SciPy directed Dijkstra.
The threshold is provisional. A request-local virtual source charges walking
time to each origin. Add destination walking time before selecting the minimum.
Equal-cost paths may differ. The CSR matrix stores seconds for the selected
mode and retains explicit zero edges. Each restart copies the matrix buffers
and searches the reachable graph. Concurrent requests increase peak memory.

## Synthetic check

Python 3.12, NetworkX 3.7. Row-major 100 by 100 grid, bidirectional
10 m orthogonal edges, walking, origin nodes 0 and 1 with 0 and 15 m
access, destination access 0. One warmup and 50 timed calls to the
alternative solver per case, excluding construction, snapping and nearest
search. Peak traced allocation in a separate call excludes resident graph
and CSR storage and is not process RSS.

| Destination | Solver | Mean ms | Median ms | P95 ms | Peak bytes |
|---|---|---:|---:|---:|---:|
| 101 | Original | 0.0118 | 0.0099 | 0.0184 | 5637 |
| 101 | Hybrid | 0.0349 | 0.0098 | 0.0257 | 5144 |
| 9999 | Original | 52.657 | 50.840 | 64.292 | 870592 |
| 9999 | Hybrid | 3.380 | 3.263 | 6.179 | 924612 |

Both returned 20 m and 1980 m respectively. Validate the threshold,
startup cost, RSS and end-to-end latency on the real routing dataset
before deployment. Run from backend with python -m pytest -q
tests/test_road_network.py tests/test_road_network_alternative.py.

## 横浜の統合経路探索（2026-12-31）

徒歩とシェアサイクルの候補を各検索内で再利用する。貸出・返却候補は各5件まで。
保存したGBFS入力と同一基準時刻で20組を2周し、初回を除く39検索を集計した。
比較元は 0dd7562 の道路探索を使った csr-q7ae4l5l/before.json。
全条件で候補順、ステーション、経路座標のハッシュ、接続距離、所要時間などが一致した。
距離と秒数は小数6桁で照合した。全ての道路での一致を保証するものではない。

| 切り替えノード数 | 平均 ms | P95 ms | CSR回数 / 代替探索382回 |
|---:|---:|---:|---:|
| 128 | 231.55 | 699.17 | 380 |
| 0 | 230.19 | 676.19 | 382 |
| 32 | 219.48 | 620.46 | 382 |
| 64 | 219.45 | 605.55 | 382 |
| 256 | 299.25 | 706.08 | 362 |

初回は同じプロセスで表の順に計測。弱連結成分を使った事前除外も試したが、
64と128のどちらもCSR呼び出し回数は減らず、追加の索引は採用しなかった。

別プロセスで順序を逆にした再測定（平均、P95、初回はms、RSSはMiB）

| 閾値 | 平均 | P95 | 初回 | 最大RSS |
|---:|---:|---:|---:|---:|
| 64 | 231.38 | 681.28 | 607.60 | 1007.16 |
| 128 | 230.55 | 622.12 | 615.39 | 1008.05 |

64の優位は再現しなかったため128を維持する。平均150ms、P95 500msは未達。
今後は通常の双方向探索、候補抽出、代替探索の時間を分けて測定する。

リポジトリ直下で backend/.venv を有効にし、compare_routing.py と保存済みの
before.json を用意して以下を実行する。引数を省略すると5条件を測定する。

```bash
python benchmark_routing_limits.py data/cache/routing/performance/csr-q7ae4l5l/before.json 64 128
```

出力順は閾値、照合結果、平均、P95、初回、最大RSS、CSR回数。
各回の結果は data/cache/routing/performance/thresholds-* に新規保存する。

## 統合検索の始点別再利用（採用版）

上の閾値比較は再利用を導入する前の結果。40検索の計測で合計9.30秒のうち
通常の双方向探索が6.36秒を占めた。通常経路も毎回CSRで解く試験では
平均252.53ms、P95 393.17msだったため、検索内で同じ始点の計算を共有した。

RoutingService.search の同期呼び出しごとに ContextVar でLRUを分離する。
道路網と始点の組ごとに距離と先行ノードの配列を最大8組保持し、終了時は
例外時を含めて破棄する。単独の RoadNetwork.route は双方向探索を維持する。
最寄りノードで到達できない場合は従来通り128ノードを閾値に代替探索する。
同コストの別経路、並行検索数に応じたメモリ増加は引き続き検証対象。

python compare_routing.py で旧版 0dd7562 と比較。csr-grcwhpfq の40検索で
経路照合が一致し、変更レコードは0件。旧版からの変化には代替探索のCSR化も含む。

| 指標 | 旧版 | 採用版 |
|---|---:|---:|
| 平均 ms | 352.79 | 131.35 |
| 中央値 ms | 256.57 | 123.21 |
| P95 ms | 835.05 | 207.15 |
| 初回 ms | 635.57 | 515.01 |
| 最大RSS MiB | 991.24 | 1007.06 |

道路、統合経路、シェアサイクル関連のテストは463件成功、警告1件。
閾値5条件、重み付き接続、一方通行、例外時の解放、並行検索の独立性を確認した。

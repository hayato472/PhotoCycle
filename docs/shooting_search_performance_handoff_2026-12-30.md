# PhotoCycle performance handoff

2026-12-30 時点。不完全な作業の引継ぎです。高速化は未実装です。

## 状態
- ブランチ: `feature/shooting-search-performance`。Phase 1 の探索的計測まで。Phase 1 自体も未完了。
- 本番バックエンドの高速化・キャッシュ、新規回帰テスト、要求された仕様書更新は未着手。API の変更なし。
- コミット・プッシュ・マージはしていない。バックエンド全件テストは約2%で中断し、成功とは扱えない。

## 未コミットの作業
- `preprocessing/validation/benchmark_search_stages.py`: 地形オプションと追加タイマー。
- `preprocessing/validation/benchmark_search_reuse.py`: 地形対応シグネチャに実験コードを修正。
- `preprocessing/validation/benchmark_shooting_framing_api.py`: 地形オプションと結果3件のシナリオ対応。
これらは計測用で本番キャッシュではない。差分をレビューする。既存の `frontend/package-lock.json` に触れず、未追跡 `photocycle_handover.zip` はコミットしない。地理データを上書きせず、APIキー・.envを公開しない。

## 暫定ベースライン
TestClient、気象をモックで無効化。各ケース5回、共通ウォームアップ後の単一プロセス順次計測。エディタ操作が一部と重なった。P95はnearest-rankで、n=5では最大値。壁時計時間 ms。

| ケース | 地形なし 平均/中央値/P95 | 地形あり 平均/中央値/P95 |
|---|---:|---:|
| 通常検索 | 3198/3186/3471 | 3303/3090/4301 |
| 上位3件構図付き検索 | 4556/4602/4898 | 4346/4110/5349 |
| 個別地点評価 | 11.1/11.1/11.7 | 17.8/17.9/21.5 |
| 個別高精度構図 | 270/237/382 | 228/225/244 |

地形ありの最初の通常検索ウォームアップは5907 ms（1回のみ）。プロセス全体の最大RSSは地形なし739288 KiB、あり739844 KiB。起動と全ケースを含み、リクエスト単体のメモリではない。

## ボトルネックと再利用実験
地形ありの単発ステージ計測ではサービス3448 ms、天体位置656回1716 ms、天体可視性655回801 ms、構図920回471 ms、候補取得43 ms、地形適用18回41 ms。タイマーは包含関係があり加算できない。

地形なしの単一条件で実験的monkey patchは初回3544 ms、再検索847/784 ms。14件のJSONは経過時間を除き一致したが、他条件の精度検証ではない。identityキーは更新時の無効化等が不十分で本番採用不可。

## 再開手順
1. まず3つのベンチマーク差分を確認。検索には既にベクトル化した保守的事前フィルタとリクエスト内キャッシュがあり、天体計算にはスレッド内時刻キャッシュがある。重複実装しない。
2. 計測を補完: 初回と反復の分布・メモリ、気象、建物遮蔽、ランドマーク可視性、地形、スコア、構図を分離。地形・補助標高の有無、太陽/月、時刻、半径、品質を変え、競合のない条件で再実行する。
3. 計測に基づき精度を保って改善。キャッシュを導入するなら全影響条件をキーに含め、容量・データ更新/天体暦のライフサイクル・スレッド安全性・気象TTLを設計。時刻や座標を安易に丸めない。
4. 前後で候補/ランドマークID、件数、順位、スコア、天体位置、可視/遮蔽/不明率、方向と画角を比較。整数・分類・順位は原則一致、浮動小数点の許容誤差は根拠を明記。不明を根拠なく可視にせず、海岸欠測を無条件に補完しない。
5. 新規回帰テストを追加し、バックエンド全件・補助標高重点・海岸線/地形前処理を実行。テスト削除や条件緩和は禁止。目標未達の原因も精度を下げず報告する。
6. `docs/backend_runtime.md` と `docs/shooting_search_api.md` を更新し、要求された `docs/shooting_search_performance.md` を作成する。

## 再現・一時成果物
リポジトリルートから。最初は地形なし、同じコマンドに `--include-terrain` を加えると地形あり。DEMが利用可能であることが必要。

`PYTHONPATH=backend backend/.venv/bin/python preprocessing/validation/benchmark_search_stages.py /tmp/stages-example.json`
`PYTHONPATH=backend backend/.venv/bin/python preprocessing/validation/benchmark_shooting_framing_api.py --repeat 5 --output /tmp/framing-example.json`

ステージ計測の対象は太陽、35.45/139.635、半径2000m、2026-12-29 16:00+09、limit 50。別条件への一般化はできない。出力先は地形あり/なしで変更して保存する。
全件テストの再実行例: `(cd backend && .venv/bin/pytest -q tests)`。中断ログは `/tmp/photocycle-task18-pytest-baseline.log`。

元の計測JSONは `/tmp/photocycle-task18-baseline.json`、`/tmp/photocycle-task18-terrain-before.json`、`/tmp/photocycle-task18-framing-before.json`、`/tmp/photocycle-task18-framing-terrain-before.json`。/tmpは一時領域で消える可能性がある。
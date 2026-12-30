# シェアサイクル連携 性能検証

## 1. 検証目的

GBFSクライアントによる全国ポートデータの
取得後処理について、正確性を維持しながら
JSON解析および正規化の処理負荷を削減する。

## 2. 検証環境

- 検証日: 2026-12-30
- 実行環境: GitHub Codespaces
- Python: 既存バックエンド仮想環境
- MALLOC_ARENA_MAX: 2
- HTTP通信: httpx.MockTransport
- ウォームアップ: 各フィード2回
- 本計測: 各フィード10回
- 評価指標: 処理時間の中央値
- 外部APIへの追加アクセス: 0回

## 3. 対象データ

| Provider | Feed | Records | Bytes |
|---|---|---:|---:|
| HELLO CYCLING | station_information | 16091 | 11154932 |
| HELLO CYCLING | station_status | 16091 | 8576783 |
| DOCOMO | station_information | 6224 | 1254615 |
| DOCOMO | station_status | 6224 | 1489332 |

基本情報22315件、稼働状況22315件を対象とした。

## 4. 最適化内容

### 4.1 座標検証

JSON由来の座標値について、numbers.Realによる
抽象数値型の判定を標準のintおよびfloatの
型判定へ変更した。

bool、非有限値、範囲外座標は引き続き拒否する。

### 4.2 タイムスタンプ変換

station_statusの正規化処理内で、
同一のUNIXタイムスタンプに対する
datetime変換結果を再利用する。

キャッシュはフィード単位で生成し、
正規化処理の終了後に破棄する。

新規依存ライブラリは追加していない。

## 5. 性能検証結果

単位: ms

| Provider | Feed | Baseline | Optimized | Speedup |
|---|---|---:|---:|---:|
| HELLO CYCLING | Information | 227.029 | 185.156 | 1.226 |
| HELLO CYCLING | Status | 141.495 | 145.841 | 0.970 |
| DOCOMO | Information | 50.264 | 37.808 | 1.329 |
| DOCOMO | Status | 33.045 | 33.196 | 0.995 |
| Total | | 451.833 | 402.001 | 1.124 |

処理時間削減率: 11.03%

Totalは4フィードの中央値の合計であり、
一括実行時間の中央値ではない。

### 5.1 正規化処理

| Provider | Feed | Baseline | Optimized |
|---|---|---:|---:|
| HELLO CYCLING | Information | 125.101 | 83.611 |
| HELLO CYCLING | Status | 77.336 | 75.904 |
| DOCOMO | Information | 35.015 | 18.701 |
| DOCOMO | Status | 21.861 | 18.943 |
| Total | | 259.313 | 197.159 |

正規化処理時間の削減率は約23.97%であった。

## 6. 正確性検証

- 単体テスト: 116 passed
- 実データ照合: 44630 records
- ポートID結合率: 100%
- 負の返却可能台数: 12件をNoneへ正規化
- 4フィードの出力SHA-256: 完全一致

取得時刻fetched_at_utcは実行ごとに変化するため、
出力ハッシュの比較対象から除外した。

## 7. 再現方法

リポジトリルートから実行する。

    MALLOC_ARENA_MAX=2 backend/.venv/bin/python \
      preprocessing/validation/benchmark_gbfs_client.py \
      --repeat 10 --label optimized

    backend/.venv/bin/python \
      preprocessing/validation/compare_gbfs_performance.py

比較には事前に取得したbaseline.jsonが必要である。

計測結果の保存先:

    data/cache/bikeshare/performance/baseline.json
    data/cache/bikeshare/performance/optimized.json
    data/cache/bikeshare/performance/comparison.json

これらはGit管理対象外とする。

## 8. 制約および残存課題

稼働状況フィードでは正規化時間が短縮した一方、
フィード全体の中央値はわずかに悪化した。

計測は同一環境で順次実行しており、
CPU負荷やメモリ状態の変動を完全には排除できない。

実ネットワーク通信、空間インデックス構築、
ポート情報キャッシュ、並行リクエスト処理は
今回の計測対象に含まれない。

したがって、B12全体の性能目標を達成したとは
現時点では判断しない。

次工程ではキャッシュによって外部API通信および
全国ポートデータの再正規化頻度を削減する。

## Repositoryの性能検証

### 検証環境

- GitHub Codespaces
- 保存済みGBFS 2.3データ
- httpx.MockTransport
- MALLOC_ARENA_MAX=2
- 外部HTTP通信なし

検証スクリプト:

`preprocessing/validation/benchmark_bikeshare_repository.py`

検証結果:

`data/cache/bikeshare/performance/repository.json`

### データ整合性

| 事業者 | 基本情報 | 稼働状況との一致件数 |
| --- | ---: | ---: |
| HELLO CYCLING | 16091 | 16091 |
| ドコモ | 6224 | 6224 |
| 合計 | 22315 | 22315 |

保存済みデータにおけるID一致率は100%であった。

### 初回読み込み

両事業者の基本情報・稼働状況の取得、
JSON解析、正規化、ID辞書構築を含む初回処理時間は
787.506msであった。

実ネットワーク通信時間および空間インデックス構築時間は
含まれていない。

### キャッシュ済み処理性能

単位はmsとする。

| 指標 | Repository参照 | ポートID検索 |
| --- | ---: | ---: |
| 計測回数 | 1000 | 10000 |
| 平均 | 0.027942 | 0.013689 |
| 中央値 | 0.028834 | 0.010149 |
| P95 | 0.032931 | 0.019426 |
| 最大 | 0.849795 | 0.867829 |
| 合計 | 27.941747 | 136.892758 |

両処理ともP95が1ms以内という目標を達成した。

Repository参照は両事業者のキャッシュ済み
ProviderSnapshotを取得する処理である。

ポートID検索は事業者別キャッシュ参照と
StationSnapshotの生成を含む。

### キャッシュ再利用

キャッシュ有効期間内では以下の処理が発生しないことを
確認した。

- 外部フィードの再取得
- 基本情報の再正規化
- 稼働状況の再正規化
- ID辞書の再構築
- ID一致件数の再集計

### 稼働状況のみの更新

基本情報のTTLを検証用データに限り1800秒に変更し、
稼働状況のTTLを60秒として検証した。

- 更新処理時間: 305.295ms
- 基本情報辞書の累計構築回数: 1
- 稼働状況辞書の累計構築回数: 2

稼働状況のみの更新時に基本情報辞書が
再構築されないことを確認した。

このTTL変更は検証専用であり、
実際の提供元のTTLを変更するものではない。

### 障害耐性

HTTP 503を模擬した検証において以下を確認した。

- 最後に正常取得したデータの保持
- 既存ID辞書の再利用
- 期限切れデータの利用可否を不明として処理
- クールダウン期間内の100回の再取得要求を抑制
- 障害解消後の正常状態への復旧

### 並行処理

16スレッドから同一事業者への初回取得を実行した。

- 全スレッドの処理完了時間: 476.724ms
- 基本情報の取得回数: 1
- 稼働状況の取得回数: 1
- 全スレッドで同一のID辞書を再利用

同一プロセス内における重複取得防止を確認した。

### 検証結果

- 正確性検証: 全項目成功
- キャッシュ済み性能目標: 達成
- Mock HTTPリクエスト: 11回
- 外部HTTPリクエスト: 0回

### 残存課題

- 初回読み込み性能の改善余地
- 実ネットワーク通信を含む応答時間の計測
- HTTP API全体の応答時間の計測
- 複数プロセス環境でのキャッシュ共有
- 長時間運用時のメモリ使用量の検証

## 周辺ポート検索と撮影候補の検証（B12-6）

2026-12-30 に保存した HELLO CYCLING 16,091 件とドコモ・バイクシェア
6,224 件を使用。評価時刻は 2026-12-30 11:08:01.334474 UTC に固定した。
以下は外部通信を含まないサービス層の実測値。環境負荷や実行時刻が異なるため、
新旧の時間差には実装変更以外の影響も含まれる。

| キャッシュ利用時（各 500 回、上限 20 件） | 変更前 P95 (ms) | 変更後 P95 (ms) |
| --- | ---: | ---: |
| 両社・全用途 | 23.677 | 4.439 |
| 両社・貸出 | 19.874 | 5.341 |
| 両社・返却 | 19.400 | 4.524 |
| HELLO CYCLING | 12.438 | 2.553 |
| ドコモ・バイクシェア | 8.568 | 1.893 |

初回検索は 424.428 ms。状態だけの更新では空間インデックスを再構築しなかった。
16 並列の初回検索で結果はすべて一致し、モックへの要求は両社合計 4 回だった。
障害時の再試行抑制と全事業者の障害検出も確認した。

- 空間検索単体は 100 条件で総当たりと一致し、最大距離差は 0 m だった。
- 100 条件 × 3 用途 × 3 事業者指定 × 5 上限（1、10、20、50、100）の
  4,500 検索で保存済みの変更前実装と全フィールドが一致した。
  利用可否の評価回数は 876,900 回から 92,536 回に減った。
- 同じ 4,500 条件で、半径内の全候補を評価して絞り込む参照処理とも一致した。
- 撮影候補 6,692 件で ID 指定と座標指定の返却ポート検索が一致した。
  この時点では全候補で半径 500 m 以内に返却可のポートがあった（上限 20 件）。
  これは保存時点の結果で、将来の空きや徒歩での到達可能性は未検証。

### 再検証

保存済み GBFS データ、fetch_summary.json、撮影候補 Parquet とメタデータが必要。
リポジトリ直下から以下を実行する。最後のコマンドは旧ソースを必要とせず、
全件評価と撮影候補の照合結果を data/cache/bikeshare/performance/service_comparison.json に保存する。

```bash
export MALLOC_ARENA_MAX=2
backend/.venv/bin/python preprocessing/validation/benchmark_bikeshare_spatial.py
backend/.venv/bin/python preprocessing/validation/benchmark_bikeshare_service.py
backend/.venv/bin/python preprocessing/validation/compare_bikeshare_service.py
```

## HTTP API の検証（B12-7、B12-8）

再実行はリポジトリ直下で次のコマンドを使用する。

    MALLOC_ARENA_MAX=2 backend/.venv/bin/python preprocessing/validation/validate_bikeshare_api.py

保存済み 22,315 ポートと実際の撮影候補を使用し、FastAPI TestClient で
起動から終了まで検証した。外部 GBFS 通信は保存データで代替した。
測定結果は data/cache/bikeshare/performance/api.json に保存される。

- 初回検索 457.37 ms。起動処理は計測外。
- 横浜の撮影候補 5b2154e06a7bdcb7119d8514、半径 500 m、上限 20 件。
  キャッシュ利用時の各 100 回の P95 は all 4.65 ms、rent 4.45 ms、return 3.79 ms。
  いずれも目標 50 ms 以内。クライアント側の JSON 解析は計測外。
- 状態と事業者一覧の参照時は外部要求なし。ポート詳細と候補 ID 検索は座標検索と一致。
- TTL 経過後の 16 並列検索で追加取得は両社合計 4 件。全応答が一致した。
- 障害時に期限切れとなったポートは all のみで返し、貸出・返却候補から除外した。
  再試行待機中の追加要求なし。復旧後に partial が解除されることを確認した。

公開 GBFS に接続した別測定では、同じ地点の座標検索で初回 2551.11 ms、
再検索 3.83 ms（各 1 回）。HELLO CYCLING 16,091 件、ドコモ 6,222 件で、
各社の基本情報と状態の ID はすべて対応した。検索結果は 8 件、全件 fresh。
保存データと取得日時が異なるため件数は変動する。通信時間は保証値ではない。

## 全バックエンド回帰テスト（B12-10）

検証日: 2026-12-30
検証対象コミット: 6a4d38e

### 実行環境

- GitHub Codespaces
- CPU: 2 cores
- RAM: 7.8 GiB
- Python: 3.12.11
- pytest: 9.2.0
- pip check: 正常

メモリ消費を抑えるため、テストファイル単位で
独立したプロセスを起動し、逐次実行した。

環境変数:

- MALLOC_ARENA_MAX=2
- OMP_NUM_THREADS=1
- OPENBLAS_NUM_THREADS=1
- MKL_NUM_THREADS=1
- NUMEXPR_NUM_THREADS=1

### 検証結果

| Metric | Result |
|---|---:|
| Test files | 94 |
| Successful files | 94 |
| Existing tests passed | 5322 |
| Bikeshare tests passed | 441 |
| Total passed | 5763 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 0 |
| Xfailed | 0 |
| Xpassed | 0 |
| Warnings | 25 |
| Total execution time (s) | 366.60 |

全94ファイルの個別ログと集計結果を
独立した処理で照合し、一致を確認した。

既存機能に対するテスト上の回帰は検出されなかった。

### 警告

- StarletteDeprecationWarning: 17件
- SciPy RuntimeWarning: 8件

Starletteの警告はTestClientとhttpxの
組み合わせに関する非推奨警告である。

SciPyの警告は天頂付近のPowell法による
構図最適化で発生した。

該当テストはすべて成功している。

依存関係および構図最適化処理の改善は
別途保守課題として扱う。

### 検証記録

保存先:

data/cache/bikeshare/regression/

- run_regression.py
- progress.json
- summary.json
- テストファイル別ログ

これらの実行記録はGit管理対象外である。

単一プロセスでの全テスト実行、
本番環境での負荷耐性は未検証である。

B11との実行時間の差は実行条件が異なるため、
アプリケーションの高速化を示すものではない。

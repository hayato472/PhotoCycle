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
- 空間インデックス構築時間の計測
- HTTP API全体の応答時間の計測
- 複数プロセス環境でのキャッシュ共有
- 長時間運用時のメモリ使用量の検証

現時点ではキャッシュ済みID検索の追加最適化を行わず、
周辺ポート検索機能の実装を優先する。

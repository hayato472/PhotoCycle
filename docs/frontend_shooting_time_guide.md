# 撮影可能時間帯検索API フロントエンド連携ガイド

## 1. 機能概要

撮影地点とランドマークを固定し、指定期間内における
太陽または月の撮影可能時間帯を検索する。

既存の撮影地点検索APIで取得した candidate_id と landmark_id
を利用することを想定する。

## 2. エンドポイント

POST /api/shooting/windows

Content-Type: application/json

Viteの開発環境では既存の /api プロキシを利用できる。

## 3. リクエストパラメータ

| パラメータ | 型 | 必須 | 初期値 | 説明 |
|---|---|---|---|---|
| candidate_id | string | Yes | - | 撮影地点ID、1〜128文字 |
| landmark_id | string | Yes | - | ランドマークID、1〜128文字 |
| body | string | Yes | - | sun または moon |
| start_datetime | string | Yes | - | タイムゾーン付き開始日時 |
| end_datetime | string | Yes | - | タイムゾーン付き終了日時 |
| step_minutes | integer | No | 1 | 評価間隔、1〜60分 |
| min_score | number | No | 0 | 最低スコア、0〜100 |
| quality | string | No | standard | fast / standard / high |
| include_terrain | boolean | No | false | 地形遮蔽を評価する |
| include_weather | boolean | No | false | 気象情報を利用する |
| include_samples | boolean | No | false | 全評価サンプルを返す |

未定義のフィールドは送信しない。

数値および真偽値を文字列として送信しない。

## 4. リクエスト例

以下は検証に使用した横浜赤レンガ倉庫1号館の例である。

```json
{
  "candidate_id": "5b2154e06a7bdcb7119d8514",
  "landmark_id": "red_brick_warehouse_1",
  "body": "sun",
  "start_datetime": "2026-12-29T14:00:00+09:00",
  "end_datetime": "2026-12-29T17:00:00+09:00",
  "step_minutes": 1,
  "min_score": 0,
  "quality": "standard",
  "include_terrain": false,
  "include_weather": false,
  "include_samples": false
}
```

## 5. レスポンス

### 5.1 トップレベル

| フィールド | 型 | 説明 |
|---|---|---|
| candidate_id | string | 撮影地点ID |
| landmark_id | string | ランドマークID |
| body | string | 対象天体 |
| start_utc | string | 検索開始時刻、UTC |
| end_utc | string | 検索終了時刻、UTC |
| step_minutes | integer | 評価間隔 |
| quality | string | 評価品質 |
| evaluation_count | integer | 評価した時刻数 |
| include_weather | boolean | 気象情報利用の指定 |
| terrain_checked | boolean | 地形遮蔽評価の有無 |
| weather_available_count | integer | 気象情報を利用できた時刻数 |
| min_score | number | 指定された最低スコア |
| window_count | integer | 撮影可能区間数 |
| matching_sample_count | integer | 条件を満たした時刻数 |
| windows | array | 撮影可能区間 |
| best_datetime_utc | string / null | 検索期間全体の最適時刻 |
| best_score | number / null | 検索期間全体の最高スコア |
| include_samples | boolean | サンプル返却の指定 |
| samples | array | 全評価結果、省略可能 |
| elapsed_ms | number | サーバー内部の処理時間 |
| approximate | boolean | 近似評価であることを示す |
| continuous_visibility_confirmed | boolean | 連続可視性の確認状態 |

include_samples=false の場合、samples フィールド自体が存在しない。

elapsed_ms は通信時間やブラウザ描画時間を含まない。

### 5.2 windows の各要素

| フィールド | 型 | 説明 |
|---|---|---|
| start_utc | string | 最初の適格サンプルの時刻 |
| end_utc | string | 最後の適格サンプルの時刻 |
| best_datetime_utc | string | 区間内の最適撮影時刻 |
| best_score | number | 区間内の最高スコア |
| min_score | number | 区間内の実際の最低スコア |
| mean_score | number | 区間内の平均スコア |
| sample_count | integer | 区間内の適格サンプル数 |
| duration_seconds | number | 最後と最初のサンプルの時刻差 |

トップレベルの min_score は検索条件である。
区間内の min_score は実際に観測された最低スコアである。

両者を混同しないこと。

### 5.3 実データによる結果例

以下は実際の検証結果から主要項目を抜粋したものである。

```json
{
  "evaluation_count": 180,
  "window_count": 2,
  "matching_sample_count": 71,
  "windows": [
    {
      "start_utc": "2026-12-29T05:00:00+00:00",
      "end_utc": "2026-12-29T06:04:00+00:00",
      "best_datetime_utc": "2026-12-29T05:00:00+00:00",
      "best_score": 84.25,
      "min_score": 75.0703,
      "mean_score": 84.09675538461538,
      "sample_count": 65,
      "duration_seconds": 3840.0
    },
    {
      "start_utc": "2026-12-29T06:57:00+00:00",
      "end_utc": "2026-12-29T07:02:00+00:00",
      "best_datetime_utc": "2026-12-29T06:59:00+00:00",
      "best_score": 84.2366,
      "min_score": 71.75,
      "mean_score": 81.01246666666667,
      "sample_count": 6,
      "duration_seconds": 300.0
    }
  ],
  "best_datetime_utc": "2026-12-29T05:00:00+00:00",
  "best_score": 84.25,
  "continuous_visibility_confirmed": false
}
```

## 6. 詳細サンプル

include_samples=true の場合、適格・不適格を問わず、
全評価時刻の詳細な撮影評価結果を取得できる。

各サンプルは次の主要フィールドを持つ。

| フィールド | 内容 |
|---|---|
| candidate | 撮影地点情報 |
| landmark | ランドマーク情報 |
| distance_m | 固定地点評価のため0 |
| body | 対象天体 |
| datetime_utc | 評価時刻 |
| position | 天体方位角、高度、視直径 |
| composition | 構図評価 |
| camera | 推奨カメラ方位角、高度 |
| celestial_visibility | 天体可視・遮蔽・不明割合 |
| landmark_visibility | ランドマーク可視性、未評価時はnull |
| weather | 気象スコアと利用状態 |
| score | 総合スコア、適格状態、不適格理由 |
| approximate | 近似評価フラグ |
| terrain_checked | 地形評価フラグ |
| access_verified | 撮影地点の立入確認フラグ |
| full_visibility_confirmed | 完全可視性確認フラグ |

各サンプルの詳細な評価項目は既存の撮影評価結果と共通する。

score.eligible は既存の撮影適格条件を示す。

時間帯検索の最低スコア条件も含めて判定する場合は、
score.eligible と score.total_score >= min_score の両方を確認する。

詳細な構図計算結果 framing は本APIには含まれない。

## 7. TypeScript型定義例

```ts
export type CelestialBody = "sun" | "moon";

export type SamplingQuality =
  | "fast"
  | "standard"
  | "high";

export interface ShootingWindowsRequest {
  candidate_id: string;
  landmark_id: string;
  body: CelestialBody;
  start_datetime: string;
  end_datetime: string;
  step_minutes?: number;
  min_score?: number;
  quality?: SamplingQuality;
  include_terrain?: boolean;
  include_weather?: boolean;
  include_samples?: boolean;
}

export interface ShootingWindow {
  start_utc: string;
  end_utc: string;
  best_datetime_utc: string;
  best_score: number;
  min_score: number;
  mean_score: number;
  sample_count: number;
  duration_seconds: number;
}

export interface ShootingTimeSample {
  datetime_utc: string;
  score: {
    total_score: number;
    eligible: boolean;
    weather_available: boolean;
    rejection_reasons: string[];
  };
}

export interface ShootingWindowsResponse {
  candidate_id: string;
  landmark_id: string;
  body: CelestialBody;
  start_utc: string;
  end_utc: string;
  step_minutes: number;
  quality: SamplingQuality;
  evaluation_count: number;
  include_weather: boolean;
  terrain_checked: boolean;
  weather_available_count: number;
  min_score: number;
  window_count: number;
  matching_sample_count: number;
  windows: ShootingWindow[];
  best_datetime_utc: string | null;
  best_score: number | null;
  include_samples: boolean;
  samples?: ShootingTimeSample[];
  elapsed_ms: number;
  approximate: boolean;
  continuous_visibility_confirmed: boolean;
}
```

ShootingTimeSample はタイムライン表示用の最小型定義である。
詳細な撮影評価を表示する場合は既存の撮影評価型を再利用する。

## 8. API呼び出し例

```ts
export async function searchShootingWindows(
  payload: ShootingWindowsRequest,
  signal?: AbortSignal
): Promise<ShootingWindowsResponse> {
  const response = await fetch("/api/shooting/windows", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    throw new Error(
      `Shooting time search failed: ${response.status}`
    );
  }

  return response.json();
}
```

## 9. 日時の表示

レスポンスの日時はUTCで返される。

日本国内向けの画面では日本標準時に変換して表示する。

```ts
export function formatShootingTime(utc: string): string {
  return new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(new Date(utc));
}
```

日付をまたぐ検索では時刻だけでなく日付も表示する。

## 10. エラー処理

| HTTPステータス | 内容 | 推奨対応 |
|---|---|---|
| 200 | 正常終了 | 検索結果を表示 |
| 422 | 入力値または検索条件が不正 | 入力条件を修正 |
| 503 | 撮影検索サービスまたはDEMが利用不可 | 利用不可を表示 |
| 500 | 予期しないサーバー内部エラー | エラー表示と再試行案内 |

422の detail は、DTOの検証エラーでは配列、
サービスの入力検証エラーでは文字列となる場合がある。

撮影可能区間が存在しない場合もHTTP 200となる。

この場合は windows=[]、window_count=0、
best_datetime_utc=null、best_score=null となる。

## 11. フロントエンドの推奨実装

1. 既存の撮影地点検索結果から地点とランドマークを選択する。
2. 検索開始・終了日時を入力する。
3. 対象天体、探索間隔、最低スコアを指定する。
4. 撮影可能時間帯検索APIを呼び出す。
5. 区間一覧と最適撮影時刻を表示する。
6. 必要に応じて時系列スコアグラフを表示する。
7. 選択した撮影時刻で既存の撮影評価APIを呼び出す。

高精度構図を表示する場合は、選択した時刻を datetime_value とし、
/api/shooting/evaluate に include_framing=true を指定する。

時間帯検索と再評価で気象情報の利用条件が異なる場合、
スコアが変化する可能性がある。

## 12. UI実装時の注意事項

### 検索制限

最大24時間かつ最大300評価である。

評価回数は次の式で事前確認できる。

```ts
const count = Math.ceil(
  (new Date(end).getTime() - new Date(start).getTime()) /
    (stepMinutes * 60_000)
);
```

開始・終了日時の妥当性、期間、探索間隔も個別に検証する。

### 区間表示

windows の end_utc は最後の適格サンプルの時刻であり、
厳密な撮影可能性の終了時刻ではない。

単一サンプルの区間は duration_seconds=0 となるため、
タイムライン上で点として表示するなどの対応が必要となる。

### 気象情報

気象情報なしの最高スコアは85点である。

気象情報あり・なしのスコアを同一条件の評価として扱わない。

weather_available_count が evaluation_count より小さい場合は、
一部または全部の時刻で気象情報が利用できていない。

### 表示上の注意

撮影可能時間帯はモデルに基づく推定である。

「撮影可能性が高い時間帯」などの表現を用い、
撮影成功や連続可視性を保証する表現は避ける。

### レスポンス容量

区間一覧のみを表示する場合は include_samples=false を推奨する。

時系列グラフや各時刻の詳細評価が必要な場合のみ
include_samples=true を利用する。

### リクエスト管理

検索中のローディング表示を実装する。

入力条件の変更や画面遷移時には AbortController を利用し、
古い検索結果が新しい検索結果を上書きしないようにする。

ブラウザ側の通信中断は、サーバー側の計算停止を保証しない。

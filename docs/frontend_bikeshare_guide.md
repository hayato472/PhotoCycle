# PhotoCycle フロントエンド向けシェアサイクル連携ガイド

## 1. 目的

本資料は、フロントエンドからPhotoCycleの
シェアサイクルAPIを利用するための実装ガイドである。

バックエンド実装基準: 396319f

対象機能:

- 現在地周辺の貸出ポート検索
- 撮影候補周辺の返却ポート検索
- 地図上へのポート表示
- ポート詳細情報の表示
- 事業者別の絞り込み
- データ鮮度と利用可否の表示
- 通信エラーおよび部分障害への対応

正式なAPI仕様はbikeshare_api.mdを参照する。

本資料のTypeScriptコードは実装例であり、
フロントエンドへの組み込みは別途行う。

## 2. APIへの接続

開発環境では既存のViteプロキシを利用する。

フロントエンドからのリクエスト:

    /api/bikeshare/stations/nearby

バックエンド:

    http://127.0.0.1:8000

APIのベースパス:

    /api/bikeshare

既存のAPIクライアントが存在する場合は、
そのベースURL設定およびエラー処理を優先する。

/apiの二重付加に注意する。

ブラウザからODPTのGBFSへ直接アクセスしない。

バックエンドを経由することで、
データ正規化、キャッシュ、鮮度判定、
障害時のフォールバックを共通化する。

## 3. エンドポイント

| Endpoint | 用途 |
|---|---|
| GET /status | サービス状態 |
| GET /providers | 対応事業者 |
| GET /stations/nearby | 座標周辺の検索 |
| GET /stations/{provider}/{station_id} | ポート詳細 |
| GET /candidates/{candidate_id}/nearby | 撮影候補周辺の検索 |

すべてのパスに/api/bikeshareを付加する。

## 4. TypeScript型定義

配置例:

    frontend/src/types/bikeshare.ts

既存のフロントエンド構成に合わせて配置を変更してよい。

```typescript
export type BikeShareProvider =
  | "hellocycling"
  | "docomo-cycle";

export type StationPurpose =
  | "all"
  | "rent"
  | "return";

export type DataFreshness =
  | "fresh"
  | "stale"
  | "expired"
  | "unknown";

export type FeedCacheState =
  | "empty"
  | "ready"
  | "degraded"
  | "unavailable";

export interface StationInformation {
  provider: BikeShareProvider;
  station_id: string;
  name: string;
  latitude: number;
  longitude: number;
  capacity?: number | null;
}

export interface StationStatus {
  provider: BikeShareProvider;
  station_id: string;
  num_bikes_available: number | null;
  num_docks_available: number | null;
  is_installed: boolean | null;
  is_renting: boolean | null;
  is_returning: boolean | null;
  station_reported_at_utc: string | null;
}

export interface StationAvailability {
  freshness: DataFreshness;
  data_age_seconds: number | null;
  rentable: boolean | null;
  returnable: boolean | null;
  availability_guaranteed?: boolean;
}

export interface StationView {
  station_key: string;
  information: StationInformation;
  status: StationStatus | null;
}

export interface NearbyItem {
  station: StationView;
  distance_m: number;
  availability: StationAvailability;
}

export interface ProviderDataState {
  provider: BikeShareProvider;
  information_state: FeedCacheState;
  status_state: FeedCacheState;
  has_information: boolean;
  has_status: boolean;
  station_count: number;
  matched_count: number;
  information_only_count: number;
  status_only_count: number;
  information_updated_at_utc: string | null;
  status_updated_at_utc: string | null;
  information_cache_age_seconds: number | null;
  status_cache_age_seconds: number | null;
  information_refresh_failed: boolean;
  status_refresh_failed: boolean;
}

export interface SearchOptions {
  radius_m?: number;
  purpose?: StationPurpose;
  provider?: BikeShareProvider;
  limit?: number;
}

export interface NearbyQuery extends SearchOptions {
  latitude: number;
  longitude: number;
}

export interface NearbyResponse {
  latitude: number;
  longitude: number;
  radius_m: number;
  purpose: StationPurpose;
  limit: number;
  count: number;
  partial: boolean;
  availability_guaranteed: false;
  evaluated_at_utc: string;
  providers: ProviderDataState[];
  stations: NearbyItem[];
}

export interface CandidateResponse
  extends NearbyResponse {
  candidate_id: string;
}

export interface StationResponse {
  station: StationView;
  availability: StationAvailability;
  provider: ProviderDataState;
  evaluated_at_utc: string;
}

export interface BikeShareStatus {
  ready: boolean;
  providers: ProviderDataState[];
}

export interface ProviderList {
  providers: BikeShareProvider[];
}
```

nullは不明または欠損を意味する。

nullをfalseや0と同一視しない。

## 5. APIクライアントの実装例

配置例:

    frontend/src/api/bikeshare.ts

```typescript
import type {
  BikeShareProvider,
  BikeShareStatus,
  CandidateResponse,
  NearbyQuery,
  NearbyResponse,
  ProviderList,
  SearchOptions,
  StationResponse,
} from "../types/bikeshare";

const BASE_PATH = "/api/bikeshare";

export class BikeShareApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: unknown,
  ) {
    super(`Bikeshare API error: ${status}`);
    this.name = "BikeShareApiError";
  }
}

async function request<T>(
  path: string,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(
    `${BASE_PATH}${path}`,
    { signal },
  );

  if (!response.ok) {
    const body = await response
      .json()
      .catch(() => null);

    throw new BikeShareApiError(
      response.status,
      body?.detail ?? null,
    );
  }

  return (await response.json()) as T;
}

function createSearchParams(
  options: SearchOptions,
): URLSearchParams {
  const params = new URLSearchParams();

  if (options.radius_m !== undefined) {
    params.set(
      "radius_m",
      String(options.radius_m),
    );
  }

  if (options.purpose !== undefined) {
    params.set("purpose", options.purpose);
  }

  if (options.provider !== undefined) {
    params.set("provider", options.provider);
  }

  if (options.limit !== undefined) {
    params.set("limit", String(options.limit));
  }

  return params;
}

export function getBikeShareStatus(
  signal?: AbortSignal,
): Promise<BikeShareStatus> {
  return request("/status", signal);
}

export function getBikeShareProviders(
  signal?: AbortSignal,
): Promise<ProviderList> {
  return request("/providers", signal);
}

export function searchNearbyStations(
  query: NearbyQuery,
  signal?: AbortSignal,
): Promise<NearbyResponse> {
  const params = createSearchParams(query);

  params.set(
    "latitude",
    String(query.latitude),
  );

  params.set(
    "longitude",
    String(query.longitude),
  );

  return request(
    `/stations/nearby?${params.toString()}`,
    signal,
  );
}

export function searchCandidateStations(
  candidateId: string,
  options: SearchOptions = {},
  signal?: AbortSignal,
): Promise<CandidateResponse> {
  const params = createSearchParams(options);

  const id = encodeURIComponent(candidateId);

  return request(
    `/candidates/${id}/nearby?${params.toString()}`,
    signal,
  );
}

export function getStationDetail(
  provider: BikeShareProvider,
  stationId: string,
  signal?: AbortSignal,
): Promise<StationResponse> {
  const id = encodeURIComponent(stationId);

  return request(
    `/stations/${provider}/${id}`,
    signal,
  );
}
```

この実装例は同一オリジンのViteプロキシを前提とする。

既存APIクライアントの環境変数設定を使用する場合は、
BASE_PATHを既存構成に合わせて変更する。

TypeScriptの型アサーションは、
実行時のJSONスキーマ検証を行うものではない。

## 6. 現在地周辺の貸出ポート検索

```typescript
const result = await searchNearbyStations({
  latitude: currentLatitude,
  longitude: currentLongitude,
  radius_m: 500,
  purpose: "rent",
  limit: 20,
});
```

現在地はブラウザの位置情報APIなどから取得する。

位置情報取得にはユーザーの許可が必要である。

位置情報取得に失敗した場合は、
地図上で出発地点を選択できるようにする。

purpose=rentではrentable=trueのポートのみ返る。

## 7. 撮影候補周辺の返却ポート検索

```typescript
const result = await searchCandidateStations(
  selectedCandidateId,
  {
    radius_m: 500,
    purpose: "return",
    limit: 20,
  },
);
```

selectedCandidateIdには撮影検索APIが返した
候補地点IDを指定する。

緯度・経度を別途送信する必要はない。

撮影候補サービスが利用できない場合、
このAPIはHTTP 503を返すことがある。

候補座標が既に取得できている場合は、
座標による周辺検索を代替手段として利用できる。

## 8. 事業者の指定

```typescript
const result = await searchNearbyStations({
  latitude: currentLatitude,
  longitude: currentLongitude,
  provider: "hellocycling",
  purpose: "rent",
});
```

providerを省略すると両事業者が検索対象となる。

| Provider ID | 表示名 |
|---|---|
| hellocycling | HELLO CYCLING |
| docomo-cycle | ドコモ・バイクシェア |

貸出ポートを選択した後の返却ポート検索では、
原則として同一事業者を指定する。

```typescript
const returnStations =
  await searchCandidateStations(
    selectedCandidateId,
    {
      purpose: "return",
      provider:
        selectedRentalStation
          .station.information.provider,
    },
  );
```

事業者間の相互利用可否は未確認である。

異なる事業者のポートを自動的に
返却先として推薦しない。

同一事業者であっても、
個別の車両・ポート間の返却条件は保証しない。

## 9. 地図へのポート表示

### 9.1 マーカーの識別

Reactのkeyや地図オブジェクトの識別子には
station.station_keyを使用する。

station_idのみでは事業者間で衝突する可能性がある。

### 9.2 座標

緯度:

    item.station.information.latitude

経度:

    item.station.information.longitude

Cesiumを利用する場合の例:

```typescript
const position = Cartesian3.fromDegrees(
  item.station.information.longitude,
  item.station.information.latitude,
);
```

Cartesian3はcesiumからimportする。

GeoJSONおよびCesiumでは経度、緯度の順序に注意する。

### 9.3 GeoJSONへの変換例

```typescript
import type {
  NearbyResponse,
} from "../types/bikeshare";

export function toStationGeoJSON(
  response: NearbyResponse,
) {
  return {
    type: "FeatureCollection" as const,
    features: response.stations.map((item) => ({
      type: "Feature" as const,
      id: item.station.station_key,
      geometry: {
        type: "Point" as const,
        coordinates: [
          item.station.information.longitude,
          item.station.information.latitude,
        ],
      },
      properties: {
        station_key: item.station.station_key,
        provider:
          item.station.information.provider,
        name: item.station.information.name,
        distance_m: item.distance_m,
        freshness: item.availability.freshness,
        rentable: item.availability.rentable,
        returnable: item.availability.returnable,
      },
    })),
  };
}
```

### 9.4 マーカー表示方針

以下は推奨するUI設計例である。

| 状態 | 推奨表示 |
|---|---|
| 利用可能 | 緑色・利用可能ラベル |
| 利用不可 | 赤色・利用不可ラベル |
| 利用可否不明 | 灰色・不明ラベル |
| 情報が古い | 警告アイコン |

色だけで状態を区別せず、
アイコンまたはテキストを併用する。

事業者の公式ロゴを使用する場合は、
別途ブランド利用条件を確認する。

## 10. ポート詳細表示

表示推奨項目:

- ポート名称
- 事業者名
- 検索中心からの距離
- 貸出可能台数
- 返却可能台数
- 貸出可否
- 返却可否
- 情報の鮮度
- 個別ポート報告時刻

```typescript
const info = item.station.information;
const status = item.station.status;
const availability = item.availability;

const bikes =
  status?.num_bikes_available ?? "不明";

const docks =
  status?.num_docks_available ?? "不明";
```

nullを0に変換してはならない。

古い台数情報を表示する場合は、
過去の取得値であることを明示する。

距離は測地線距離であり、
徒歩距離や自転車の移動距離ではない。

## 11. 利用可否の表示

```typescript
export function availabilityLabel(
  value: boolean | null,
): string {
  if (value === true) {
    return "利用可能（取得情報に基づく）";
  }

  if (value === false) {
    return "利用不可";
  }

  return "利用可否不明";
}
```

利用可否はバックエンドが判定した
rentableおよびreturnableを使用する。

台数のみから利用可否を再計算しない。

利用可能と判定された場合でも、
予約や現地での利用可能性は保証されない。

## 12. データ鮮度の表示

| Freshness | 表示例 |
|---|---|
| fresh | 比較的新しい情報 |
| stale | 情報が古くなっています |
| expired | 情報の有効性を確認できません |
| unknown | 更新時刻不明 |

freshは評価時点で180秒以内の情報を意味する。

リアルタイムの状態を保証するものではない。

data_age_secondsはバックエンドでの
評価時点における経過時間である。

画面に長時間表示する場合は、
evaluated_at_utcも考慮する。

古いレスポンスを保持したまま、
利用可能と表示し続けない。

## 13. 時刻の表示

APIの時刻はUTCで返される。

日本時間の表示例:

```typescript
export function formatJapanTime(
  value: string | null,
): string {
  if (value === null) {
    return "不明";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "不明";
  }

  return new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    dateStyle: "short",
    timeStyle: "medium",
  }).format(date);
}
```

APIへ送信する時刻や内部計算用の時刻と、
画面表示用の時刻を混同しない。

## 14. 部分障害の表示

HTTP 200でもpartial=trueの場合がある。

この場合、取得できた検索結果は表示しつつ、
一部の情報を取得できていない旨を表示する。

表示例:

    一部のシェアサイクル情報を
    取得できませんでした。

partial=trueの場合に検索結果を
すべて破棄する必要はない。

providersから事業者別の状態を確認できる。

partial=falseでも個別ポートの
情報鮮度がfreshとは限らない。

## 15. 検索結果0件の処理

count=0かつpartial=false:

    指定条件に一致するポートがありません。

count=0かつpartial=true:

    一部の情報を取得できていないため、
    該当ポートの有無を確認できません。

HTTP 503:

    シェアサイクル情報を現在取得できません。

これらの状態を区別する。

## 16. エラー処理

| HTTP Status | 推奨処理 |
|---|---|
| 404 | ポートまたは候補地点の再選択 |
| 422 | 入力条件の確認 |
| 503 | 一時的な利用不能として表示 |
| その他 | 通信・サーバーエラーとして表示 |

ネットワーク切断やブラウザの通信エラーも
HTTPエラーとは別に処理する。

リクエストの中断は通常のエラー表示から除外する。

## 17. Reactとの連携例

検索条件が変更された場合は、
以前のリクエストを中断する。

```typescript
useEffect(() => {
  const controller = new AbortController();
  let active = true;

  setLoading(true);
  setError(null);
  setResult(null);

  searchNearbyStations(
    {
      latitude,
      longitude,
      radius_m: radius,
      purpose,
      provider,
      limit: 20,
    },
    controller.signal,
  )
    .then((data) => {
      if (active) {
        setResult(data);
      }
    })
    .catch((error: unknown) => {
      if (!active || controller.signal.aborted) {
        return;
      }

      setError(
        error instanceof Error
          ? error.message
          : "ポート検索に失敗しました",
      );
    })
    .finally(() => {
      if (active) {
        setLoading(false);
      }
    });

  return () => {
    active = false;
    controller.abort();
  };
}, [
  latitude,
  longitude,
  radius,
  purpose,
  provider,
]);
```

useEffectはreactからimportする。

stateの宣言およびUIコンポーネントは
既存のフロントエンド構成に合わせる。

この例は検索条件が確定した状態を前提とする。

地図移動中の座標をそのまま依存配列に渡すと、
過剰なリクエストが発生する可能性がある。

## 18. リクエスト頻度

推奨方針:

- 地図移動中は連続検索しない。
- 地図移動完了後に検索する。
- 必要に応じて300〜500ms程度のデバウンスを行う。
- 検索条件が変わらない場合は結果を再利用する。
- 更新ボタンによる手動更新を提供する。
- 障害時に短時間で連続再試行しない。

300〜500msはUI実装上の推奨値であり、
事業者が指定したアクセス制限ではない。

バックエンドにはTTLキャッシュが存在するが、
フロントエンドからの無制限なアクセスを
許容するものではない。

自動更新を導入する場合は、
データ提供元の利用条件を確認する。

## 19. 推奨画面フロー

1. 撮影候補を検索する。
2. 撮影候補を選択する。
3. 現在地周辺の貸出ポートを検索する。
4. 貸出ポートを選択する。
5. 同一事業者の返却ポートを
   撮影候補周辺から検索する。
6. 貸出・返却ポートを地図上に表示する。

現段階ではポート間の経路や
移動時間は計算しない。

将来的にB13の経路探索および
B14の到着時刻連携を組み込む。

## 20. 性能上の注意

キャッシュ利用時のHTTP API測定では、
各検索条件のP95は5ms未満であった。

ただし、初回検索時やTTL経過後には
外部GBFS通信が発生する。

公開GBFSへの接続を含む測定では、
初回検索に約2.55秒を要した。

通信環境や事業者の応答状態によって
処理時間は変動する。

初回検索中はローディング表示を行う。

詳細はbikeshare_performance.mdを参照する。

## 21. データ利用条件

データ提供元:

- 公共交通オープンデータセンター
- HELLO CYCLING
- ドコモ・バイクシェア

公開前に指定されたクレジット表記、
API利用条件および再配布条件を確認する。

現段階では正式な公開用表記は未確定である。

データ取得成功は公開承認を意味しない。

## 22. フロントエンド実装チェックリスト

- [ ] APIベースURLが既存設定と一致している
- [ ] 現在地周辺の貸出ポートを検索できる
- [ ] 撮影候補周辺の返却ポートを検索できる
- [ ] 事業者による絞り込みができる
- [ ] station_keyを識別子に使用している
- [ ] 地図座標の緯度・経度順序が正しい
- [ ] 貸出・返却可否のnullを区別している
- [ ] 台数のnullを0に変換していない
- [ ] データ鮮度を表示している
- [ ] 古い検索結果を利用可能と断定していない
- [ ] partial=trueを処理できる
- [ ] 検索結果0件とHTTP 503を区別している
- [ ] 通信中のローディング表示がある
- [ ] 古いリクエストを中断できる
- [ ] 過剰な連続リクエストを防止している
- [ ] 利用可能性を保証する表現を使用していない
- [ ] 異なる事業者間の返却を自動推薦していない
- [ ] 測地線距離と道路距離を区別している
- [ ] 公開前にデータ利用条件を確認している

## 23. 関連資料

- bikeshare_api.md
- bikeshare_architecture.md
- bikeshare_data_sources.md
- bikeshare_performance.md
- backend_runtime.md

## 24. ドキュメント検証結果

検証日: 2026-12-30
バックエンド実装基準: 396319f

| 検証項目 | 結果 |
|---|---|
| OpenAPIエンドポイント | 5件一致 |
| Enum定義 | 4件一致 |
| レスポンス型定義 | 11件一致 |
| TypeScript strictコンパイル | 成功 |
| Markdown相対ファイルリンク | 19件正常 |

OpenAPIスキーマとTypeScript型定義について、
フィールド名、型、nullable、optional、
配列、Enum、継承関係を照合した。

TypeScriptの型定義とAPIクライアントを
一時ディレクトリに抽出し、
既存のTypeScriptコンパイラで検証した。

コンパイル条件:

- strict
- noEmit
- target: ES2022
- module: ESNext
- moduleResolution: bundler
- lib: ES2022, DOM

フロントエンドの実装ファイルは変更していない。

ReactおよびCesiumの画面組み込み例、
実際の画面表示、ブラウザでの動作確認は
フロントエンド実装時に別途検証する。

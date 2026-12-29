# PhotoCycle — PLATEAUフロントエンド導入ガイド

## 1. 概要

PhotoCycleでは、国土交通省 Project PLATEAUが提供する
3D都市モデルをCesiumJSで表示する。

フロントエンドの3D表示用データと、バックエンドの
天体可視性判定用データは独立して管理する。

フロントエンドでは公開3D Tiles配信URLを利用するため、
大容量のCityGMLや解析用NPZファイルをダウンロードする
必要はない。

## 2. 使用技術

| 項目 | 内容 |
|---|---|
| フロントエンド | React / TypeScript / Vite |
| 3D描画 | CesiumJS 1.148.1 |
| 3Dデータ形式 | 3D Tiles 1.0 / B3DM |
| データセット | PLATEAU 横浜市2024年度 |
| 対象区域 | 横浜市西区・中区 |
| 標準表示 | LOD1 |
| 詳細表示 | LOD2（実験的機能） |

## 3. ファイル構成

    frontend/
    ├── package.json
    ├── package-lock.json
    ├── plateau-test.html
    ├── scripts/
    │   └── setup-cesium.mjs
    ├── public/
    │   └── cesium/             # 自動生成・Git管理対象外
    └── src/
        ├── config/
        │   └── plateau.ts
        └── dev/
            └── plateau-test.ts

### setup-cesium.mjs

CesiumJSの実行に必要な以下の静的リソースを、
node_modulesからpublic/cesiumへコピーする。

- Workers
- Assets
- Widgets
- ThirdParty

npm ciのpostinstallおよびnpm run buildのprebuildで
自動実行される。

### plateau.ts

PLATEAUの区域情報、LOD、配信URL、描画設定などを
一元管理する共通設定ファイル。

### plateau-test.html / plateau-test.ts

PLATEAUの読み込み、LOD切り替え、タイルセットの
破棄処理、メモリ使用量などを確認する開発用ページ。

本番アプリの画面とは独立している。

## 4. 環境構築

PhotoCycleのルートディレクトリから実行する。

```bash
cd frontend
npm ci
```

CesiumJSの静的リソースが自動生成される。

```bash
ls -lh public/cesium
```

Workers、Assets、Widgets、ThirdPartyの
4ディレクトリが存在することを確認する。

手動で再生成する場合は以下を実行する。

```bash
npm run setup:cesium
```

## 5. 3D描画の動作確認

```bash
npm run dev
```

GitHub CodespacesのPORTSから5173番ポートを
ブラウザで開く。

表示されたURLの末尾に以下を追加する。

    /plateau-test.html

西区・中区のLOD1が表示され、
両区域のステータスがReadyになることを確認する。

この検証ページではバックエンドの起動、
Mapboxトークン、Cesium ionトークンは不要である。

## 6. 診断方法

ブラウザの開発者ツール（F12）を開き、
Consoleで以下を実行する。

```javascript
photoCycleDiagnostic()
```

初期LOD1表示時の主な確認項目：

| 項目 | 期待値 |
|---|---|
| currentLod | 1 |
| initializedTilesets | 2 |
| initializationFailures | 0 |
| activeTilesets | 2 |
| totalFailedTiles | 0 |
| allTilesLoaded | true |

allTilesLoadedは現在の視点に依存するため、
カメラ移動中や読み込み中はfalseになる場合がある。

## 7. 共通設定の利用方法

本番用Reactコンポーネントでは、
src/config/plateau.tsの設定を利用する。

```typescript
import {
  DEFAULT_LOD,
  TILESET_CONFIGS,
  TILESET_OPTIONS,
} from "../config/plateau";
```

CesiumJSの静的リソースのベースURLは、
Viewerの生成前に設定する。

```typescript
Object.assign(window, {
  CESIUM_BASE_URL: "/cesium/",
});
```

CesiumJSのモジュール評価より前に設定する必要がある
構成では、index.htmlの先行スクリプトなどを利用する。

タイルセットの生成例：

```typescript
import { Cesium3DTileset } from "cesium";

const results = await Promise.allSettled(
  TILESET_CONFIGS.map((config) =>
    Cesium3DTileset.fromUrl(
      config.urls[DEFAULT_LOD],
      { ...TILESET_OPTIONS },
    ),
  ),
);
```

生成に成功したタイルセットをViewerの
scene.primitivesへ追加する。

このコードは読み込み処理の例であり、
完成したReactコンポーネントではない。

本番実装では以下を考慮すること。

- Viewerの生成と破棄
- 非同期読み込み中のアンマウント
- 部分的な読み込み失敗時の後処理
- React StrictModeへの対応
- LOD切り替え時の旧タイルセットの破棄
- ローディング状態とエラー表示
- 出典情報の表示

## 8. 描画設定

| 設定 | 値 |
|---|---|
| DEFAULT_LOD | 1 |
| DETAIL_LOD | 2 |
| maximumScreenSpaceError | 32 |
| cacheBytes | 256 MiB / 区域 |
| maximumCacheOverflowBytes | 128 MiB / 区域 |
| requestRenderMode | true |
| CESIUM_BASE_URL | /cesium/ |

LOD1を標準表示とする。

LOD2は詳細な建築物形状やテクスチャを表示できるが、
整備対象の建築物に限定される場合がある。

LOD1とLOD2を無条件に重ねて表示しないこと。

## 9. 検証結果

2026年12月26日のCodespaces環境での検証結果。

| 項目 | 初期LOD1 | LOD2 | LOD1切り戻し |
|---|---:|---:|---:|
| 稼働タイルセット数 | 2 | 2 | 2 |
| 累計生成数 | 2 | 4 | 6 |
| 累計破棄数 | 0 | 2 | 4 |
| 読み込み失敗数 | 0 | 0 | 0 |
| 推定タイルメモリ | 18.17 MiB | 1214.83 MiB | 15.58 MiB |
| 両区域の初期読み込み完了時間 | 3.39秒 | 16.19秒 | 1.26秒 |
| allTilesLoaded | true | false | true |

LOD2では西区の読み込み完了条件が未達となった。

推定タイルメモリはブラウザ全体のメモリ使用量ではない。
また、キャッシュ設定は厳密なメモリ上限ではない。

読み込み時間はネットワーク、ブラウザキャッシュ、
カメラ位置などによって変動する。

LOD2の性能最適化と長時間のメモリ安定性検証は
今後の課題とする。

## 10. バックエンドとの関係

フロントエンド：

- 公開3D Tilesをストリーミングする。
- ユーザーに建築物の3D形状を表示する。
- 標準表示はLOD1とする。

バックエンド：

- CityGMLを解析用メッシュに変換する。
- LOD1・LOD2のハイブリッドメッシュを使用する。
- レイキャスティングによる天体可視性判定を行う。

フロントエンドのLODを変更しても、
バックエンドの可視性判定用メッシュは変更されない。

両者の建築物の整備範囲や高さ基準の整合性については、
本番統合時に別途確認する。

## 11. ビルドと品質確認

```bash
npx tsc -b
npm run lint
npm run build
```

本番ビルド時にはCesiumJSの静的リソースも
dist/cesiumへコピーされる。

plateau-test.htmlは開発用ページであり、
現在のVite本番ビルドのエントリーポイントには
含まれていない。

既存ReactページのLint警告4件と、
JavaScriptチャンクサイズの警告は別途対応する。

## 12. トラブルシューティング

### CesiumJSの静的リソースが見つからない

```bash
npm run setup:cesium
```

CESIUM_BASE_URLの設定とpublic/cesiumの存在を確認する。

### Port 5173 is already in use

既存の開発サーバーを使用するか、
起動元のターミナルでCtrl+Cを押して停止する。

### LOD2の描画が重い

LOD1へ切り戻す。

現時点ではLOD2を標準表示として使用しない。

### 建築物が表示されない

- ネットワーク接続を確認する。
- ブラウザのConsoleとNetworkを確認する。
- plateau.tsの配信URLを確認する。
- カメラ位置が対象区域にあるか確認する。

## 13. 出典・利用上の注意

出典：国土交通省 Project PLATEAU

- https://www.mlit.go.jp/plateau/
- https://plateauview.mlit.go.jp/

現在の配信URLは、PLATEAU VIEWが利用する
公開3D TilesのURLを確認して採用したものである。

外部アプリからの継続利用条件、配信URLの永続性、
アクセス制限については未確認である。

外部公開前に利用条件と適切な出典表記を確認する。

## 14. 今後の課題

- 本番Reactコンポーネントへの統合
- スマートフォンでの性能検証
- LOD2のメモリ負荷の削減
- 地形・背景地図との統合
- 撮影地点とカメラ高さの整合
- バックエンドの可視性判定結果との統合
- 公開配信URLの外部利用条件の確認
- 対象区域の拡張
## 15. 独立Worktreeでの再現性検証

2026年12月26日、mainを基点とした独立Worktreeで
フロントエンド環境の再構築を検証した。

### 検証環境

| 項目 | 内容 |
|---|---|
| Node.js | 24.24.0 |
| npm | 11.21.3 |
| CesiumJS | 1.148.1 |
| Vite | 8.4.5 |
| 開発環境 | GitHub Codespaces |
| 検証ブランチ | feature/plateau-frontend |
| 検証ポート | 5174 |

### 環境構築・ビルド結果

| 項目 | 結果 |
|---|---|
| npm ci | 成功（17秒） |
| 静的リソースの自動生成 | 成功（0.25秒） |
| 静的リソースの整合性 | 4ディレクトリすべて一致 |
| TypeScript型チェック | 成功 |
| Lint | 0エラー・既存4警告 |
| 本番ビルド | 成功（Vite処理1.68秒） |
| dist内の静的リソース | 4ディレクトリすべて一致 |
| package-lock.json | 変更なし |
| npm audit | 検出脆弱性0件 |

### LOD1切り戻し時のブラウザ検証結果

| 項目 | 西区 | 中区 |
|---|---:|---:|
| 推定タイルメモリ | 9.12 MiB | 3.04 MiB |
| タイル読み込みイベント数 | 31 | 76 |
| 初期読み込み時間 | 1.628秒 | 1.632秒 |
| 読み込み失敗数 | 0 | 0 |
| tilesLoaded | true | true |

全体の診断結果：

- 推定タイルメモリ：12.16 MiB
- LOD切り替え回数：2回
- 累計タイルセット生成数：6
- 累計タイルセット破棄数：4
- 稼働タイルセット数：2
- 初期化失敗数：0
- allTilesLoaded：true

LOD1への切り戻し後に正常な描画状態へ復帰する
ことを確認した。

独立WorktreeでのLOD2表示中の詳細な性能測定値は
未取得である。

また、同一Codespaces内での検証であるため、
別端末・別Codespacesでの再現性については
共同開発者の環境で確認する必要がある。

## 16. CesiumJSの本番統合時の補足

CESIUM_BASE_URLはCesiumJSのモジュール読み込み前に
設定する方式を推奨する。

index.htmlのモジュールスクリプトより前に、
以下のスクリプトを配置する。

```html
<script>
  window.CESIUM_BASE_URL = "/cesium/";
</script>
```

CesiumJSのWidgets用CSSも読み込む必要がある。

```typescript
import "cesium/Build/Cesium/Widgets/widgets.css";
```

なお、現在の検証ページは開発専用であり、
本番Reactコンポーネントへの統合は未実施である。

タイルセットの初期化完了と、現在の視点における
タイル読み込み完了は区別して扱うこと。

LOD切り替え時の自動復旧は初期化失敗を対象としており、
個別タイルの読み込み失敗に対する自動復旧は未実装である。

## 17. LOD2軽量化の試験結果

開発用 `plateau-test.html` の LOD2 に限り、SSE 128、キャッシュ目標 64 MiB/区、オーバーフロー 32 MiB/区、動的SSE有効、飛行先プリロード無効を試行した。本番の標準表示は LOD1 のまま。

Chromeの半幅ウィンドウで初期視点から切り替え、途中で少し視点を移した1回の試験では、中区は16.20秒で Ready、西区は約30秒後も Loading（12 tiles、失敗0）だった。ランドマークの細部は見えたが、空白や未描画も残った。

同試験中のChromeタスクマネージャーでは対象タブが約703,000 KBに達した。これはタブのプロセス値で、GPU等を含む総メモリではない。設定値はキャッシュ目標であり、プロセス全体の厳密な上限ではない。単一環境の観測で、LOD1とのメモリ比較や本番視点・他端末での安定性は未検証。

現段階では本番へのLOD2導入は見送り、対象建物の部分配信やデータ自体の軽量化を検討する。

# PLATEAU データ取得・前処理手順

## 1. 概要

PhotoCycleでは、Project PLATEAUが提供する3D都市モデルを利用し、太陽や月などの天体が建築物によって遮蔽されるかを判定する。

CityGML形式の建築物データを解析し、レイキャスティングに適した三角形メッシュへ変換する。

## 2. 使用データ

| 項目 | 内容 |
|---|---|
| データ提供元 | 国土交通省 Project PLATEAU |
| 対象地域 | 神奈川県横浜市・みなとみらい周辺 |
| データ年度 | 2024年度 |
| データ形式 | CityGML |
| 標準製品仕様 | Version 4 |
| 使用LOD | LOD1・LOD2 |
| 対象メッシュ数 | 20 |
| 取得メッシュ数 | 19 |
| 欠落メッシュ | 53391552 |

データ取得元：

https://www.geospatial.jp/ckan/dataset/plateau-14100-yokohama-shi-2024

## 3. 実行環境

- GitHub Codespaces
- Python 3.12
- NumPy
- Shapely
- PyProj
- Mapbox Earcut
- Trimesh
- Embreex

Pythonライブラリは `backend/requirements.txt` で管理する。

以下のコマンドはPhotoCycleのルートディレクトリで実行する。

## 4. データ取得・前処理

### 4.1 データのダウンロード

```bash
backend/.venv/bin/python -u preprocessing/plateau/download.py
```

既存のZIPファイルが正常な場合は、ダウンロードを省略する。

### 4.2 ZIPファイルの整合性検証

```bash
backend/.venv/bin/python -u preprocessing/plateau/verify_archive.py
```

期待するファイルサイズ：

2777093929 bytes

期待するMD5：

2c99b5e91db110c36a65160a9b12735a

### 4.3 建築物データの抽出

```bash
backend/.venv/bin/python -u preprocessing/plateau/extract.py
```

対象地域の19メッシュを抽出する。

### 4.4 全メッシュの前処理

```bash
backend/.venv/bin/python -u preprocessing/plateau/build_all.py --all
```

以下の処理を実施する。

- CityGMLの解析
- LOD1・LOD2の建築物形状の取得
- LOD2の形状検証
- BuildingPartの構成検証
- 平面直角座標系への変換
- 三角形分割
- LOD1・LOD2の統合

### 4.5 全メッシュの整合性検証

```bash
backend/.venv/bin/python -u preprocessing/plateau/validate_all_meshes.py
```

建築物ID、頂点、三角形、LOD情報、座標系などの整合性を確認する。

### 4.6 広域モデルの生成

```bash
backend/.venv/bin/python -u preprocessing/plateau/merge_all_meshes.py
```

生成ファイル：

`data/processed/buildings/yokohama_hybrid_mesh.npz`

### 4.7 レイキャスティングの検証

```bash
backend/.venv/bin/python -u preprocessing/plateau/test_region_raycast.py
```

建築物との交差判定、交差距離、処理速度、メモリ使用量を検証する。

## 5. 座標系

| 項目 | 設定 |
|---|---|
| 元データの座標系 | EPSG:6697 |
| 水平座標変換元 | EPSG:6668 |
| 水平座標変換先 | EPSG:6677 |
| 原点緯度 | 35.455 |
| 原点経度 | 139.635 |
| 原点高さ | 0.0 m |
| 座標順序 | East, North, Up |
| 座標単位 | m |

全メッシュで共通の原点を使用することで、広域モデルへの統合を可能にする。

高さは元データの値を保持する。

## 6. LOD統合方式

建築物単位でLOD2を優先する。

LOD2が存在しない場合や、形状・BuildingPartの検証に失敗した場合はLOD1を使用する。

同一建築物についてLOD1とLOD2を重複して配置しない。

## 7. 広域モデルの可視化（任意）

### 7.1 可視化環境のセットアップ

```bash
bash preprocessing/plateau/setup_visualization.sh
```

### 7.2 静止画の生成

```bash
VTK_DEFAULT_OPENGL_WINDOW=vtkOSOpenGLRenderWindow \
LIBGL_ALWAYS_SOFTWARE=1 \
backend/.venv/bin/python -u preprocessing/plateau/render_region.py
```

生成ファイル：

- `data/visualization/plateau/yokohama_region_overview.png`
- `data/visualization/plateau/yokohama_region_top.png`

## 8. データ管理

元データ、加工済みデータ、可視化データ、キャッシュはGitHubにアップロードしない。

前処理コード、設定ファイル、メタデータ、ドキュメントをGitで管理する。

## 9. 制約事項

- 欠落メッシュ53391552の詳細な理由は未確認である。
- 現時点では建築物のみを対象とし、地形や樹木による遮蔽は考慮しない。
- 真北と平面直角座標系の北方向の補正は、バックエンドのVisibility Engineにおいて実装済みである。詳細はvisibility_engine.mdを参照する。
- 対象地域外の建築物による遮蔽は判定できない。
- 実際の撮影地点における天体の可視性については、今後検証する。

## 10. 出典

国土交通省 Project PLATEAU「3D都市モデル（Project PLATEAU）横浜市（2024年度）」を使用し、PhotoCycle向けに加工した。
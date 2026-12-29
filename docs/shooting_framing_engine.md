# PhotoCycle — Shooting Framing Engine

## 1. 概要

高精度フレーミングエンジンは、
観測点、ランドマークの三角形メッシュ、
天体の位置および視直径を入力として、
両方の対象を画像内に収容するカメラ方向と画角を求める。

主な出力:

- 最適化されたカメラ方位角
- 最適化されたカメラ仰角
- 最小水平画角・垂直画角
- 推奨水平画角・垂直画角
- 画像内のランドマーク境界矩形
- 画像内の天体境界矩形
- 最適化前後の詳細構図スコア
- 幾何学的な収容の検証結果

## 2. 実装構成

### 2.1 投影・幾何処理

backend/src/algorithm/composition/

- camera_projection.py
- camera_framing.py
- celestial_projection.py
- celestial_projection_bounds.py
- landmark_projection_bounds.py
- landmark_silhouette.py
- triangle_clipping.py
- projection_integrity.py
- prepared_landmark_geometry.py
- framed_composition.py
- framing_verification.py

### 2.2 最適化

backend/src/algorithm/optimization/

- framing_objective.py
- framing_optimizer.py
- prepared_framing_geometry.py

### 2.3 API統合

backend/src/service/shooting_framing_service.py

backend/src/service/shooting_search_service.py

## 3. 入力

- 観測点のローカル3次元座標
- ランドマークの三角形メッシュ
- 天体のグリッド方位角
- 天体高度
- 天体視直径
- 画像アスペクト比
- 余白係数

デフォルト:

- アスペクト比: 4/3
- 余白係数: 0.10
- 最適化手法: Nelder-Mead

## 4. カメラ座標系

ローカル座標を東・北・上の順序とする。

カメラのグリッド方位角をA、
カメラ仰角をHとする。

以下の三つの基底ベクトルを定義する。

右方向:

$$
\mathbf{r}=
(\cos A,-\sin A,0)
$$

上方向:

$$
\mathbf{u}=
(-\sin H\sin A,-\sin H\cos A,\cos H)
$$

前方向:

$$
\mathbf{f}=
(\cos H\sin A,\cos H\cos A,\sin H)
$$

三角関数の評価にはラジアンを使用する。

観測点をO、対象点をPとする。

$$
\mathbf{v}=P-O
$$

カメラ座標は以下の内積によって得る。

$$
X=\mathbf{v}\cdot\mathbf{r}
$$

$$
Y=\mathbf{v}\cdot\mathbf{u}
$$

$$
Z=\mathbf{v}\cdot\mathbf{f}
$$

## 5. 透視投影

カメラ前方にある点について、
正規化された透視投影座標を求める。

$$
x=\frac{X}{Z}
$$

$$
y=\frac{Y}{Z}
$$

カメラ前方の有効な投影領域を考慮し、
三角形メッシュのクリッピングおよび投影整合性を検証する。

近接面によるクリッピングが発生し、
完全な収容を検証できない場合は、
検証済みフレーミングとして扱わない。

## 6. 投影境界

ランドマークの投影境界を

$$
B_l=(x_{l,\min},y_{l,\min},x_{l,\max},y_{l,\max})
$$

天体の投影境界を

$$
B_c=(x_{c,\min},y_{c,\min},x_{c,\max},y_{c,\max})
$$

とする。

両対象を含む結合境界は、
各軸の最小値および最大値から求める。

$$
B=(x_{\min},y_{\min},x_{\max},y_{\max})
$$

天体については視直径に基づく角度領域を考慮する。

## 7. 最小画角

画像アスペクト比をaとする。

$$
a=\frac{\mathrm{width}}{\mathrm{height}}
$$

カメラの光軸を中心とした対称なフレームを使用する。

必要な最小垂直半幅をvとすると、

$$
v=\max\left(
|y_{\min}|,
|y_{\max}|,
\frac{|x_{\min}|}{a},
\frac{|x_{\max}|}{a}
\right)
$$

最小水平半幅hは

$$
h=av
$$

となる。

最小水平画角:

$$
F_{h,\min}=2\arctan(h)
$$

最小垂直画角:

$$
F_{v,\min}=2\arctan(v)
$$

APIではラジアンから度へ変換した全画角を返す。

実装では浮動小数点誤差による境界逸脱を防ぐための
補正も行う。

## 8. 推奨画角

余白係数をmとする。

$$
h_{\mathrm{rec}}=h(1+m)
$$

$$
v_{\mathrm{rec}}=v(1+m)
$$

推奨水平画角:

$$
F_{h,\mathrm{rec}}=2\arctan(h_{\mathrm{rec}})
$$

推奨垂直画角:

$$
F_{v,\mathrm{rec}}=2\arctan(v_{\mathrm{rec}})
$$

余白係数0.10は、画角を直接10%増加させる意味ではない。

透視投影面の半幅・半高を10%増加させる。

## 9. カメラ方向の最適化

### 9.1 目的関数

カメラ方位角Aおよび仰角Hを最適化変数とする。

目的関数は対象全体を収容するために必要な
最小垂直半幅である。

$$
J(A,H)=v_{\min}(A,H)
$$

最適化問題:

$$
\min_{A,H}J(A,H)
$$

アスペクト比が固定されているため、
最小垂直半幅の縮小は必要画角の縮小に対応する。

### 9.2 最適化設定

| 項目 | デフォルト |
|---|---|
| 手法 | Nelder-Mead |
| 最大反復回数 | 500 |
| 角度許容誤差 | 1e-7 |
| 目的関数許容誤差 | 1e-10 |

内部アルゴリズムはPowell法にも対応する。

現在の撮影APIから最適化手法や最大反復回数を
指定することはできない。

複数の初期候補を考慮して最適化を実行する。

### 9.3 改善率

最適化前の目的関数をJ0、
最適化後をJ1とする。

$$
I=1-\frac{J_1}{J_0}
$$

APIのimprovement_fractionはこの改善率である。

構図スコアの改善率ではない。

### 9.4 最適性

本処理は数値最適化である。

大域的最適解であることは保証しない。

global_optimum_verifiedはfalseとなる。

## 10. 画像内の正規化座標

推奨画角に対応する投影半幅を
h_rec、v_recとする。

投影座標(x,y)を画像内座標(u,v)へ変換する。

$$
u=\frac{1}{2}+\frac{x}{2h_{\mathrm{rec}}}
$$

$$
v=\frac{1}{2}-\frac{y}{2v_{\mathrm{rec}}}
$$

画像座標は左上原点とする。

- 左上: (0,0)
- 右下: (1,1)

x方向は右向き、y方向は下向きに増加する。

ランドマークと天体の境界矩形を、
min_x、min_y、max_x、max_yとして返す。

画像サイズをWピクセル、Hピクセルとすると、
フロントエンドでの表示座標は

$$
x_{\mathrm{pixel}}=uW
$$

$$
y_{\mathrm{pixel}}=vH
$$

となる。

## 11. 真北方位角への変換

内部最適化ではグリッド方位角を使用する。

子午線収差をgammaとすると、
APIで返す真北方位角は

$$
A_{\mathrm{true}}
=(A_{\mathrm{grid}}+\gamma)\bmod360
$$

である。

フロントエンドでは利用する3D地図エンジンの
方位角規約と整合させる必要がある。

## 12. 詳細構図の再評価

最適化前のカメラ方向について、
詳細投影幾何による構図評価を行う。

最適化後のカメラ方向でランドマークと天体を再投影し、
同じ詳細構図評価方式を適用する。

以下を返す。

- ranking_score
- framed_score
- score_difference
- composition_type_changed

$$
\Delta S=S_{\mathrm{framed}}-S_{\mathrm{ranking}}
$$

目的関数は必要画角であるため、
詳細構図スコアが低下する場合もある。

詳細構図スコアの増加は、
フレーミング成功の必須条件ではない。

## 13. 幾何学的検証

最適化後の結果について、独立した検証を実施する。

主な検証対象:

- 観測点の整合性
- 入力三角形の整合性
- 投影三角形の整合性
- 近接面クリッピング
- 投影輪郭の構造
- ランドマークの収容
- 天体の収容
- 解析的境界と投影境界の整合性

検証に成功した場合のみ、
framing_verified=trueを返す。

framing_verifiedは画像内への幾何学的な収容を意味する。

現実の撮影成功、遮蔽の不存在、
大域的最適解を保証するものではない。

## 14. API統合方式

高精度フレーミングはオプション機能である。

include_framingのデフォルトはfalseである。

検索APIでは、通常のランキング確定後に
上位結果に対してフレーミングを実行する。

framing_limit:

- デフォルト: 3
- 最小: 1
- 最大: 5

フレーミングによる再ランキングは実施しない。

個別評価APIでは指定された1組の
撮影候補地点とランドマークを処理する。

## 15. エラー処理

想定された幾何学的な失敗や検証失敗は、
フレーミング利用不可として処理する。

主な理由:

- geometry_unavailable
- framing_unavailable
- framing_verification_failed

通常の撮影評価結果は維持する。

想定外の例外まで無条件に成功レスポンスへ
変換するものではない。

## 16. 実測例

対象: 横浜赤レンガ倉庫1号館

日時: 2026-12-29 16:00 JST

| 項目 | 値 |
|---|---:|
| アスペクト比 | 4/3 |
| 余白係数 | 0.10 |
| 最適化後真北方位角 | 185.658185度 |
| 最適化後仰角 | 1.825810度 |
| 最小水平画角 | 101.406927度 |
| 最小垂直画角 | 85.006403度 |
| 推奨水平画角 | 106.702204度 |
| 推奨垂直画角 | 90.460935度 |
| 最適化前詳細構図スコア | 0.244927806 |
| 最適化後詳細構図スコア | 0.399458811 |
| 目的関数改善率 | 0.460110814 |
| 目的関数評価回数 | 669 |

幾何学的な収容検証に成功した。

## 17. 性能

外部気象API無効、ウォームアップ済み、
各条件5回の計測結果。

| 処理 | 平均フレーミング時間 |
|---|---:|
| 検索上位1件 | 209.883ms |
| 検索上位3件 | 1105.091ms |
| 検索上位5件 | 2008.556ms |
| 個別評価1件 | 221.263ms |

個別評価API全体の平均応答時間は234.324msであった。

検索時のフレーミング時間は追加処理全体、
個別評価時のフレーミング時間は
アルゴリズム内部の計測値である。

処理時間は対象メッシュや最適化条件に依存する。

## 18. テスト

以下のテストを実施した。

- test_camera_framing.py
- test_framed_composition.py
- test_framing_optimizer.py
- test_framing_verification.py
- test_shooting_framing_service.py
- test_shooting_framing_api.py

既存アルゴリズムの回帰テスト450件、
専用サービス12件、APIテスト26件が成功した。

検証対象:

- 画角の整合性
- アスペクト比
- 画像内境界矩形
- 真北方位角への変換
- JSONシリアライズ
- フレーミング失敗時の処理
- 検索順位と総合スコアの不変性
- API入力値検証
- 既存APIとの後方互換性

## 19. 制約と今後の課題

- 投影境界矩形は詳細な輪郭形状ではない。
- 周辺建物による詳細遮蔽形状はAPIで返さない。
- 地形遮蔽は未評価である。
- 大域的最適解は保証しない。
- カメラのロール角は最適化対象に含まない。
- レンズ歪みは考慮しない。
- センサーサイズに応じた推奨焦点距離は未実装である。
- 実際のカメラによる撮影結果との一致は未検証である。

## 20. 関連ドキュメント

- shooting_search_api.md
- shooting_composition_engine.md
- celestial_visibility_api.md
- backend_runtime.md

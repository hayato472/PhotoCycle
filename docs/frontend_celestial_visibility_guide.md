# フロントエンド担当向け：天体可視率・遮蔽マスク

更新日: 2026-12-30。対象は PR #15 で main に統合したバックエンドの天体可視率と詳細マスクです。
既存 UI の `frontend/src/components/CelestialVisibility.tsx` は `/check` を呼び、モック地点の参考値を表示します。`/mask` の表示連携は未実装です。

## 準備と参照先
詳細仕様は [celestial_visibility_api.md](celestial_visibility_api.md)、環境準備は [developer_setup.md](developer_setup.md)、作業状態は [photocycle_handover_2026-12-30.md](photocycle_handover_2026-12-30.md) を参照してください。型の正本は `/openapi.json` と `backend/src/dto/celestial_visibility_dto.py` です。
`frontend/vite.config.ts` は開発時 5173 番で起動し、相対パス `/api` を `http://127.0.0.1:8000` にプロキシします。バックエンドと必要データを準備・起動後、`GET /api/celestial-visibility/status` とバックエンドの `/docs` を確認してください。フロントエンドは `cd frontend` の後 `npm run dev` で起動します。

## マスクのリクエスト
`POST /api/celestial-visibility/mask` に JSON を送ります。緯度・経度、観測点の `height_m`、`height_reference`、`body`、タイムゾーン付き `datetime_value` が必要です。
`height_m` は地上高ではなく絶対標高または楕円体高です。地面の高さに観測者の地上高を足し、基準を揃えてください。
`height_reference` は `orthometric` または `ellipsoid`、`body` は `sun` または `moon`。`resolution` は整数 16・32・64・128（省略時 64）です。
`building_model` の既定は `plateau`。`plateau_with_synthetic_landmarks` は検証用であり、合成建物を実景として扱わないでください。
例（仕様確認用で、実測の正解値を保証する例ではありません）:
`{"latitude":35.4549,"longitude":139.6314,"height_m":400.0,"height_reference":"orthometric","body":"sun","datetime_value":"2027-01-01T12:00:00+09:00","resolution":64}`

## レスポンスの読み方
`mask` は `resolution` 行×列の整数配列です。`coordinate_system` は `equal_solid_angle_disk_top_left`、行は上から下へ進みます。円盤外のセルも配列に含まれます。
`mask_legend` の値: 0=円盤外、1=対象モデルで遮蔽なし、2=対象モデルで遮蔽、3=地平線下、4=不明。不明を可視に含めず、色だけでなく凡例や文言でも区別してください。
`sample_count` は円盤内、`outside_count` は円盤外のセル数。各 `*_count` はセル数、各 `*_fraction` は円盤内セルを分母にした立体角比の近似です。
`visible_fraction` は撮影成功率ではありません。`approximate=true` で、既定では地形・天気は評価されず、建物の遮蔽なしでも実際の可視性は保証されません。写真・観測による独立検証は未了です。
マスクは等立体角の天体円盤で、カメラ画像そのものではありません。写真や地図への重ね合わせは投影・向きの変換と検証が必要です。未検証のまま位置を断定しないでください。

## フロントエンドへの作業案
既存の `CelestialVisibility.tsx` の高さ取得、日時・天体選択、`AbortController` を参考に、同じ観測条件で `/mask` を要求する表示を追加します。条件変更時は古い要求を中止し、遅れて届いた結果を新しい条件に混ぜないでください。
読み込み・成功・エラーを分け、HTTP 422 は入力修正、503 は必要サービス利用不可として案内します。通信失敗も可視率 0% にしないでください。`inside_coverage` と `unknown_fraction` も結果と一緒に表示します。
`/check` と `/mask` はサンプリング方式が異なるため、比率の完全一致を UI の条件にしないでください。低解像度は粗く、解像度を上げるとデータ量・処理量が増えます。

## 受け入れ確認の例
モック応答で 0〜4 をすべて含む非対称マスクを描き、行の上下・凡例・不明の区別を確認します。16・32・64・128 のいずれでも行数と各行の列数が `resolution` になることを確認します。
`sample_count + outside_count == resolution²`、可視・遮蔽・地平線下・不明の各 count の和が `sample_count` になることを確認します。fraction の和は丸め誤差を許容します。
422・503・通信失敗、対象範囲外、不明を含む応答、条件変更中の遅延応答もテストします。小画面とキーボード操作、凡例の読み上げも確認してください。
フロントエンド実装後は `frontend` で `npm run lint` と `npm run build` を実行し、上記の画面・モック応答の確認も行ってください。このガイド作成時点では `/mask` UI は未実装です。


## 地形を含める場合（任意）

詳細マスク、撮影検索、個別評価で `include_terrain: true` を指定できる。既定は false。地形有効時の 2 は建物または地形による遮蔽を表す。地形の判定範囲は水平距離 1 km までで、標高の欠損などにより 4（不明）が増えることがある。可視率と不明率を併記し、不明を遮蔽と断定しない。DEM 未準備時は 503。詳細は [API 仕様](celestial_visibility_api.md) を参照。

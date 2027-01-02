# 本人限定の動作確認

既存のAPIを先に登録し、Reactのビルド結果を同一オリジンで配信する。
専用エントリポイントは src.owner_app:app。認証はアプリ外のCloud RunとIAPで行う。
本番用Dockerfileには変更を加えない。

1. backend で python -m pytest -q tests/test_owner_web.py を実行する。
2. 追加ファイルをコミットし、ルートで bash deploy/owner/prepare.sh を実行する。
   HEADの追跡済みファイルだけを一時ディレクトリに展開する。
   未追跡のplan.htmlと実行時データは含めない。フロントの公開資産や
   ソース内のキーは自動検出できないため送信前に内容を確認する。
3. 検証用イメージは実データなし。/api/health は200、/api/ready は503を想定。
   検証サービスの起動確認には /api/health を使う。撮影計画の検証には使用しない。
4. 別名のサービス photocycle-owner-smoke をIAM認証必須で作成し、未認証アクセスを許可しない。
   実行IDはphotocycle-runtime。最小0、最大1、同時1。専用バケットと東京リージョンを明示する。
5. 組織なしの場合はCloud Runのセキュリティ画面からIAPを設定する。
   外部向け同意画面とOAuthクライアントを設定し、テストユーザーと
   IAP-secured Web App Userを自分だけに限定する。IAPサービスエージェントに
   Cloud Run Invokerを許可。継承された権限や他の許可、公開設定も確認する。
6. 本人のブラウザで / と /api/health を確認する。未ログイン時と別アカウントでは
   UI・API・静的資産の本文が取得できないことを確認する。外部地図や天気等の
   取得先にはIAPが適用されない。実データの組み込みは別途利用条件を確認する。

https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run

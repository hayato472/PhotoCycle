import { useEffect, useState } from "react";
import { generateScoredPlans } from "../utils/scoredItinerary";

import {
  useLocation,
  useNavigate,
} from "react-router-dom";
import "../styles/CalculatingPage.css";

// 新規検索時の計算項目

const searchStages = [
  { id: "route", icon: "1", title: "プランを選ぶ", description: "所要時間と撮影地点を比べます" },
  { id: "preview", icon: "2", title: "3Dで景色を見る", description: "昼・夕方・夜の違いも確認できます" },
];

// 再計算時の計算項目

const replanStages = [
  {
    id: "session",
    icon: "✓",
    title: "現在の撮影状況を確認",
    description: "撮影済みの地点と現在地を確認します",
  },
  {
    id: "composition",
    icon: "◎",
    title: "残りの撮影機会を探索",
    description: "現在の時刻と天体の位置を考慮します",
  },
  {
    id: "routing",
    icon: "↝",
    title: "移動ルートの再計算",
    description: "選択した方針に合わせてルートを見直します",
  },
];

export default function CalculatingPage() {
  const navigate = useNavigate();
  const location = useLocation();

  const request = location.state;

  // 新規検索と再計算を判別

  const isReplan = request?.mode === "replan";

  const [progress, setProgress] = useState("撮影検索を準備中");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (isReplan) return;
    const controller = new AbortController();
    // Delay to avoid duplicate expensive requests during React StrictMode's setup/cleanup.
    const task = window.setTimeout(() => {
      void generateScoredPlans(request ?? {}, controller.signal, setProgress).then(plans => {
        if (!controller.signal.aborted) navigate("/plans", {
          state: { searchConditions: request, plans, resultSource: "scored" }, replace: true,
        });
      }).catch(err => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "撮影検索に失敗しました。");
      });
    }, 0);
    return () => { window.clearTimeout(task); controller.abort(); };
  }, [request, isReplan, retry, navigate]);

  const stages = isReplan
    ? replanStages
    : searchStages;

  const hasValidReplanSession =
    Boolean(
      request?.planId &&
      request?.originalSession &&
      request.originalSession.planId === request.planId
    );

  // キャンセル処理

  function handleCancel() {
    if (isReplan) {
      if (!hasValidReplanSession) {
        void navigate("/plans", {
          replace: true,
        });
        return;
      }

      void navigate(`/replan/${request.planId}`, {
        state: request.originalSession,
        replace: true,
      });

      return;
    }

    void navigate("/search", {
      state: request,
      replace: true,
    });
  }

  // 開発用の結果表示

  function handleDemoResult() {
    if (isReplan) {
      if (!hasValidReplanSession) {
        return;
      }

      void navigate(`/replan/${request.planId}`, {
        state: {
          ...request.originalSession,
          replanResult: {
            isMock: true,
            strategy: request.strategy,
            completedStopIds:
              request.completedStopIds ?? [],
            remainingStopIds:
              request.remainingStopIds ?? [],
          },
        },
        replace: true,
      });

      return;
    }

    void navigate("/plans", {
      state: { searchConditions: request, resultSource: "sample" },
      replace: true,
    });
  }

  return (
    <main className="calculating-page">

      {/* ヘッダー */}

      <header className="calculating-header">
        <span>PhotoCycle</span>
      </header>

      <div className="calculating-content">

        {/* 天体アニメーション */}

        {(isReplan || !error) && <div
          className="orbit-animation"
          aria-hidden="true"
        >
          <div className="orbit-outer" />

          <div className="orbit-inner">
            <div className="orbit-moon" />
          </div>

          <div className="orbit-sun" />
        </div>}

        {/* タイトル */}

        <section className="calculating-intro">
          <h1>
            {isReplan
              ? "撮影プランを再計算中"
              : error ? "撮影検索を利用できません" : "撮影プランを計算中"}
          </h1>

          <p>
            {isReplan
              ? "残りの撮影プランを見直しています"
              : "天体・建物・天気のスコアを使って巡る順番を計算します"}
          </p>
        </section>

        {/* 計算項目 */}

        {isReplan ? <div className="calculating-stages">
          {stages.map((stage) => (
            <div
              className="calculating-stage"
              key={stage.id}
            >
              <span
                className="stage-icon"
                aria-hidden="true"
              >
                {stage.icon}
              </span>

              <div className="stage-text">
                <h2>{stage.title}</h2>
                <p>{stage.description}</p>
              </div>
            </div>
          ))}
        </div> : <section className="calculating-stages" aria-live="polite">
          <p className="calculating-stage">{error || progress}</p>
          <p className="calculating-note">出発地点から半径2km・2時間以内の候補を探索します。</p>
        </section>}

        {/* 再計算時の引き継ぎ情報 */}

        {isReplan && hasValidReplanSession && (
          <p className="calculating-note">
            撮影済み：
            {request.completedStopIds?.length ?? 0}地点
            {" ／ "}
            残り：
            {request.remainingStopIds?.length ?? 0}地点
          </p>
        )}

        {isReplan && !hasValidReplanSession && (
          <p className="calculating-note">
            撮影情報が見つかりません。
            キャンセルして戻ってください。
          </p>
        )}

        {/* API未接続の案内 */}

        <p className="calculating-note">
          {isReplan
            ? "再計算はサンプルで確認できます。"
            : "移動時間は徒歩の概算です。データ取得に時間がかかる場合があります。"}
        </p>

        {/* サンプルの表示 */}

        {!isReplan && error && <button className="calculating-demo-button" type="button" onClick={() => {
          setError(""); setRetry(v => v+1);
        }}>もう一度検索</button>}
        {((!isReplan && !!error) || (isReplan && hasValidReplanSession)) && (
            <button
              type="button"
              className="calculating-demo-button"
              onClick={handleDemoResult}
            >
              {isReplan
                ? "サンプル再計算結果を表示 →"
                : "サンプルプランを表示 →"}
            </button>
          )}
      </div>

      {/* 固定フッター */}

      <footer className="calculating-footer">
        <button
          type="button"
          className="calculating-cancel-button"
          onClick={handleCancel}
        >
          キャンセル
        </button>
      </footer>

    </main>
  );
}

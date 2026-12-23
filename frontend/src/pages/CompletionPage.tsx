
import { lazy, Suspense, useMemo } from "react";
import {
  useLocation,
  useNavigate,
} from "react-router-dom";
import { mockPlans } from "../mocks/mockPlans";
import type { Plan } from "../mocks/mockPlans";
import "../styles/CompletionPage.css";

const PlanMap = lazy(() => import("../components/PlanMap"));

export default function CompletionPage() {
  const navigate = useNavigate();
  const location = useLocation();

  // ナビゲーションから引き継いだ撮影記録

  const session = location.state;

  const plan: Plan | undefined =
    session?.activePlan?.id === session?.planId
      ? session?.activePlan
      : mockPlans.find(
          (item) => item.id === session?.planId
        );

  const completedStopIds: string[] =
    session?.completedStopIds ?? [];

  // 撮影済み地点だけで構成したプラン

  const completedPlan = useMemo<Plan | null>(() => {
    if (!plan || !session) return null;

    const stops = plan.stops.filter(
      (stop) => completedStopIds.includes(stop.id)
    );

    const legs = plan.legs.filter(
      (leg) =>
        completedStopIds.includes(leg.fromStopId) &&
        completedStopIds.includes(leg.toStopId)
    );

    return {
      ...plan,
      stops,
      legs,
      transport: [
        ...new Set(legs.map((leg) => leg.mode)),
      ].join("・"),
    };
  }, [plan, session]);

  // 撮影記録が存在しない場合

  if (!session || !plan || !completedPlan) {
    return (
      <main className="completion-page">
        <div className="completion-content">
          <h1>撮影記録が見つかりません</h1>

          <p>
            撮影ナビゲーションを開始してください。
          </p>

          <button
            type="button"
            className="completion-primary-button"
            onClick={() => navigate("/")}
          >
            ホームに戻る
          </button>
        </div>
      </main>
    );
  }

  const completedStops = completedPlan.stops;

  const completedCount = completedStops.length;

  const allCompleted =
    completedCount === plan.stops.length &&
    completedCount > 0;

  // 実際の経過時間を算出

  const startTime =
    new Date(session.startedAt).getTime();

  const endTime =
    new Date(session.finishedAt).getTime();

  const elapsedMinutes =
    Number.isFinite(startTime) &&
    Number.isFinite(endTime) &&
    endTime >= startTime
      ? Math.floor((endTime - startTime) / 60000)
      : null;

  function formatDuration(minutes: number | null) {
    if (minutes === null) {
      return "記録なし";
    }

    if (minutes === 0) {
      return "1分未満";
    }

    const hours = Math.floor(minutes / 60);
    const remainingMinutes = minutes % 60;

    if (hours === 0) {
      return `${remainingMinutes}分`;
    }

    if (remainingMinutes === 0) {
      return `${hours}時間`;
    }

    return `${hours}時間${remainingMinutes}分`;
  }

  // 撮影日の表示

  const shootingDate = Number.isFinite(startTime)
    ? new Date(startTime).toLocaleDateString("ja-JP", {
        year: "numeric",
        month: "long",
        day: "numeric",
      })
    : "日付未取得";

  // SNS投稿編集画面へ情報を渡す

  function handleShare() {
    navigate("/share", {
      state: {
        ...session,
        activePlan: plan,
        completedPlan,
        completedStopIds,
        elapsedMinutes,
        shootingDate,
      },
    });
  }

  return (
    <main className="completion-page">

      {/* ヘッダー */}

      <header className="completion-header">
        <span className="completion-logo">
          PhotoCycle
        </span>
      </header>

      <div className="completion-content">

        {/* 撮影終了メッセージ */}

        <section className="completion-intro">
          <div
            className="completion-check-icon"
            aria-hidden="true"
          >
            <svg
              width="40"
              height="40"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M5 12L10 17L19 8" />
            </svg>
          </div>

          <h1>撮影おつかれさま！</h1>

          <p>
            {allCompleted
              ? "すべての撮影地点を巡りました。"
              : completedCount > 0
              ? "今日の撮影記録を振り返ろう。"
              : "撮影ナビゲーションを終了しました。"}
          </p>

          <span className="completion-date">
            {shootingDate}
          </span>
        </section>

        {/* 撮影結果 */}

        <section className="completion-summary">

          <div className="completion-summary-card">
            <span>撮影完了地点</span>

            <strong>
              {completedCount}
              <small> 地点</small>
            </strong>
          </div>

          <div className="completion-summary-card">
            <span>経過時間</span>

            <strong className="completion-duration">
              {formatDuration(elapsedMinutes)}
            </strong>
          </div>

        </section>

        {/* 撮影地点の地図 */}

        {completedCount > 0 && (
          <section className="completion-map-section">
            <h2>今日の撮影ルート</h2>

            <Suspense
              fallback={
                <div className="completion-map-placeholder">
                  地図を読み込んでいます...
                </div>
              }
            >
              <PlanMap plan={completedPlan} />
            </Suspense>

            <p className="completion-note">
              撮影済み地点とプラン上のルートを
              表示しています。
              実際の移動軌跡ではありません。
            </p>
          </section>
        )}

        {/* 撮影済み地点一覧 */}

        <section className="completion-stops-section">
          <h2>撮影した地点</h2>

          {completedCount === 0 ? (
            <div className="completion-empty">
              撮影済みの地点はありません。
            </div>
          ) : (
            <div className="completion-stop-list">
              {completedStops.map((stop) => (
                <div
                  className="completion-stop-card"
                  key={stop.id}
                >
                  <span className="completion-stop-check">
                    ✓
                  </span>

                  <div className="completion-stop-info">
                    <strong>{stop.name}</strong>

                    <small>
                      構図：{stop.composition}
                    </small>
                  </div>

                  <span className="completion-stop-status">
                    完了
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* SNS投稿画像作成の案内 */}

        {completedCount > 0 && (
          <section className="completion-share-card">
            <h2>今日の思い出をシェア</h2>

            <p>
              撮影した写真と巡った地点を組み合わせて、
              オリジナルのSNS投稿画像を作ろう。
            </p>

            <button
              type="button"
              className="completion-primary-button"
              onClick={handleShare}
            >
              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <circle cx="18" cy="5" r="3" />
                <circle cx="6" cy="12" r="3" />
                <circle cx="18" cy="19" r="3" />
                <path d="M8.6 10.5L15.4 6.5" />
                <path d="M8.6 13.5L15.4 17.5" />
              </svg>

              SNS投稿画像を作成する →
            </button>
          </section>
        )}

      </div>

      {/* 下部固定ボタン */}

      <footer className="completion-footer">
        <button
          type="button"
          className="completion-secondary-button"
          onClick={() =>
            navigate("/search", { replace: true })
          }
        >
          新しい撮影プランを作成
        </button>

        <button
          type="button"
          className="completion-home-button"
          onClick={() =>
            navigate("/", { replace: true })
          }
        >
          ホームに戻る
        </button>
      </footer>

    </main>
  );
}

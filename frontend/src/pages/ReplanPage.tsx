
import { useState } from "react";
import {
  useNavigate,
  useParams,
  useLocation,
} from "react-router-dom";
import { mockPlans } from "../mocks/mockPlans";
import "../styles/ReplanPage.css";

type ReplanStrategy = "balance" | "photo" | "short";

const strategies: {
  id: ReplanStrategy;
  title: string;
  description: string;
}[] = [
  {
    id: "balance",
    title: "バランス重視",
    description: "撮影地点数と移動時間のバランスを取る",
  },
  {
    id: "photo",
    title: "撮影重視",
    description: "できるだけ多くの撮影機会を確保する",
  },
  {
    id: "short",
    title: "移動時間重視",
    description: "残りの移動時間を短くする",
  },
];

export default function ReplanPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { planId } = useParams();

  const plan = mockPlans.find(
    (item) => item.id === planId
  );

  // ナビゲーション画面からの引き継ぎ情報

  const session = location.state;

  const completedStopIds: string[] =
    session?.completedStopIds ?? [];

  const [strategy, setStrategy] =
    useState<ReplanStrategy>("balance");

  if (!plan || !session) {
    return (
      <main className="replan-page">
        <div className="replan-content">
          <h1>撮影情報が見つかりません</h1>

          <p>
            ナビゲーション画面から
            再計算を開始してください。
          </p>

          <button
            type="button"
            className="replan-primary-button"
            onClick={() => navigate("/plans")}
          >
            プラン一覧に戻る
          </button>
        </div>
      </main>
    );
  }

  // 撮影済み地点と未撮影地点を分離

  const completedStops = plan.stops.filter(
    (stop) => completedStopIds.includes(stop.id)
  );

  const remainingStops = plan.stops.filter(
    (stop) => !completedStopIds.includes(stop.id)
  );

  const completedCount = completedStops.length;

  const progress =
    plan.stops.length > 0
      ? (completedCount / plan.stops.length) * 100
      : 0;

  // 元のナビゲーションに戻る

  function handleCancel() {
    navigate(`/navigation/${planId}`, {
      state: {
        ...session,
        resumeSession: true,
      },
      replace: true,
    });
  }

  // 再計算画面へ移動

  function handleReplan() {
    navigate("/calculating", {
      state: {
        mode: "replan",
        planId,
        strategy,
        originalSession: session,
        completedStopIds,
        remainingStopIds: remainingStops.map(
          (stop) => stop.id
        ),
        searchConditions: session.searchConditions,
        position: session.position,
      },
    });
  }

  return (
    <main className="replan-page">

      {/* ヘッダー */}

      <header className="replan-header">
        <button
          type="button"
          className="replan-back-button"
          aria-label="元のプランに戻る"
          onClick={handleCancel}
        >
          ←
        </button>

        <h1>撮影プランの再計算</h1>
      </header>

      <div className="replan-content">

        <p className="replan-description">
          現在の撮影状況に合わせて、
          残りのプランを見直します。
        </p>

        {/* 現在の撮影状況 */}

        <section className="replan-status-card">
          <h2>現在の撮影状況</h2>

          <div className="replan-progress-header">
            <span>撮影完了</span>

            <strong>
              {completedCount} / {plan.stops.length} 地点
            </strong>
          </div>

          <div
            className="replan-progress-track"
            role="progressbar"
            aria-label="撮影進捗"
            aria-valuemin={0}
            aria-valuemax={plan.stops.length}
            aria-valuenow={completedCount}
          >
            <div
              className="replan-progress-fill"
              style={{ width: `${progress}%` }}
            />
          </div>

          <div className="replan-stop-list">
            {plan.stops.map((stop, index) => {
              const completed =
                completedStopIds.includes(stop.id);

              return (
                <div
                  key={stop.id}
                  className={`replan-stop-item ${
                    completed ? "completed" : ""
                  }`}
                >
                  <span className="replan-stop-number">
                    {completed ? "✓" : index + 1}
                  </span>

                  <div className="replan-stop-name">
                    <strong>{stop.name}</strong>
                    <small>{stop.composition}</small>
                  </div>

                  <span className="replan-stop-status">
                    {completed ? "完了" : "未撮影"}
                  </span>
                </div>
              );
            })}
          </div>
        </section>

        {/* 現在地情報 */}

        <section className="replan-location-card">
          <h2>再計算の出発地点</h2>

          {session.position ? (
            <>
              <strong>取得済みの現在地</strong>

              <p>
                緯度：
                {session.position.latitude.toFixed(6)}
              </p>

              <p>
                経度：
                {session.position.longitude.toFixed(6)}
              </p>

              <small>
                ナビゲーション画面で取得した位置情報
              </small>
            </>
          ) : (
            <p>
              現在地が取得されていません。
              実際の再計算には出発地点の確認が必要です。
            </p>
          )}
        </section>

        {/* 再計算方針 */}

        <section className="replan-strategy-section">
          <h2>再計算の方針</h2>

          <div className="replan-strategy-list">
            {strategies.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`replan-strategy-card ${
                  strategy === item.id ? "selected" : ""
                }`}
                aria-pressed={strategy === item.id}
                onClick={() => setStrategy(item.id)}
              >
                <div className="replan-strategy-text">
                  <strong>{item.title}</strong>

                  <p>{item.description}</p>
                </div>

                <span className="replan-select-icon" />
              </button>
            ))}
          </div>
        </section>

        {/* 注意事項 */}

        <section className="replan-information">
          <strong>再計算について</strong>

          <p>
            撮影済みの地点は保持されます。
            新しいプランを採用するまで、
            現在のプランは変更されません。
          </p>
        </section>

        <p className="replan-dev-note">
          開発モード：再計算APIは未接続です。
        </p>
      </div>

      {/* フッター */}

      <footer className="replan-footer">
        <button
          type="button"
          className="replan-primary-button"
          disabled={remainingStops.length === 0}
          onClick={handleReplan}
        >
          撮影プランを再計算 →
        </button>

        <button
          type="button"
          className="replan-cancel-button"
          onClick={handleCancel}
        >
          現在のプランに戻る
        </button>
      </footer>

    </main>
  );
}

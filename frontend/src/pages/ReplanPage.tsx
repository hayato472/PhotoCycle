
import ScoredReplanPage from "./ScoredReplanPage";
import { useState } from "react";
import {
  useNavigate,
  useParams,
  useLocation,
} from "react-router-dom";
import { mockPlans } from "../mocks/mockPlans";
import type { Plan, Stop, Leg } from "../mocks/mockPlans";
import RadioIndicator from "../components/RadioIndicator";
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
  const { state } = useLocation();
  return state?.activePlan?.source === "scored" ? <ScoredReplanPage /> : <SampleReplanPage />;
}

function SampleReplanPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { planId } = useParams();

  // ナビゲーションから引き継いだ情報

  const session = location.state;

  const plan: Plan | undefined =
    session?.activePlan?.id === planId
      ? session.activePlan
      : mockPlans.find((item) => item.id === planId);

  const result = session?.replanResult;

  const isResult = result?.isMock === true;

  const completedStopIds: string[] =
    session?.completedStopIds ?? [];

  const [strategy, setStrategy] =
    useState<ReplanStrategy>(
      result?.strategy ?? session?.strategy ?? "balance"
    );

  // 撮影情報が存在しない場合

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

  // 撮影済み地点と未撮影地点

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

  // 再計算後の候補プラン

  const candidatePlan = mockPlans.find(
    (item) => item.id === strategy
  );

  const candidateRemainingStops =
    candidatePlan?.stops.filter(
      (stop) => !completedStopIds.includes(stop.id)
    ) ?? [];

  // 撮影済み地点は必ず保持する

  const proposedStops: Stop[] = [
    ...completedStops,
    ...candidateRemainingStops,
  ];

  // 除外される撮影地点

  const removedStops = remainingStops.filter(
    (stop) =>
      !candidateRemainingStops.some(
        (candidate) => candidate.id === stop.id
      )
  );

  // 追加される撮影地点

  const addedStops = candidateRemainingStops.filter(
    (stop) =>
      !remainingStops.some(
        (original) => original.id === stop.id
      )
  );

  // 元のセッション情報を保持する

  function getOriginalSession() {
    const original = { ...session };

    delete original.replanResult;

    return original;
  }

  // 元のナビゲーションに戻る

  function handleCancel() {
    navigate(`/movement/${planId}`, {
      state: {
        ...getOriginalSession(),
        phase: "moving",
        resumeSession: true,
      },
      replace: true,
    });
  }

  // 再計算条件の変更

  function handleChangeStrategy() {
    navigate(`/replan/${planId}`, {
      state: {
        ...getOriginalSession(),
        strategy,
      },
      replace: true,
    });
  }

  // 計算中画面へ移動

  function handleReplan() {
    navigate("/calculating", {
      state: {
        mode: "replan",
        planId,
        strategy,
        originalSession: {
          ...getOriginalSession(),
          strategy,
        },
        completedStopIds,
        remainingStopIds: remainingStops.map(
          (stop) => stop.id
        ),
        searchConditions: session.searchConditions,
        position: session.position,
      },
    });
  }

  // 新しいプランを採用

  function handleAdoptPlan() {
    if (
      !plan ||
      !candidatePlan ||
      candidateRemainingStops.length === 0
    ) {
      return;
    }

    const newLegs: Leg[] = [];

    for (
      let index = 0;
      index < proposedStops.length - 1;
      index++
    ) {
      const from = proposedStops[index];
      const to = proposedStops[index + 1];

      const isCompletedLeg =
        completedStopIds.includes(from.id) &&
        completedStopIds.includes(to.id);

      const sourceLegs = isCompletedLeg
        ? plan.legs
        : candidatePlan.legs;

      const leg = sourceLegs.find(
        (item) =>
          item.fromStopId === from.id &&
          item.toStopId === to.id
      );

      if (!leg) continue;

      if (!isCompletedLeg) {
        if (
          leg.mode === "シェアサイクル" &&
          session.searchConditions?.cycle === false
        ) {
          continue;
        }

        if (
          leg.mode === "鉄道" &&
          session.searchConditions?.train === false
        ) {
          continue;
        }
      }

      newLegs.push(leg);
    }

    const newPlan: Plan = {
      ...candidatePlan,
      id: plan.id,
      title: `${candidatePlan.title}（再計算）`,
      description: "開発用の再計算プラン",
      stops: proposedStops,
      legs: newLegs,
      transport: [
        ...new Set(newLegs.map((leg) => leg.mode)),
      ].join("・") || "経路未取得",
    };

    const nextIndex = newPlan.stops.findIndex(
      (stop) => !completedStopIds.includes(stop.id)
    );

    const nextStop = newPlan.stops[nextIndex];

    const previousStop =
      nextIndex > 0
        ? newPlan.stops[nextIndex - 1]
        : null;

    const nextLeg = previousStop
      ? newPlan.legs.find(
          (leg) =>
            leg.fromStopId === previousStop.id &&
            leg.toStopId === nextStop.id
        )
      : null;

    navigate(`/movement/${planId}`, {
      state: {
        ...getOriginalSession(),
        planId,
        activePlan: newPlan,
        completedStopIds,
        shootingRecords: session.shootingRecords ?? [],
        currentIndex: nextIndex,
        position: session.position ?? null,
        gpsEnabled: session.gpsEnabled === true,
        phase: "moving",
        selectedMode: nextLeg?.mode ?? "徒歩",
        startedAt: session.startedAt,
        searchConditions: session.searchConditions,
        resumeSession: true,
      },
      replace: true,
    });
  }

  // 撮影地点一覧の共通表示

  function renderStops(
    stops: Stop[],
    showAdded = false
  ) {
    return (
      <div className="replan-stop-list">
        {stops.map((stop, index) => {
          const completed =
            completedStopIds.includes(stop.id);

          const added =
            showAdded &&
            addedStops.some(
              (item) => item.id === stop.id
            );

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
                {completed
                  ? "完了"
                  : added
                  ? "追加"
                  : "未撮影"}
              </span>
            </div>
          );
        })}
      </div>
    );
  }

  // 再計算結果画面

  if (isResult) {
    return (
      <main className="replan-page">
        <header className="replan-header">
          <button
            type="button"
            className="replan-back-button"
            aria-label="再計算条件に戻る"
            onClick={handleChangeStrategy}
          >
            ←
          </button>

          <h1>再計算結果</h1>
        </header>

        <div className="replan-content">
          <p className="replan-description">
            現在のプランと再計算後のプランを
            比較してください。
          </p>

          <p className="replan-dev-note">
            開発モード：サンプル再計算結果です。
            実際の天体位置・移動時間は
            計算していません。
          </p>

          {/* 現在のプラン */}

          <section className="replan-status-card">
            <h2>現在のプラン</h2>

            <h3>{plan.title}</h3>

            <p className="replan-description">
              撮影済み：{completedCount}地点
              {" ／ "}
              残り：{remainingStops.length}地点
            </p>

            {renderStops(plan.stops)}
          </section>

          <div className="replan-result-arrow">
            ↓
          </div>

          {/* 再計算後のプラン */}

          <section className="replan-status-card replan-result-card">
            <h2>再計算後のプラン</h2>

            <h3>{candidatePlan?.title}</h3>

            <p className="replan-description">
              撮影済み：{completedCount}地点
              {" ／ "}
              残り：{candidateRemainingStops.length}地点
            </p>

            {renderStops(proposedStops, true)}
          </section>

          {/* 変更内容 */}

          <section className="replan-status-card">
            <h2>変更内容</h2>

            <div className="replan-result-summary">
              <p>
                撮影済み地点の保持：
                <strong>{completedCount}地点</strong>
              </p>

              <p>
                新規追加：
                <strong>{addedStops.length}地点</strong>
              </p>

              <p>
                候補から除外：
                <strong>{removedStops.length}地点</strong>
              </p>
            </div>

            {addedStops.map((stop) => (
              <div
                className="replan-result-added"
                key={stop.id}
              >
                ＋ {stop.name}
              </div>
            ))}

            {removedStops.map((stop) => (
              <div
                className="replan-result-removed"
                key={stop.id}
              >
                − {stop.name}
              </div>
            ))}

            {addedStops.length === 0 &&
              removedStops.length === 0 && (
                <p className="replan-dev-note">
                  撮影地点の追加・除外はありません。
                </p>
              )}
          </section>

          <section className="replan-information">
            <strong>プランの採用について</strong>

            <p>
              撮影済みの地点と撮影開始時刻は
              引き継がれます。
              実際の移動ルートや到着予定時刻は
              API接続後に取得します。
            </p>
          </section>

          <button
            type="button"
            className="replan-cancel-button"
            onClick={handleChangeStrategy}
          >
            再計算の方針を変更する
          </button>
        </div>

        <footer className="replan-footer">
          <button
            type="button"
            className="replan-primary-button"
            disabled={
              !candidatePlan ||
              candidateRemainingStops.length === 0
            }
            onClick={handleAdoptPlan}
          >
            新しいプランを採用する →
          </button>

          <button
            type="button"
            className="replan-cancel-button"
            onClick={handleCancel}
          >
            現在のプランを維持する
          </button>
        </footer>
      </main>
    );
  }

  // 再計算条件設定画面

  return (
    <main className="replan-page">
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

        {/* 撮影進捗 */}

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

          {renderStops(plan.stops)}
        </section>

        {/* 現在地 */}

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

                <RadioIndicator
                  selected={strategy === item.id}
                />
              </button>
            ))}
          </div>
        </section>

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


import {
  useLocation,
  useNavigate,
} from "react-router-dom";
import "../styles/CalculatingPage.css";

// 新規検索時の計算項目

const searchStages = [
  {
    id: "celestial",
    icon: "☀",
    title: "太陽・月の位置を計算",
    description: "撮影日時の天体位置を調べます",
  },
  {
    id: "composition",
    icon: "◎",
    title: "撮影地点・構図の探索",
    description: "建物と太陽・月の位置関係を調べます",
  },
  {
    id: "routing",
    icon: "↝",
    title: "最適な移動ルートの計算",
    description: "移動手段と撮影時間を考慮します",
  },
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
        navigate("/plans", {
          replace: true,
        });
        return;
      }

      navigate(`/replan/${request.planId}`, {
        state: request.originalSession,
        replace: true,
      });

      return;
    }

    navigate("/search", {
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

      navigate(`/replan/${request.planId}`, {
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

    navigate("/plans", {
      state: request,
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

        <div
          className="orbit-animation"
          aria-hidden="true"
        >
          <div className="orbit-outer" />

          <div className="orbit-inner">
            <div className="orbit-moon" />
          </div>

          <div className="orbit-sun" />
        </div>

        {/* タイトル */}

        <section className="calculating-intro">
          <h1>
            {isReplan
              ? "撮影プランを再計算中"
              : "撮影プランを計算中"}
          </h1>

          <p>
            {isReplan
              ? "残りの撮影プランを見直しています"
              : "特別な瞬間を探しています"}
          </p>
        </section>

        {/* 計算項目 */}

        <div className="calculating-stages">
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
        </div>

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
            ? "再計算APIは未接続です"
            : "計算APIは未接続です"}
        </p>

        {/* 開発モード専用ボタン */}

        {import.meta.env.DEV &&
          (!isReplan || hasValidReplanSession) && (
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

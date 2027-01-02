import { useLocation, useNavigate } from "react-router-dom";
import { jst } from "../service/livePlans";
import "../styles/ReplanPage.css";

export default function ReplanPage() {
  const navigate = useNavigate();
  const session = useLocation().state;
  const conditions = session?.searchConditions;
  const position = session?.position;

  function edit(usePosition: boolean) {
    const now = jst();
    const departure = conditions.date + "T" + conditions.time;
    const start = departure > now ? departure : now;
    navigate("/search", { replace: true, state: {
      ...conditions, plans: undefined, truncated: undefined,
      date: start.slice(0, 10), time: start.slice(11),
      targetBody: session.activePlan?.body ?? conditions.targetBody,
      ...(usePosition ? { locationType: "gps", startLocation: position } : {}),
    }});
  }

  return (
    <main className="replan-page">
      <header className="replan-header">
        <button className="replan-back-button" onClick={() => navigate(-1)}>← 戻る</button>
        <h1>撮影プランを再計算</h1>
      </header>
      <div className="replan-content">
        {conditions?.startLocation ? <>
          <section className="replan-status-card">
            <h2>{session.activePlan?.title}</h2>
            <p>撮影予定　{conditions.shotDate} {conditions.shotTime}</p>
            <p>出発時刻が過ぎている場合は現在時刻に更新します。次の画面で条件を確認して検索すると、撮影候補と経路を再計算します。</p>
          </section>
          {position && <button className="replan-primary-button" onClick={() => edit(true)}>
            最後に取得したGPS位置から出発
          </button>}
          <button className="replan-cancel-button" onClick={() => edit(false)}>
            元の出発地点から検索条件を見直す
          </button>
        </> : <button className="replan-primary-button" onClick={() => navigate("/search")}>
          撮影条件を設定する
        </button>}
      </div>
    </main>
  );
}

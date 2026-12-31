import { useEffect, useState } from "react";
import {
  searchMoonDay,
  type MoonDay,
} from "../service/moonSearchApi";
import "../styles/MoonDayPanel.css";

type Props = {
  date: string;
  time: string;
};

function jstTime(iso: string) {
  return new Date(
    Date.parse(iso) + 9 * 3600_000
  ).toISOString().slice(11, 16);
}

function direction(azimuth: number) {
  const names = [
    "北", "北東", "東", "南東",
    "南", "南西", "西", "北西",
  ];

  return names[
    Math.round(azimuth / 45) % 8
  ];
}

function phaseName(angle: number) {
  const names = [
    "新月",
    "満ちていく三日月",
    "上弦の月",
    "満ちていく月",
    "満月",
    "欠けていく月",
    "下弦の月",
    "欠けていく三日月",
  ];

  return names[
    Math.round(angle / 45) % 8
  ];
}

export default function MoonDayPanel({
  date,
  time,
}: Props) {
  const [data, setData] =
    useState<MoonDay | null>(null);

  const [loading, setLoading] =
    useState(false);

  const [error, setError] =
    useState("");

  useEffect(() => {
    if (!date) return;

    const controller = new AbortController();

    setData(null);
    setLoading(true);
    setError("");

    searchMoonDay(date, controller.signal)
      .then(result => {
        if (!controller.signal.aborted) {
          setData(result);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setError("月の情報を取得できませんでした");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [date]);

  if (loading) {
    return (
      <section className="moon-day-panel">
        月の位置を計算中…
      </section>
    );
  }

  if (error) {
    return (
      <section className="moon-day-panel">
        {error}
      </section>
    );
  }

  if (!data?.positions.length) return null;

  const positions = data.positions;

  const requestedTime = Date.parse(
    `${date}T${time || "12:00"}:00+09:00`
  );

  const selected = positions.reduce(
    (best, current) =>
      Math.abs(
        Date.parse(current.datetime_utc) -
        requestedTime
      ) <
      Math.abs(
        Date.parse(best.datetime_utc) -
        requestedTime
      )
        ? current
        : best,
  );

  const phase = selected.phase_angle_deg;
  const illumination = selected.illumination_percent;

  const waxing = phase !== null && phase < 180;

  const fraction = Math.max(
    0,
    Math.min(1, (illumination ?? 0) / 100)
  );

  const radius = 45;

  // 照明率から明暗境界の楕円を生成
  const rx = Math.abs(
    1 - 2 * fraction
  ) * radius;

  const sweep = waxing ? 1 : 0;

  const terminatorSweep =
    fraction <= 0.5 ? sweep : 1 - sweep;

  const moonPath =
    `M 50 5 A 45 45 0 0 ${sweep} 50 95 ` +
    `A ${Math.max(rx, 0.001)} 45 0 0 ` +
    `${terminatorSweep} 50 5 Z`;

  // 高度5度以上の正時を候補にする
  const candidates = positions.filter(p =>
    p.altitude_deg >= 5 &&
    jstTime(p.datetime_utc).endsWith(":00") &&
    Date.parse(p.datetime_utc) <
      Date.parse(`${date}T00:00:00+09:00`) +
      86400_000
  );

  const start = Date.parse(
    `${date}T00:00:00+09:00`
  );

  const x = (iso: string) =>
    32 + (
      Date.parse(iso) - start
    ) / 86400_000 * 276;

  const y = (alt: number) =>
    12 + (90 - alt) / 180 * 130;

  const graph = positions.map((p, i) =>
    `${i === 0 ? "M" : "L"} ` +
    `${x(p.datetime_utc)} ${y(p.altitude_deg)}`
  ).join(" ");

  return (
    <section className="moon-day-panel">
      <h2>月の撮影情報</h2>

      <div className="moon-phase-row">
        <svg viewBox="0 0 100 100"
          className="moon-phase-image"
          aria-label="月の形">
          <circle cx="50" cy="50" r="45"
            fill="#252b35" stroke="#62646b"/>

          {illumination !== null &&
            phase !== null &&
            fraction > 0.001 && (
              fraction >= 0.999
                ? <circle cx="50" cy="50" r="45"
                    fill="#e6e1d3"/>
                : <path d={moonPath}
                    fill="#e6e1d3"/>
            )}
        </svg>

        <div>
          <strong>
            {phase === null
              ? "月相不明"
              : phaseName(phase)}
          </strong>

          <small>照明率</small>

          <div className="moon-illumination">
            {illumination === null
              ? "—"
              : `${illumination.toFixed(1)}%`}
          </div>

          <small>{jstTime(selected.datetime_utc)}時点</small>
        </div>
      </div>

      <div className="moon-position-info">
        <span>
          方位 {direction(selected.azimuth_deg)}
          {" "}
          {selected.azimuth_deg.toFixed(1)}°
        </span>

        <span>
          高度 {selected.altitude_deg.toFixed(1)}°
        </span>
      </div>

      {selected.altitude_deg < 0 && (
        <p className="moon-warning">
          指定時刻では月が地平線の下にあります。
        </p>
      )}

      <h3>月の高度変化</h3>

      <svg viewBox="0 0 320 170"
        className="moon-altitude-graph"
        aria-label="月の高度の時間変化">

        {[90, 45, 0, -45, -90].map(alt => (
          <g key={alt}>
            <line x1="32" x2="308"
              y1={y(alt)} y2={y(alt)}
              stroke="#555b65"
              strokeDasharray={alt === 0 ? "0" : "3 4"}/>
            <text x="26" y={y(alt) + 3}
              textAnchor="end"
              fontSize="10"
              fill="#b8bdc5">
              {alt}°
            </text>
          </g>
        ))}

        <path d={graph}
          fill="none"
          stroke="#aca3c4"
          strokeWidth="2.5"/>

        <circle
          cx={x(selected.datetime_utc)}
          cy={y(selected.altitude_deg)}
          r="4"
          fill="#e6e1d3"/>

        {[0, 6, 12, 18, 24].map(hour => (
          <text key={hour}
            x={32 + hour / 24 * 276}
            y="160"
            fontSize="10"
            fill="#b8bdc5"
            textAnchor={
              hour === 0 ? "start" :
              hour === 24 ? "end" : "middle"
            }>
            {hour}時
          </text>
        ))}
      </svg>

      <div className="moon-events">
        {data.events.length === 0 &&
          <small>当日の月の出・月の入りイベントなし</small>}

        {data.events.map(event => (
          <div key={
            event.event_type + event.datetime_utc
          }>
            <small>
              {event.event_type === "moonrise"
                ? "月の出" : "月の入り"}
            </small>

            <strong>
              {jstTime(event.datetime_utc)}
            </strong>
          </div>
        ))}
      </div>

      <h3>撮影候補時刻</h3>

      <div className="moon-candidates">
        {candidates.map(p => (
          <div className="moon-candidate"
            key={p.datetime_utc}>
            <strong>{jstTime(p.datetime_utc)}</strong>
            <span>
              {direction(p.azimuth_deg)}
              {" ／ "}
              高度 {p.altitude_deg.toFixed(1)}°
            </span>
          </div>
        ))}

        {candidates.length === 0 && (
          <p>高度5°以上の候補時刻がありません。</p>
        )}
      </div>

      <small className="moon-disclaimer">
        横浜みなとみらい基準の天体計算。
        建物・雲・移動時間による制約は未反映です。
        月の形は模式表示です。
      </small>
    </section>
  );
}

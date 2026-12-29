
import { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";

import type {
  CelestialPreference,
} from "../utils/celestialCamera";
import "../styles/SearchConditionPage.css";

type LocationType = "gps" | "search" | "map";

export default function SearchConditionPage() {
  const navigate = useNavigate();
  const location = useLocation();

  const previousConditions =
    location.state?.searchConditions ??
    location.state;

  const previousTarget = previousConditions?.targetBody;

  const [targetBody, setTargetBody] =
    useState<CelestialPreference>(
      previousTarget === "sun" ||
      previousTarget === "moon"
        ? previousTarget
        : "auto"
    );

  const targetOptions: {
    id: CelestialPreference;
    label: string;
    icon: string;
  }[] = [
    { id: "sun", label: "太陽", icon: "☀" },
    { id: "moon", label: "月", icon: "☾" },
    { id: "auto", label: "おまかせ", icon: "✧" },
  ];

  const [locationType, setLocationType] =
    useState<LocationType>("gps");

  const [locationName, setLocationName] =
    useState("");

  const [cycle, setCycle] = useState(true);
  const [train, setTrain] = useState(true);

  const now = new Date();

  const localNow = new Date(
    now.getTime() - now.getTimezoneOffset() * 60000
  ).toISOString();

  const [date, setDate] = useState(
    localNow.slice(0, 10)
  );

  const [time, setTime] = useState(
    localNow.slice(11, 16)
  );

  const [prepTime, setPrepTime] = useState(15);

  const locationOptions: {
    id: LocationType;
    label: string;
  }[] = [
    {
      id: "gps",
      label: "現在地を使用",
    },
    {
      id: "search",
      label: "場所・駅名から検索",
    },
    {
      id: "map",
      label: "地図から選択",
    },
  ];

  return (
    <main className="search-page">

      {/* ヘッダー */}

      <header className="search-header">
        <button
          type="button"
          aria-label="ホームに戻る"
          onClick={() => navigate("/")}
        >
          ←
        </button>

        <h1>撮影条件の設定</h1>
      </header>

      <div className="search-content">

        <p className="search-description">
          出発地点や移動手段を設定しよう。
        </p>

        {/* 撮影対象 */}

        <section className="search-section">
          <h2>何を撮りたい？</h2>

          <div className="celestial-options">
            {targetOptions.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`celestial-option ${
                  targetBody === item.id
                    ? "selected"
                    : ""
                }`}
                aria-pressed={targetBody === item.id}
                onClick={() => setTargetBody(item.id)}
              >
                <span
                  className="celestial-option-icon"
                  aria-hidden="true"
                >
                  {item.icon}
                </span>

                <span>{item.label}</span>
              </button>
            ))}
          </div>
        </section>

        {/* 出発地点 */}

        <section className="search-section">
          <h2>出発地点</h2>

          <div className="location-options">
            {locationOptions.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`location-option ${
                  locationType === item.id
                    ? "selected"
                    : ""
                }`}
                aria-pressed={
                  locationType === item.id
                }
                onClick={() =>
                  setLocationType(item.id)
                }
              >
                <span className="location-option-label">
                  {item.label}
                </span>

                <span
                  className="location-radio-icon"
                  aria-hidden="true"
                />
              </button>
            ))}
          </div>

          {locationType === "gps" && (
            <p className="search-note">
              現在地取得機能は未接続です。
            </p>
          )}

          {locationType === "search" && (
            <input
              className="location-input"
              type="text"
              placeholder="駅名・施設名を入力"
              value={locationName}
              onChange={(e) =>
                setLocationName(e.target.value)
              }
            />
          )}

          {locationType === "map" && (
            <div className="map-placeholder">
              地図選択機能は実装予定です
            </div>
          )}
        </section>

        {/* 移動手段 */}

        <section className="search-section">
          <h2>移動手段</h2>

          <div className="transport-options">

            <button
              type="button"
              className="transport-option selected"
              disabled
            >
              <span>徒歩</span>
              <small>常に有効</small>
            </button>

            <button
              type="button"
              className={`transport-option ${
                cycle ? "selected" : ""
              }`}
              aria-pressed={cycle}
              onClick={() => setCycle(!cycle)}
            >
              <span>シェアサイクル</span>
              <small>{cycle ? "ON" : "OFF"}</small>
            </button>

            <button
              type="button"
              className={`transport-option ${
                train ? "selected" : ""
              }`}
              aria-pressed={train}
              onClick={() => setTrain(!train)}
            >
              <span>鉄道</span>
              <small>{train ? "ON" : "OFF"}</small>
            </button>

          </div>
        </section>

        {/* 出発日時 */}

        <section className="search-section">
          <h2>出発日時</h2>

          <div className="datetime-options">
            <input
              type="date"
              aria-label="出発日"
              value={date}
              onChange={(e) =>
                setDate(e.target.value)
              }
            />

            <input
              type="time"
              aria-label="出発時刻"
              value={time}
              onChange={(e) =>
                setTime(e.target.value)
              }
            />
          </div>
        </section>

        {/* 撮影準備時間 */}

        <section className="search-section">
          <h2>撮影準備時間</h2>

          <div className="prep-options">
            {[5, 10, 15, 30].map((minutes) => (
              <button
                type="button"
                key={minutes}
                className={`prep-option ${
                  prepTime === minutes
                    ? "selected"
                    : ""
                }`}
                aria-pressed={
                  prepTime === minutes
                }
                onClick={() =>
                  setPrepTime(minutes)
                }
              >
                {minutes}分
              </button>
            ))}
          </div>

          <p className="search-note">
            撮影地点に到着してから
            撮影を始めるまでの準備時間
          </p>
        </section>

      </div>

      {/* 固定フッター */}

      <footer className="search-footer">
        <button
          type="button"
          className="search-submit-button"
          onClick={() => {
            navigate("/calculating", {
              state: {
                targetBody,
                locationType,
                locationName,
                walk: true,
                cycle,
                train,
                date,
                time,
                prepTime,
              },
            });
          }}
        >
          撮影プランを検索　→
        </button>
      </footer>

    </main>
  );
}

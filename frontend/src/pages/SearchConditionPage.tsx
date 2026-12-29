
import {
  useState,
  useEffect,
  useRef,
  lazy,
  Suspense,
} from "react";
import { useNavigate, useLocation } from "react-router-dom";

import type {
  CelestialPreference,
} from "../utils/celestialCamera";
import "../styles/SearchConditionPage.css";

import type {
  StartCoordinates,
} from "../components/StartLocationMap";

const StartLocationMap = lazy(
  () => import("../components/StartLocationMap")
);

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

  const [gpsLocation, setGpsLocation] =
    useState<StartCoordinates | null>(null);

  const [mapLocation, setMapLocation] =
    useState<StartCoordinates | null>(null);

  const [gpsLoading, setGpsLoading] =
    useState(false);

  const [gpsError, setGpsError] =
    useState("");

  const gpsRequestRef = useRef(0);

  useEffect(() => {
    return () => {
      gpsRequestRef.current += 1;
    };
  }, []);

  const startLocation =
    locationType === "gps"
      ? gpsLocation
      : locationType === "map"
        ? mapLocation
        : null;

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

  function acquireCurrentLocation() {
    if (!navigator.geolocation) {
      setGpsError(
        "この端末では現在地を取得できません。"
      );
      return;
    }

    const requestId = ++gpsRequestRef.current;

    setGpsLoading(true);
    setGpsError("");
    setGpsLocation(null);

    navigator.geolocation.getCurrentPosition(
      (position) => {
        if (requestId !== gpsRequestRef.current) {
          return;
        }

        setGpsLocation({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          accuracy: position.coords.accuracy,
        });

        setGpsLoading(false);
      },

      (error) => {
        if (requestId !== gpsRequestRef.current) {
          return;
        }

        setGpsLoading(false);

        if (error.code === 1) {
          setGpsError(
            "位置情報の利用を許可してください。"
          );
        } else if (error.code === 3) {
          setGpsError(
            "現在地取得がタイムアウトしました。"
          );
        } else {
          setGpsError(
            "現在地を取得できませんでした。"
          );
        }
      },

      {
        enableHighAccuracy: true,
        timeout: 15000,
        maximumAge: 0,
      }
    );
  }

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
            <div className="start-location-panel">

              <button
                type="button"
                className="start-location-button"
                onClick={acquireCurrentLocation}
                disabled={gpsLoading}
                aria-busy={gpsLoading}
              >
                {gpsLoading
                  ? "現在地を取得中..."
                  : gpsLocation
                    ? "現在地を再取得"
                    : "◎ 現在地を取得"}
              </button>

              {gpsLocation && (
                <div
                  className="start-location-success"
                  role="status"
                >
                  <strong>現在地取得済み</strong>

                  <small>
                    位置精度：
                    約{Math.round(
                      gpsLocation.accuracy ?? 0
                    )}m
                  </small>

                  <small>
                    {gpsLocation.latitude.toFixed(5)}
                    {" / "}
                    {gpsLocation.longitude.toFixed(5)}
                  </small>
                </div>
              )}

              {gpsError && (
                <p
                  className="start-location-error"
                  role="alert"
                >
                  {gpsError}
                </p>
              )}

            </div>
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
            <div className="start-location-panel">

              <Suspense
                fallback={
                  <div className="start-map-loading">
                    地図を読み込んでいます...
                  </div>
                }
              >
                <StartLocationMap
                  selected={mapLocation}
                  onSelect={setMapLocation}
                />
              </Suspense>

              {mapLocation ? (
                <div className="start-location-success">
                  <strong>出発地点を選択済み</strong>

                  <small>
                    {mapLocation.latitude.toFixed(5)}
                    {" / "}
                    {mapLocation.longitude.toFixed(5)}
                  </small>
                </div>
              ) : (
                <p className="search-note">
                  地図をタップして出発地点を指定
                </p>
              )}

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
          disabled={
            (locationType === "gps" ||
              locationType === "map") &&
            !startLocation
          }
          onClick={() => {
            navigate("/calculating", {
              state: {
                targetBody,
                locationType,
                locationName,
                startLocation,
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

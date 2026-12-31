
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
import MoonDayPanel from "../components/MoonDayPanel";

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
    useState<LocationType>(previousConditions?.locationType ?? "gps");

  const [locationName, setLocationName] =
    useState<string>(previousConditions?.locationName ?? "");

  const [gpsLocation, setGpsLocation] =
    useState<StartCoordinates | null>(
      previousConditions?.locationType === "gps" ? previousConditions.startLocation : null
    );

  const [mapLocation, setMapLocation] =
    useState<StartCoordinates | null>(
      previousConditions?.locationType === "map" ? previousConditions.startLocation : null
    );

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

  const [cycle, setCycle] = useState<boolean>(previousConditions?.cycle ?? true);
  const [train, setTrain] = useState<boolean>(previousConditions?.train ?? true);

  // 地点の時刻に合わせて、端末のタイムゾーンにかかわらず日本時間で入力する。
  const [localNow] = useState(() => new Date(Date.now() + 9 * 3600_000).toISOString());
  const [date, setDate] = useState<string>(previousConditions?.date ?? localNow.slice(0, 10));
  const [time, setTime] = useState<string>(previousConditions?.time ?? localNow.slice(11, 16));
  const [prepTime, setPrepTime] = useState<number>(previousConditions?.prepTime ?? 15);

  function getHint() {
    if (locationType === "gps" && !gpsLocation) return "「現在地を取得」を押すか、別の出発方法を選んでください";
    if (locationType === "map" && !mapLocation) return "地図で出発地点を選んでください";
    if (locationType === "search" && !locationName.trim()) return "駅名や施設名を入力してください";
    if (!date || !time) return "出発日と時刻を入力してください";
    return "";
  }
  const hint = getHint();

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
      label: "駅名・施設名を入力",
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
        <span className="step-index">1 / 3</span>
      </header>

      <div className="search-content">


        {/* 撮影対象 */}

        <section className="search-section">
          <h2>撮影するもの</h2>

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
                    : "現在地を取得"}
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
              aria-label="出発する駅名・施設名"
              placeholder="例　桜木町駅"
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
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="13" cy="4" r="2" /><path d="m10 22 2-6-2-3 2-5 3 3 3 1M8 11l4-3m0 8 4 1 2 5" /></svg>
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
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="5" cy="17" r="3.5" /><circle cx="19" cy="17" r="3.5" /><path d="m5 17 4-7 4 7H5m8 0 3-7 3 7M8 8h3m4 0h2" /></svg>
              <span>シェアサイクル</span>
              <small>{cycle ? "使う" : "使わない"}</small>
            </button>

            <button
              type="button"
              className={`transport-option ${
                train ? "selected" : ""
              }`}
              aria-pressed={train}
              onClick={() => setTrain(!train)}
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="5" y="3" width="14" height="15" rx="3" /><path d="M5 11h14M8 21l2-3m6 3-2-3M8 15h.01M16 15h.01" /></svg>
              <span>鉄道</span>
              <small>{train ? "使う" : "使わない"}</small>
            </button>

          </div>
        </section>

        {/* 出発日時 */}

        <section className="search-section">
          <h2>出発日時（日本時間）</h2>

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

        {targetBody === "moon" && date && (
          <MoonDayPanel
            date={date}
            time={time}
          />
        )}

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
        {hint && <p className="search-footer-hint" role="status">{hint}</p>}
        <button
          type="button"
          className="search-submit-button"
          disabled={Boolean(hint)}
          onClick={() => {
            void navigate("/calculating", {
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
          撮影プランを確認する　→
        </button>
      </footer>

    </main>
  );
}

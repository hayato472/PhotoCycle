
import {
  useState,
  useEffect,
  useRef,
} from "react";

import type {
  PointerEvent,
  ChangeEvent,
} from "react";

import {
  useNavigate,
  useLocation,
} from "react-router-dom";

import type { Plan } from "../mocks/mockPlans";
import type { ShootingRecord } from "./NavigationPage";

const EMPTY_SHOOTING_RECORDS: ShootingRecord[] = [];

import {
  renderShareCanvas,
  createShareImage,
  downloadShareImage,
  DEFAULT_SHARE_ELEMENTS,
  DEFAULT_PHOTO_SETTINGS,
  SHARE_SIZES,
} from "../utils/shareCanvas";

import type {
  ShareRatio,
  ShareElementId,
  ShareElements,
  PhotoSettings,
  ShareCanvasOptions,
} from "../utils/shareCanvas";

import "../styles/SharePage.css";

// ========================================
// 型定義
// ========================================

type EditorTool =
  | "photo"
  | "position"
  | "color"
  | "ratio";

type IconName =
  | EditorTool
  | "layers"
  | "share"
  | "close"
  | "back";

type DragState = {
  pointerId: number;
  target: "photo" | ShareElementId;
  startX: number;
  startY: number;
  originalX: number;
  originalY: number;
  width: number;
  height: number;
};

// ========================================
// アイコン
// ========================================

function EditorIcon({
  name,
  size = 24,
}: {
  name: IconName;
  size?: number;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {name === "photo" && (
        <>
          <rect
            x="3"
            y="5"
            width="18"
            height="16"
            rx="2"
          />
          <circle cx="8.5" cy="10" r="2" />
          <path d="M3 17l5-4 4 4 4-5 5 6" />
          <path d="M18 1v6M15 4h6" />
        </>
      )}

      {name === "position" && (
        <>
          <path d="M12 2v20M2 12h20" />
          <path d="M9 5l3-3 3 3" />
          <path d="M9 19l3 3 3-3" />
          <path d="M5 9l-3 3 3 3" />
          <path d="M19 9l3 3-3 3" />
        </>
      )}

      {name === "color" && (
        <>
          <path d="M12 3a9 9 0 1 0 0 18h1.5a2 2 0 0 0 1.5-3.3c-.7-.8-.2-2.2 1-2.2H18a3 3 0 0 0 3-3C21 7 17 3 12 3Z" />
          <circle cx="7.5" cy="10" r="1" />
          <circle cx="11" cy="7" r="1" />
          <circle cx="16" cy="8" r="1" />
          <circle cx="7" cy="15" r="1" />
        </>
      )}

      {name === "ratio" && (
        <>
          <path d="M6 2v14a2 2 0 0 0 2 2h14" />
          <path d="M2 6h14a2 2 0 0 1 2 2v14" />
        </>
      )}

      {name === "layers" && (
        <>
          <path d="M12 3l9 5-9 5-9-5 9-5Z" />
          <path d="M3 12l9 5 9-5" />
          <path d="M3 16l9 5 9-5" />
        </>
      )}

      {name === "share" && (
        <>
          <circle cx="18" cy="5" r="3" />
          <circle cx="6" cy="12" r="3" />
          <circle cx="18" cy="19" r="3" />
          <path d="M8.6 10.5l6.8-4" />
          <path d="M8.6 13.5l6.8 4" />
        </>
      )}

      {name === "close" && (
        <path d="M6 6l12 12M18 6L6 18" />
      )}

      {name === "back" && (
        <path d="M19 12H5M12 5l-7 7 7 7" />
      )}
    </svg>
  );
}

// ========================================
// 編集項目
// ========================================

const editorTools: {
  id: EditorTool;
  label: string;
}[] = [
  { id: "photo", label: "写真" },
  { id: "position", label: "配置" },
  { id: "color", label: "カラー" },
  { id: "ratio", label: "比率" },
];

const elementLabels: Record<
  ShareElementId,
  string
> = {
  distance: "移動距離",
  duration: "経過時間",
  route: "ルート・撮影地点",
  logo: "PhotoCycleロゴ",
};

const colors = [
  "#FFFFFF",
  "#10151D",
  "#ACA3C4",
  "#E5BE86",
  "#83BBA3",
  "#90C8F0",
];

const ratios: ShareRatio[] = [
  "9:16",
  "4:5",
  "1:1",
];

function createDefaultElements(): ShareElements {
  return {
    distance: {
      ...DEFAULT_SHARE_ELEMENTS.distance,
    },
    duration: {
      ...DEFAULT_SHARE_ELEMENTS.duration,
    },
    route: {
      ...DEFAULT_SHARE_ELEMENTS.route,
    },
    logo: {
      ...DEFAULT_SHARE_ELEMENTS.logo,
    },
  };
}

// ========================================
// メイン画面
// ========================================

export default function SharePage() {
  const navigate = useNavigate();
  const location = useLocation();

  const session = location.state;

  const plan: Plan | undefined =
    session?.completedPlan;

  const shootingRecords: ShootingRecord[] =
    session?.shootingRecords ?? EMPTY_SHOOTING_RECORDS;

  const elapsedMinutes: number | null =
    session?.elapsedMinutes ?? null;

  // 実際の移動距離は未取得

  const distanceKm: number | null = null;

  const canvasRef =
    useRef<HTMLCanvasElement>(null);

  const fileInputRef =
    useRef<HTMLInputElement>(null);

  const dragRef =
    useRef<DragState | null>(null);

  const photoLoadId = useRef(0);

  const [photo, setPhoto] =
    useState<HTMLImageElement | null>(null);

  const [photoSettings, setPhotoSettings] =
    useState<PhotoSettings>({
      ...DEFAULT_PHOTO_SETTINGS,
    });

  const [ratio, setRatio] =
    useState<ShareRatio>("9:16");

  const [elements, setElements] =
    useState<ShareElements>(
      createDefaultElements
    );

  const [activeTool, setActiveTool] =
    useState<EditorTool | null>(null);

  const [selectedElement, setSelectedElement] =
    useState<ShareElementId>("route");

  const [showPins, setShowPins] =
    useState(true);

  const [showStopNames, setShowStopNames] =
    useState(false);

  const [showShootingTime, setShowShootingTime] =
    useState(true);

  const [showCoordinates, setShowCoordinates] =
    useState(true);

  const [isExporting, setIsExporting] =
    useState(false);

  const [message, setMessage] =
    useState("");

  const [error, setError] =
    useState("");

  const availableElements: ShareElementId[] = [
    ...(distanceKm !== null
      ? ["distance" as const]
      : []),
    "duration",
    "route",
    "logo",
  ];

  // ========================================
  // プレビューの更新
  // ========================================

  useEffect(() => {
    if (!canvasRef.current || !plan) {
      return;
    }

    try {
      renderShareCanvas(canvasRef.current, {
        ratio,
        photo,
        photoSettings,
        elements,
        plan,
        elapsedMinutes,
        distanceKm,
        showPins,
        showStopNames,
        shootingRecords,
        showShootingTime,
        showCoordinates,
        transparent: false,
      });
    } catch {
      setError(
        "プレビューの描画に失敗しました。"
      );
    }
  }, [
    ratio,
    photo,
    photoSettings,
    elements,
    plan,
    elapsedMinutes,
    distanceKm,
    showPins,
    showStopNames,
    shootingRecords,
    showShootingTime,
    showCoordinates,
  ]);

  // ========================================
  // 背景写真の読み込み
  // ========================================

  function handlePhotoChange(
    event: ChangeEvent<HTMLInputElement>
  ) {
    const file = event.target.files?.[0];

    event.target.value = "";

    if (!file) return;

    setError("");
    setMessage("");

    if (!file.type.startsWith("image/")) {
      setError(
        "画像ファイルを選択してください。"
      );
      return;
    }

    const loadId = ++photoLoadId.current;

    const url =
      URL.createObjectURL(file);

    const image = new Image();

    image.onload = () => {
      URL.revokeObjectURL(url);

      if (loadId !== photoLoadId.current) {
        return;
      }

      setPhoto(image);

      setPhotoSettings({
        ...DEFAULT_PHOTO_SETTINGS,
      });

      setActiveTool("photo");
    };

    image.onerror = () => {
      URL.revokeObjectURL(url);

      if (loadId !== photoLoadId.current) {
        return;
      }

      setError(
        "画像を読み込めませんでした。"
      );
    };

    image.src = url;
  }

  function removePhoto() {
    photoLoadId.current++;

    setPhoto(null);

    setPhotoSettings({
      ...DEFAULT_PHOTO_SETTINGS,
    });
  }

  // ========================================
  // 編集対象の更新
  // ========================================

  function updateElement(
    id: ShareElementId,
    changes: Partial<
      ShareElements[ShareElementId]
    >
  ) {
    setElements((previous) => ({
      ...previous,
      [id]: {
        ...previous[id],
        ...changes,
      },
    }));
  }

  function toggleTool(tool: EditorTool) {
    setActiveTool((previous) =>
      previous === tool ? null : tool
    );
  }

  // ========================================
  // ドラッグ操作
  // ========================================

  function handlePointerDown(
    event: PointerEvent<HTMLCanvasElement>
  ) {
    if (
      activeTool !== "photo" &&
      activeTool !== "position"
    ) {
      return;
    }

    if (
      activeTool === "photo" &&
      !photo
    ) {
      return;
    }

    if (
      activeTool === "position" &&
      !elements[selectedElement].visible
    ) {
      return;
    }

    const target =
      activeTool === "photo"
        ? "photo"
        : selectedElement;

    const original =
      target === "photo"
        ? photoSettings
        : elements[target];

    const rect =
      event.currentTarget.getBoundingClientRect();

    if (!rect.width || !rect.height) {
      return;
    }

    dragRef.current = {
      pointerId: event.pointerId,
      target,
      startX: event.clientX,
      startY: event.clientY,
      originalX: original.x,
      originalY: original.y,
      width: rect.width,
      height: rect.height,
    };

    event.currentTarget.setPointerCapture(
      event.pointerId
    );
  }

  function handlePointerMove(
    event: PointerEvent<HTMLCanvasElement>
  ) {
    const drag = dragRef.current;

    if (
      !drag ||
      drag.pointerId !== event.pointerId
    ) {
      return;
    }

    const x =
      drag.originalX +
      (event.clientX - drag.startX) /
        drag.width;

    const y =
      drag.originalY +
      (event.clientY - drag.startY) /
        drag.height;

    if (drag.target === "photo") {
      setPhotoSettings((previous) => ({
        ...previous,
        x: Math.max(-2, Math.min(2, x)),
        y: Math.max(-2, Math.min(2, y)),
      }));

      return;
    }

    updateElement(drag.target, {
      x: Math.max(0.05, Math.min(0.95, x)),
      y: Math.max(0.05, Math.min(0.95, y)),
    });
  }

  function handlePointerEnd(
    event: PointerEvent<HTMLCanvasElement>
  ) {
    if (
      dragRef.current?.pointerId !==
      event.pointerId
    ) {
      return;
    }

    dragRef.current = null;

    if (
      event.currentTarget.hasPointerCapture(
        event.pointerId
      )
    ) {
      event.currentTarget.releasePointerCapture(
        event.pointerId
      );
    }
  }

  // ========================================
  // 編集内容のリセット
  // ========================================

  function resetEditor() {
    setElements(createDefaultElements());

    setPhotoSettings({
      ...DEFAULT_PHOTO_SETTINGS,
    });

    setRatio("9:16");
    setShowPins(true);
    setShowStopNames(false);
    setShowShootingTime(true);
    setShowCoordinates(true);
    setMessage("");
    setError("");
  }

  // ========================================
  // PNG出力設定
  // ========================================

  function getCanvasOptions(
    transparent: boolean
  ): ShareCanvasOptions {
    if (!plan) {
      throw new Error(
        "撮影記録が見つかりません。"
      );
    }

    return {
      ratio,
      photo,
      photoSettings,
      elements,
      plan,
      elapsedMinutes,
      distanceKm,
      showPins,
      showStopNames,
      shootingRecords,
      showShootingTime,
      showCoordinates,
      transparent,
    };
  }

  // ========================================
  // 背景透過PNGの保存
  // ========================================

  async function handleTransparentSave() {
    if (isExporting) return;

    setIsExporting(true);
    setError("");
    setMessage("");

    try {
      const blob = await createShareImage(
        getCanvasOptions(true)
      );

      downloadShareImage(
        blob,
        "PhotoCycle-transparent.png"
      );

      setMessage(
        "背景透過PNGのダウンロードを開始しました。"
      );
    } catch {
      setError(
        "背景透過PNGの生成に失敗しました。"
      );
    } finally {
      setIsExporting(false);
    }
  }

  // ========================================
  // 合成画像の保存
  // ========================================

  async function handleSave() {
    if (isExporting) return;

    setIsExporting(true);
    setError("");
    setMessage("");

    try {
      const blob = await createShareImage(
        getCanvasOptions(false)
      );

      downloadShareImage(
        blob,
        "PhotoCycle.png"
      );

      setMessage(
        "画像のダウンロードを開始しました。"
      );
    } catch {
      setError(
        "画像の保存に失敗しました。"
      );
    } finally {
      setIsExporting(false);
    }
  }

  // ========================================
  // SNS共有
  // ========================================

  async function handleShare() {
    if (isExporting) return;

    setIsExporting(true);
    setError("");
    setMessage("");

    try {
      const blob = await createShareImage(
        getCanvasOptions(false)
      );

      const file = new File(
        [blob],
        "PhotoCycle.png",
        { type: "image/png" }
      );

      const shareData = {
        files: [file],
      };

      if (
        typeof navigator.share === "function" &&
        typeof navigator.canShare === "function" &&
        navigator.canShare(shareData)
      ) {
        try {
          await navigator.share(shareData);

          setMessage(
            "共有処理が完了しました。"
          );
        } catch (shareError) {
          if (
            shareError instanceof DOMException &&
            shareError.name === "AbortError"
          ) {
            return;
          }

          downloadShareImage(
            blob,
            "PhotoCycle.png"
          );

          setMessage(
            "直接共有できなかったため、画像を保存します。"
          );
        }
      } else {
        downloadShareImage(
          blob,
          "PhotoCycle.png"
        );

        setMessage(
          "画像を保存してSNSから投稿してください。"
        );
      }
    } catch {
      setError(
        "共有画像の生成に失敗しました。"
      );
    } finally {
      setIsExporting(false);
    }
  }

  // ========================================
  // 撮影完了画面に戻る
  // ========================================

  function handleBack() {
    navigate("/completion", {
      state: session,
      replace: true,
    });
  }

  // ========================================
  // 撮影記録がない場合
  // ========================================

  if (!plan || plan.stops.length === 0) {
    return (
      <main className="share-page">
        <div className="share-empty">
          <h1>
            撮影記録が見つかりません
          </h1>

          <p>
            撮影完了画面から
            画像編集を開始してください。
          </p>

          <button
            type="button"
            className="share-primary-button"
            onClick={() => navigate("/")}
          >
            ホームに戻る
          </button>
        </div>
      </main>
    );
  }

  // ========================================
  // 画面表示
  // ========================================

  return (
    <main className="share-page">

      {/* ヘッダー */}

      <header className="share-header">
        <button
          type="button"
          className="share-back-button"
          aria-label="撮影完了画面に戻る"
          onClick={handleBack}
        >
          <EditorIcon name="back" />
        </button>

        <h1>SNS投稿画像を作成</h1>

        <button
          type="button"
          className="share-reset-button"
          onClick={resetEditor}
        >
          リセット
        </button>
      </header>

      <div className="share-content">

        {/* 大きな画像プレビュー */}

        <section className="share-preview-section">
          <div
            className="share-preview"
            style={{
              aspectRatio:
                `${SHARE_SIZES[ratio].width} / ${SHARE_SIZES[ratio].height}`,
            }}
          >
            <canvas
              ref={canvasRef}
              className={`share-canvas ${
                activeTool === "photo" ||
                activeTool === "position"
                  ? "is-draggable"
                  : ""
              }`}
              aria-label="SNS投稿画像のプレビュー"
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerEnd}
              onPointerCancel={handlePointerEnd}
              onLostPointerCapture={() => {
                dragRef.current = null;
              }}
            />

            {!photo && (
              <button
                type="button"
                className="share-photo-placeholder"
                onClick={() =>
                  fileInputRef.current?.click()
                }
              >
                <EditorIcon
                  name="photo"
                  size={30}
                />

                <span>
                  背景写真を選択
                </span>
              </button>
            )}
          </div>

          <p className="share-preview-note">
            ルートは撮影地点間の仮の接続線です。
            実際の移動軌跡ではありません。
            時刻は撮影完了時刻、座標はプラン上の地点座標です。
          </p>
        </section>

        {/* 画像ファイル選択 */}

        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          hidden
          onChange={handlePhotoChange}
        />

        {/* 編集ツール */}

        <section className="share-tools-section">
          <h2>編集ツール</h2>

          <div className="share-tools-grid">
            {editorTools.map((tool) => (
              <button
                type="button"
                key={tool.id}
                className={`share-tool-button ${
                  activeTool === tool.id
                    ? "selected"
                    : ""
                }`}
                aria-pressed={
                  activeTool === tool.id
                }
                onClick={() =>
                  toggleTool(tool.id)
                }
              >
                <EditorIcon
                  name={tool.id}
                  size={26}
                />

                <span>{tool.label}</span>
              </button>
            ))}
          </div>
        </section>

        {/* 背景透過PNG */}

        <button
          type="button"
          className="share-transparent-button"
          disabled={isExporting}
          onClick={handleTransparentSave}
        >
          <EditorIcon name="layers" />

          <span>
            背景透過PNGで保存
          </span>

          <span className="share-chevron">
            ›
          </span>
        </button>

        {/* 処理結果 */}

        {message && (
          <p
            className="share-message"
            role="status"
          >
            {message}
          </p>
        )}

        {error && (
          <p
            className="share-error"
            role="alert"
          >
            {error}
          </p>
        )}

      </div>

      {/* 編集パネル */}

      {activeTool && (
        <section className="share-editor-panel">

          <div className="share-panel-handle" />

          <div className="share-panel-header">
            <h2>
              {
                editorTools.find(
                  (tool) =>
                    tool.id === activeTool
                )?.label
              }
              編集
            </h2>

            <button
              type="button"
              className="share-panel-close"
              aria-label="編集パネルを閉じる"
              onClick={() =>
                setActiveTool(null)
              }
            >
              <EditorIcon name="close" />
            </button>
          </div>

          {/* 写真編集 */}

          {activeTool === "photo" && (
            <div className="share-panel-content">

              <button
                type="button"
                className="share-secondary-button"
                onClick={() =>
                  fileInputRef.current?.click()
                }
              >
                <EditorIcon name="photo" />

                {photo
                  ? "写真を変更する"
                  : "写真を選択する"}
              </button>

              {photo && (
                <>
                  <div className="share-slider-group">
                    <label htmlFor="photo-scale">
                      写真の拡大・縮小

                      <strong>
                        {Math.round(
                          photoSettings.scale * 100
                        )}
                        %
                      </strong>
                    </label>

                    <input
                      id="photo-scale"
                      type="range"
                      min="1"
                      max="3"
                      step="0.01"
                      value={photoSettings.scale}
                      onChange={(event) =>
                        setPhotoSettings(
                          (previous) => ({
                            ...previous,
                            scale: Number(
                              event.target.value
                            ),
                          })
                        )
                      }
                    />
                  </div>

                  <p className="share-panel-note">
                    プレビュー上をドラッグすると、
                    写真の表示位置を変更できます。
                  </p>

                  <button
                    type="button"
                    className="share-text-button"
                    onClick={removePhoto}
                  >
                    背景写真を削除
                  </button>
                </>
              )}

            </div>
          )}

          {/* 配置編集 */}

          {activeTool === "position" && (
            <div className="share-panel-content">

              <label
                className="share-field-label"
                htmlFor="position-target"
              >
                編集対象
              </label>

              <select
                id="position-target"
                className="share-select"
                value={selectedElement}
                onChange={(event) =>
                  setSelectedElement(
                    event.target.value as ShareElementId
                  )
                }
              >
                {availableElements.map((id) => (
                  <option
                    key={id}
                    value={id}
                  >
                    {elementLabels[id]}
                  </option>
                ))}
              </select>

              <div className="share-slider-group">
                <label htmlFor="element-scale">
                  拡大・縮小

                  <strong>
                    {Math.round(
                      elements[selectedElement]
                        .scale * 100
                    )}
                    %
                  </strong>
                </label>

                <input
                  id="element-scale"
                  type="range"
                  min="0.4"
                  max="1.8"
                  step="0.01"
                  value={
                    elements[selectedElement]
                      .scale
                  }
                  onChange={(event) =>
                    updateElement(
                      selectedElement,
                      {
                        scale: Number(
                          event.target.value
                        ),
                      }
                    )
                  }
                />
              </div>

              <p className="share-panel-note">
                プレビュー上をドラッグすると、
                選択した要素が移動します。
              </p>

              <div className="share-visibility-list">

                {availableElements.map((id) => (
                  <label
                    className="share-toggle-row"
                    key={id}
                  >
                    <span>
                      {elementLabels[id]}
                    </span>

                    <input
                      type="checkbox"
                      className="share-switch"
                      checked={
                        elements[id].visible
                      }
                      onChange={(event) =>
                        updateElement(id, {
                          visible:
                            event.target.checked,
                        })
                      }
                    />
                  </label>
                ))}

                <label className="share-toggle-row">
                  <span>
                    カメラピン
                  </span>

                  <input
                    type="checkbox"
                    className="share-switch"
                    checked={showPins}
                    onChange={(event) =>
                      setShowPins(
                        event.target.checked
                      )
                    }
                  />
                </label>

                <label className="share-toggle-row">
                  <span>
                    撮影地点名
                  </span>

                  <input
                    type="checkbox"
                    className="share-switch"
                    checked={showStopNames}
                    onChange={(event) =>
                      setShowStopNames(
                        event.target.checked
                      )
                    }
                  />
                </label>

                <label className="share-toggle-row">
                  <span>撮影完了時刻</span>

                  <input
                    type="checkbox"
                    className="share-switch"
                    checked={showShootingTime}
                    onChange={(event) =>
                      setShowShootingTime(
                        event.target.checked
                      )
                    }
                  />
                </label>

                <label className="share-toggle-row">
                  <span>緯度・経度</span>

                  <input
                    type="checkbox"
                    className="share-switch"
                    checked={showCoordinates}
                    onChange={(event) =>
                      setShowCoordinates(
                        event.target.checked
                      )
                    }
                  />
                </label>

                <p className="share-panel-note">
                  時刻は撮影完了ボタンを押した時刻です。
                  座標はプラン上の撮影地点座標です。
                  公開したくない情報は非表示にできます。
                </p>

              </div>

            </div>
          )}

          {/* カラー編集 */}

          {activeTool === "color" && (
            <div className="share-panel-content">

              <label
                className="share-field-label"
                htmlFor="color-target"
              >
                色を変更する要素
              </label>

              <select
                id="color-target"
                className="share-select"
                value={selectedElement}
                onChange={(event) =>
                  setSelectedElement(
                    event.target.value as ShareElementId
                  )
                }
              >
                {availableElements.map((id) => (
                  <option
                    key={id}
                    value={id}
                  >
                    {elementLabels[id]}
                  </option>
                ))}
              </select>

              <div className="share-color-palette">
                {colors.map((color) => (
                  <button
                    type="button"
                    key={color}
                    className={`share-color-button ${
                      elements[selectedElement]
                        .color === color
                        ? "selected"
                        : ""
                    }`}
                    style={{
                      backgroundColor: color,
                    }}
                    aria-label={`色 ${color}`}
                    aria-pressed={
                      elements[selectedElement]
                        .color === color
                    }
                    onClick={() =>
                      updateElement(
                        selectedElement,
                        { color }
                      )
                    }
                  />
                ))}
              </div>

              <label className="share-custom-color">
                <span>好きな色を選択</span>

                <input
                  type="color"
                  value={
                    elements[selectedElement]
                      .color
                  }
                  onChange={(event) =>
                    updateElement(
                      selectedElement,
                      {
                        color: event.target.value,
                      }
                    )
                  }
                />
              </label>

            </div>
          )}

          {/* 画像比率 */}

          {activeTool === "ratio" && (
            <div className="share-panel-content">

              <div className="share-ratio-grid">
                {ratios.map((item) => (
                  <button
                    type="button"
                    key={item}
                    className={`share-ratio-button ${
                      ratio === item
                        ? "selected"
                        : ""
                    }`}
                    aria-pressed={ratio === item}
                    onClick={() => setRatio(item)}
                  >
                    <span className="share-ratio-icon-area">
                      <span
                        className="share-ratio-icon"
                        style={{
                          aspectRatio:
                            `${SHARE_SIZES[item].width} / ${SHARE_SIZES[item].height}`,
                        }}
                      />
                    </span>

                    <strong>{item}</strong>

                    <small>
                      {item === "9:16"
                        ? "ストーリー"
                        : item === "4:5"
                        ? "SNS投稿"
                        : "正方形"}
                    </small>
                  </button>
                ))}
              </div>

              <p className="share-panel-note">
                出力サイズ：
                {SHARE_SIZES[ratio].width}
                ×
                {SHARE_SIZES[ratio].height}
                px
              </p>

            </div>
          )}

          <button
            type="button"
            className="share-primary-button"
            onClick={() =>
              setActiveTool(null)
            }
          >
            編集完了
          </button>

        </section>
      )}

      {/* 下部固定ボタン */}

      {!activeTool && (
        <footer className="share-footer">

          <button
            type="button"
            className="share-primary-button"
            disabled={isExporting}
            onClick={handleShare}
          >
            <EditorIcon name="share" />

            {isExporting
              ? "画像を生成しています..."
              : "画像を保存・シェア"}
          </button>

          <button
            type="button"
            className="share-text-button"
            disabled={isExporting}
            onClick={handleSave}
          >
            端末に画像を保存
          </button>

        </footer>
      )}

    </main>
  );
}


import type { Plan } from "../mocks/mockPlans";
import type { ShootingRecord } from "../pages/NavigationPage";

// ========================================
// 型定義
// ========================================

export type ShareRatio = "9:16" | "4:5" | "1:1";

export type ShareElementId =
  | "distance"
  | "duration"
  | "route"
  | "logo";

export type ShareElement = {
  x: number;
  y: number;
  scale: number;
  color: string;
  visible: boolean;
};

export type ShareElements = Record<
  ShareElementId,
  ShareElement
>;

export type PhotoSettings = {
  x: number;
  y: number;
  scale: number;
};

export type ShareCanvasOptions = {
  ratio: ShareRatio;
  photo: HTMLImageElement | null;
  photoSettings: PhotoSettings;
  elements: ShareElements;
  plan: Plan;
  elapsedMinutes: number | null;
  distanceKm: number | null;
  showPins: boolean;
  showStopNames: boolean;

  // 撮影記録の追加

  shootingRecords?: ShootingRecord[];
  showShootingTime?: boolean;
  showCoordinates?: boolean;

  transparent: boolean;
};

type LabelBounds = {
  x: number;
  y: number;
  width: number;
  height: number;
};

// ========================================
// 初期設定
// ========================================

export const SHARE_SIZES: Record<
  ShareRatio,
  { width: number; height: number }
> = {
  "9:16": {
    width: 1080,
    height: 1920,
  },
  "4:5": {
    width: 1080,
    height: 1350,
  },
  "1:1": {
    width: 1080,
    height: 1080,
  },
};

export const DEFAULT_PHOTO_SETTINGS: PhotoSettings = {
  x: 0,
  y: 0,
  scale: 1,
};

export const DEFAULT_SHARE_ELEMENTS: ShareElements = {
  distance: {
    x: 0.5,
    y: 0.22,
    scale: 1,
    color: "#FFFFFF",
    visible: true,
  },

  duration: {
    x: 0.5,
    y: 0.38,
    scale: 1,
    color: "#FFFFFF",
    visible: true,
  },

  route: {
    x: 0.5,
    y: 0.55,
    scale: 1,
    color: "#ACA3C4",
    visible: true,
  },

  logo: {
    x: 0.5,
    y: 0.72,
    scale: 1,
    color: "#FFFFFF",
    visible: true,
  },
};

// ========================================
// 経過時間の整形
// ========================================

function formatDuration(
  minutes: number | null
): string {
  if (
    minutes === null ||
    !Number.isFinite(minutes) ||
    minutes < 0
  ) {
    return "";
  }

  if (minutes < 1) {
    return "<1m";
  }

  const hours = Math.floor(minutes / 60);
  const remaining = Math.floor(minutes % 60);

  if (hours === 0) {
    return `${remaining}m`;
  }

  return `${hours}h ${remaining}m`;
}

// ========================================
// 撮影完了時刻の整形
// ========================================

function formatShootingTime(
  completedAt?: string
): string {
  if (!completedAt) return "";

  const date = new Date(completedAt);

  if (!Number.isFinite(date.getTime())) {
    return "";
  }

  return date.toLocaleTimeString("ja-JP", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: "Asia/Tokyo",
  });
}

// ========================================
// 緯度・経度の整形
// ========================================

function formatLatitude(
  latitude: number
): string {
  return (
    `${Math.abs(latitude).toFixed(4)}° ` +
    `${latitude >= 0 ? "N" : "S"}`
  );
}

function formatLongitude(
  longitude: number
): string {
  return (
    `${Math.abs(longitude).toFixed(4)}° ` +
    `${longitude >= 0 ? "E" : "W"}`
  );
}

// ========================================
// 背景写真の描画
// ========================================

function drawPhoto(
  ctx: CanvasRenderingContext2D,
  photo: HTMLImageElement,
  width: number,
  height: number,
  settings: PhotoSettings
) {
  if (
    photo.naturalWidth === 0 ||
    photo.naturalHeight === 0
  ) {
    return;
  }

  const coverScale = Math.max(
    width / photo.naturalWidth,
    height / photo.naturalHeight
  );

  const scale =
    coverScale * Math.max(1, settings.scale);

  const imageWidth =
    photo.naturalWidth * scale;

  const imageHeight =
    photo.naturalHeight * scale;

  const maxOffsetX =
    (imageWidth - width) / 2;

  const maxOffsetY =
    (imageHeight - height) / 2;

  const offsetX = Math.max(
    -maxOffsetX,
    Math.min(maxOffsetX, settings.x * width)
  );

  const offsetY = Math.max(
    -maxOffsetY,
    Math.min(maxOffsetY, settings.y * height)
  );

  const x =
    (width - imageWidth) / 2 + offsetX;

  const y =
    (height - imageHeight) / 2 + offsetY;

  ctx.drawImage(
    photo,
    x,
    y,
    imageWidth,
    imageHeight
  );
}

// ========================================
// 距離・経過時間の描画
// ========================================

function drawMetric(
  ctx: CanvasRenderingContext2D,
  label: string,
  value: string,
  element: ShareElement,
  width: number,
  height: number
) {
  if (!element.visible || !value) return;

  ctx.save();

  ctx.translate(
    element.x * width,
    element.y * height
  );

  ctx.scale(
    element.scale,
    element.scale
  );

  ctx.fillStyle = element.color;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  ctx.font =
    "500 38px Arial, sans-serif";

  ctx.fillText(label, 0, -72);

  ctx.font =
    "700 132px Arial, sans-serif";

  ctx.fillText(value, 0, 25);

  ctx.restore();
}

// ========================================
// 撮影地点のカメラピン
// ========================================

function drawCameraPin(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  color: string
) {
  ctx.save();

  ctx.translate(x, y);

  ctx.fillStyle = color;

  ctx.beginPath();

  ctx.moveTo(0, 0);

  ctx.bezierCurveTo(
    -10, -13,
    -30, -30,
    -30, -48
  );

  ctx.arc(
    0,
    -48,
    30,
    Math.PI,
    0
  );

  ctx.bezierCurveTo(
    30, -30,
    10, -13,
    0, 0
  );

  ctx.closePath();
  ctx.fill();

  // カメラ本体

  ctx.fillStyle = "#10151D";

  ctx.fillRect(
    -17,
    -58,
    34,
    23
  );

  ctx.fillRect(
    -7,
    -63,
    14,
    6
  );

  // レンズ

  ctx.strokeStyle = color;
  ctx.lineWidth = 3;

  ctx.beginPath();

  ctx.arc(
    0,
    -46,
    7,
    0,
    Math.PI * 2
  );

  ctx.stroke();

  ctx.restore();
}

// ========================================
// ラベル同士の重なり判定
// ========================================

function overlaps(
  a: LabelBounds,
  b: LabelBounds
): boolean {
  const margin = 12;

  return (
    a.x < b.x + b.width + margin &&
    a.x + a.width + margin > b.x &&
    a.y < b.y + b.height + margin &&
    a.y + a.height + margin > b.y
  );
}

// ========================================
// 撮影地点の情報ラベル
// ========================================

function drawStopLabel(
  ctx: CanvasRenderingContext2D,
  point: {
    x: number;
    y: number;
    name: string;
    latitude: number;
    longitude: number;
  },
  record: ShootingRecord | undefined,
  showStopNames: boolean,
  showShootingTime: boolean,
  showCoordinates: boolean,
  occupiedLabels: LabelBounds[],
  visibleArea: LabelBounds
) {
  const lines: {
    text: string;
    font: string;
    height: number;
  }[] = [];

  // 撮影完了時刻

  if (showShootingTime && record) {
    const time = formatShootingTime(
      record.completedAt
    );

    if (time) {
      lines.push({
        text: time,
        font: "700 36px Arial, sans-serif",
        height: 44,
      });
    }
  }

  // 撮影地点名

  if (showStopNames) {
    lines.push({
      text: point.name,
      font: "600 28px sans-serif",
      height: 36,
    });
  }

  // 緯度・経度

  if (showCoordinates) {
    const latitude =
      record?.latitude ?? point.latitude;

    const longitude =
      record?.longitude ?? point.longitude;

    if (
      Number.isFinite(latitude) &&
      Number.isFinite(longitude)
    ) {
      lines.push({
        text: formatLatitude(latitude),
        font: "500 26px Arial, sans-serif",
        height: 33,
      });

      lines.push({
        text: formatLongitude(longitude),
        font: "500 26px Arial, sans-serif",
        height: 33,
      });
    }
  }

  if (lines.length === 0) return;

  ctx.save();

  // 文字列の描画範囲を計算

  const labelWidth = Math.max(
    ...lines.map((line) => {
      ctx.font = line.font;

      return ctx.measureText(line.text).width;
    })
  ) + 8;

  const labelHeight =
    lines.reduce(
      (sum, line) => sum + line.height,
      0
    ) + 8;

  // ピンの右・左・下・上を候補にする

  const candidates: LabelBounds[] = [
    {
      x: point.x + 42,
      y: point.y - 65,
      width: labelWidth,
      height: labelHeight,
    },
    {
      x: point.x - labelWidth - 42,
      y: point.y - 65,
      width: labelWidth,
      height: labelHeight,
    },
    {
      x: point.x - labelWidth / 2,
      y: point.y + 24,
      width: labelWidth,
      height: labelHeight,
    },
    {
      x: point.x - labelWidth / 2,
      y: point.y - labelHeight - 90,
      width: labelWidth,
      height: labelHeight,
    },
  ];

  function fitsInside(
    candidate: LabelBounds
  ): boolean {
    return (
      candidate.x >= visibleArea.x &&
      candidate.y >= visibleArea.y &&
      candidate.x + candidate.width <=
        visibleArea.x + visibleArea.width &&
      candidate.y + candidate.height <=
        visibleArea.y + visibleArea.height
    );
  }

  // 重ならず、画像内に収まる配置を優先

  const selected =
    candidates.find(
      (candidate) =>
        fitsInside(candidate) &&
        !occupiedLabels.some(
          (existing) =>
            overlaps(candidate, existing)
        )
    ) ??
    candidates.find(fitsInside) ??
    candidates[0];

  // 画像外へのはみ出しを抑える

  const bounds: LabelBounds = {
    ...selected,

    x: Math.max(
      visibleArea.x,
      Math.min(
        selected.x,
        visibleArea.x +
          visibleArea.width -
          labelWidth
      )
    ),

    y: Math.max(
      visibleArea.y,
      Math.min(
        selected.y,
        visibleArea.y +
          visibleArea.height -
          labelHeight
      )
    ),
  };

  occupiedLabels.push(bounds);

  // 背景写真に重なっても読みやすくする

  ctx.fillStyle = "#FFFFFF";
  ctx.textAlign = "left";
  ctx.textBaseline = "top";

  ctx.shadowColor = "rgba(0, 0, 0, 0.85)";
  ctx.shadowBlur = 8;
  ctx.shadowOffsetX = 1;
  ctx.shadowOffsetY = 2;

  let textY = bounds.y + 4;

  for (const line of lines) {
    ctx.font = line.font;

    ctx.fillText(
      line.text,
      bounds.x + 4,
      textY
    );

    textY += line.height;
  }

  ctx.restore();
}

// ========================================
// 撮影地点・ルートの描画
// ========================================

function drawRoute(
  ctx: CanvasRenderingContext2D,
  plan: Plan,
  element: ShareElement,
  width: number,
  height: number,
  showPins: boolean,
  showStopNames: boolean,
  shootingRecords: ShootingRecord[],
  showShootingTime: boolean,
  showCoordinates: boolean
) {
  if (
    !element.visible ||
    plan.stops.length === 0
  ) {
    return;
  }

  // 緯度経度を平面座標に変換

  const averageLatitude =
    plan.stops.reduce(
      (sum, stop) => sum + stop.latitude,
      0
    ) / plan.stops.length;

  const longitudeCorrection = Math.cos(
    averageLatitude * Math.PI / 180
  );

  const coordinates = plan.stops.map(
    (stop) => ({
      id: stop.id,
      name: stop.name,
      latitude: stop.latitude,
      longitude: stop.longitude,
      x: stop.longitude * longitudeCorrection,
      y: -stop.latitude,
    })
  );

  const minX = Math.min(
    ...coordinates.map((point) => point.x)
  );

  const maxX = Math.max(
    ...coordinates.map((point) => point.x)
  );

  const minY = Math.min(
    ...coordinates.map((point) => point.y)
  );

  const maxY = Math.max(
    ...coordinates.map((point) => point.y)
  );

  const centerX = (minX + maxX) / 2;
  const centerY = (minY + maxY) / 2;

  const rangeX = maxX - minX;
  const rangeY = maxY - minY;

  // 縦横比を維持して描画

  const routeWidth = width * 0.48;
  const routeHeight = height * 0.19;

  const fitScale = Math.min(
    routeWidth / Math.max(rangeX, 0.000001),
    routeHeight / Math.max(rangeY, 0.000001)
  );

  const points = coordinates.map(
    (point) => ({
      ...point,
      x: (point.x - centerX) * fitScale,
      y: (point.y - centerY) * fitScale,
    })
  );

  ctx.save();

  ctx.translate(
    element.x * width,
    element.y * height
  );

  ctx.scale(
    element.scale,
    element.scale
  );

  // プランに存在する区間だけ描画

  ctx.strokeStyle = element.color;
  ctx.lineWidth = 9;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  for (const leg of plan.legs) {
    const from = points.find(
      (point) => point.id === leg.fromStopId
    );

    const to = points.find(
      (point) => point.id === leg.toStopId
    );

    if (!from || !to) continue;

    ctx.beginPath();

    ctx.moveTo(from.x, from.y);
    ctx.lineTo(to.x, to.y);

    ctx.stroke();
  }

  // カメラピン

  if (showPins) {
    for (const point of points) {
      drawCameraPin(
        ctx,
        point.x,
        point.y,
        "#FFFFFF"
      );
    }
  }

  // ルートの座標系における画像表示範囲

  const visibleArea: LabelBounds = {
    x: (20 - element.x * width) /
      element.scale,

    y: (20 - element.y * height) /
      element.scale,

    width: (width - 40) /
      element.scale,

    height: (height - 40) /
      element.scale,
  };

  // カメラピンとの重なりも避ける

  const occupiedLabels: LabelBounds[] =
    showPins
      ? points.map((point) => ({
          x: point.x - 30,
          y: point.y - 78,
          width: 60,
          height: 78,
        }))
      : [];

  // 撮影記録の描画

  for (const point of points) {
    const record = shootingRecords.find(
      (item) => item.stopId === point.id
    );

    drawStopLabel(
      ctx,
      point,
      record,
      showStopNames,
      showShootingTime,
      showCoordinates,
      occupiedLabels,
      visibleArea
    );
  }

  ctx.restore();
}

// ========================================
// PhotoCycleロゴの描画
// ========================================

function drawLogo(
  ctx: CanvasRenderingContext2D,
  element: ShareElement,
  width: number,
  height: number
) {
  if (!element.visible) return;

  ctx.save();

  ctx.translate(
    element.x * width,
    element.y * height
  );

  ctx.scale(
    element.scale,
    element.scale
  );

  ctx.fillStyle = element.color;
  ctx.strokeStyle = element.color;

  ctx.font =
    "700 78px Arial, sans-serif";

  ctx.textAlign = "left";
  ctx.textBaseline = "middle";

  const text = "PhotoCycle";

  const textWidth =
    ctx.measureText(text).width;

  const iconSize = 54;
  const gap = 18;

  const totalWidth =
    iconSize + gap + textWidth;

  const startX = -totalWidth / 2;

  // カメラの絞りを模したアイコン

  ctx.save();

  ctx.translate(
    startX + iconSize / 2,
    0
  );

  ctx.lineWidth = 4;

  ctx.beginPath();

  ctx.arc(
    0,
    0,
    iconSize / 2,
    0,
    Math.PI * 2
  );

  ctx.stroke();

  for (let i = 0; i < 6; i++) {
    const angle =
      i * Math.PI / 3;

    const nextAngle =
      angle + Math.PI / 3;

    ctx.beginPath();

    ctx.moveTo(
      Math.cos(angle) * 26,
      Math.sin(angle) * 26
    );

    ctx.lineTo(
      Math.cos(nextAngle) * 13,
      Math.sin(nextAngle) * 13
    );

    ctx.stroke();
  }

  ctx.restore();

  ctx.fillText(
    text,
    startX + iconSize + gap,
    0
  );

  ctx.restore();
}

// ========================================
// Canvas全体の描画
// ========================================

export function renderShareCanvas(
  canvas: HTMLCanvasElement,
  options: ShareCanvasOptions
) {
  const {
    ratio,
    photo,
    photoSettings,
    elements,
    plan,
    elapsedMinutes,
    distanceKm,
    showPins,
    showStopNames,

    shootingRecords = [],
    showShootingTime = true,
    showCoordinates = true,

    transparent,
  } = options;

  const { width, height } =
    SHARE_SIZES[ratio];

  canvas.width = width;
  canvas.height = height;

  const ctx = canvas.getContext("2d");

  if (!ctx) {
    throw new Error(
      "Canvasを初期化できませんでした。"
    );
  }

  ctx.clearRect(
    0,
    0,
    width,
    height
  );

  // 背景透過時は写真を描画しない

  if (!transparent) {
    ctx.fillStyle = "#10151D";

    ctx.fillRect(
      0,
      0,
      width,
      height
    );

    if (photo) {
      drawPhoto(
        ctx,
        photo,
        width,
        height,
        photoSettings
      );
    }
  }

  // 移動距離

  if (
    distanceKm !== null &&
    Number.isFinite(distanceKm) &&
    distanceKm >= 0
  ) {
    drawMetric(
      ctx,
      "DISTANCE",
      `${distanceKm.toFixed(2)} km`,
      elements.distance,
      width,
      height
    );
  }

  // 経過時間

  drawMetric(
    ctx,
    "DURATION",
    formatDuration(elapsedMinutes),
    elements.duration,
    width,
    height
  );

  // ルートと撮影記録

  drawRoute(
    ctx,
    plan,
    elements.route,
    width,
    height,
    showPins,
    showStopNames,
    shootingRecords,
    showShootingTime,
    showCoordinates
  );

  // PhotoCycleロゴ

  drawLogo(
    ctx,
    elements.logo,
    width,
    height
  );
}

// ========================================
// PNG画像の生成
// ========================================

export function createShareImage(
  options: ShareCanvasOptions
): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const canvas =
      document.createElement("canvas");

    try {
      renderShareCanvas(
        canvas,
        options
      );

      canvas.toBlob(
        (blob) => {
          if (!blob) {
            reject(
              new Error(
                "画像の生成に失敗しました。"
              )
            );

            return;
          }

          resolve(blob);
        },
        "image/png"
      );
    } catch (error) {
      reject(error);
    }
  });
}

// ========================================
// PNG画像の保存
// ========================================

export function downloadShareImage(
  blob: Blob,
  filename = "PhotoCycle.png"
) {
  const url =
    URL.createObjectURL(blob);

  const link =
    document.createElement("a");

  link.href = url;
  link.download = filename;

  document.body.appendChild(link);

  link.click();
  link.remove();

  window.setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 1000);
}

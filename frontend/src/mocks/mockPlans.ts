

export type Composition = "真上" | "間" | "背後" | "横" | "重なり" | "下方";

export type Stop = {
  id: string;
  name: string;
  composition: Composition;
  longitude: number;
  latitude: number;
  arrivalOffset: number;
  shootingMinutes: number;
  reason: string;
  candidateId?: string;
  landmarkId?: string;
  shootingBody?: "sun" | "moon";
  score?: number;
  weatherAvailable?: boolean;
  shootingDateTimeUtc?: string;
  arrivalDateTimeUtc?: string;
  prepMinutes?: number;
  waitMinutes?: number;
  cameraAzimuthDeg?: number;
  cameraAltitudeDeg?: number;
  cameraHeightM?: number;
  accessVerified?: boolean;
};

export type Leg = {
  fromStopId: string;
  toStopId: string;
  mode: "徒歩" | "シェアサイクル" | "鉄道";
  duration: number;
};

export type Plan = {
  id: string;
  title: string;
  description: string;
  duration: number;
  transport: string;
  stops: Stop[];
  legs: Leg[];
  source?: "scored";
  origin?: { latitude: number; longitude: number; name: string };
  routeStartStopId?: string;
  planningStartUtc?: string;
  revision?: string;
  totalWalkMinutes?: number;
  scoreAverage?: number;
  searchTruncated?: boolean;
};

const redBrick = {
  id: "red-brick",
  name: "赤レンガ倉庫",
  composition: "真上" as const,
  longitude: 139.6429,
  latitude: 35.4526,
  shootingMinutes: 15,
  reason: "建物の上方に天体が重なる構図の候補",
};

const osanbashi = {
  id: "osanbashi",
  name: "大さん橋",
  composition: "横" as const,
  longitude: 139.6475,
  latitude: 35.4512,
  shootingMinutes: 15,
  reason: "街並みと天体を横方向に配置する構図の候補",
};

const yamashita = {
  id: "yamashita",
  name: "山下公園",
  composition: "背後" as const,
  longitude: 139.6505,
  latitude: 35.4458,
  shootingMinutes: 15,
  reason: "建物の背後に天体を配置する構図の候補",
};

const nipponMaru = {
  id: "nippon-maru",
  name: "日本丸",
  composition: "間" as const,
  longitude: 139.6328,
  latitude: 35.4535,
  shootingMinutes: 15,
  reason: "建造物の間に天体を配置する構図の候補",
};

export const mockPlans: Plan[] = [
  {
    id: "balance",
    title: "バランス重視",
    description: "撮影地点数と移動時間のバランス",
    duration: 90,
    transport: "徒歩・シェアサイクル",
    stops: [
      { ...redBrick, arrivalOffset: 20 },
      { ...osanbashi, arrivalOffset: 45 },
      { ...yamashita, arrivalOffset: 75 },
    ],
    legs: [
      {
        fromStopId: "red-brick",
        toStopId: "osanbashi",
        mode: "シェアサイクル",
        duration: 10,
      },
      {
        fromStopId: "osanbashi",
        toStopId: "yamashita",
        mode: "徒歩",
        duration: 15,
      },
    ],
  },
  {
    id: "photo",
    title: "撮影重視",
    description: "より多くの撮影地点を巡る",
    duration: 120,
    transport: "徒歩・シェアサイクル・鉄道",
    stops: [
      { ...nipponMaru, arrivalOffset: 20 },
      { ...redBrick, arrivalOffset: 50 },
      { ...osanbashi, arrivalOffset: 75 },
      { ...yamashita, arrivalOffset: 105 },
    ],
    legs: [
      {
        fromStopId: "nippon-maru",
        toStopId: "red-brick",
        mode: "シェアサイクル",
        duration: 15,
      },
      {
        fromStopId: "red-brick",
        toStopId: "osanbashi",
        mode: "シェアサイクル",
        duration: 10,
      },
      {
        fromStopId: "osanbashi",
        toStopId: "yamashita",
        mode: "徒歩",
        duration: 15,
      },
    ],
  },
  {
    id: "short",
    title: "移動時間重視",
    description: "短い時間で効率よく撮影",
    duration: 45,
    transport: "徒歩",
    stops: [
      { ...redBrick, arrivalOffset: 5 },
      { ...osanbashi, arrivalOffset: 30 },
    ],
    legs: [
      {
        fromStopId: "red-brick",
        toStopId: "osanbashi",
        mode: "徒歩",
        duration: 10,
      },
    ],
  },
];

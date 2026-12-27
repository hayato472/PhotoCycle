
/**
 * PhotoCycle PLATEAU configuration.
 * Yokohama City 2024
 */

export const MIB = 1024 ** 2;

export type Lod = 1 | 2;

export interface TilesetConfig {
  readonly id: string;
  readonly name: string;
  readonly municipalityCode: string;
  readonly urls: Readonly<Record<Lod, string>>;
}

export const PLATEAU_DATASET = {
  year: 2024,
  city: "横浜市",
  provider: "国土交通省 Project PLATEAU",
  attribution: "出典：国土交通省 Project PLATEAU",
  website: "https://www.mlit.go.jp/plateau/",
  viewerUrl: "https://plateauview.mlit.go.jp/",
} as const;

export const DEFAULT_LOD: Lod = 2;
export const DETAIL_LOD: Lod = 2;

export const CESIUM_BASE_URL = "/cesium/";

export const TILESET_CONFIGS: readonly TilesetConfig[] = [
  {
    id: "nishi",
    name: "横浜市西区",
    municipalityCode: "14103",

    urls: {
      1: "https://assets.cms.plateau.reearth.io/assets/ad/5fd83a-161b-4a01-a666-a3e8c1c23759/14100_yokohama-shi_city_2024_citygml_2_op_bldg_3dtiles_14103_nishi-ku_lod1/tileset.json",

      2: "https://assets.cms.plateau.reearth.io/assets/4a/84f474-71c4-4b33-a328-0c5798b79f2f/14100_yokohama-shi_city_2024_citygml_2_op_bldg_3dtiles_14103_nishi-ku_lod2/tileset.json",
    },
  },

  {
    id: "naka",
    name: "横浜市中区",
    municipalityCode: "14104",

    urls: {
      1: "https://assets.cms.plateau.reearth.io/assets/48/507079-4d87-45fb-8941-253f3bd1c51e/14100_yokohama-shi_city_2024_citygml_2_op_bldg_3dtiles_14104_naka-ku_lod1/tileset.json",

      2: "https://assets.cms.plateau.reearth.io/assets/94/a960a4-7e19-439f-8249-b743e939102a/14100_yokohama-shi_city_2024_citygml_2_op_bldg_3dtiles_14104_naka-ku_lod2/tileset.json",
    },
  },
];

// 通常の3Dプレビュー設定

export const TILESET_OPTIONS = {
  maximumScreenSpaceError: 16,
  cacheBytes: 256 * MIB,
  maximumCacheOverflowBytes: 128 * MIB,
} as const;

// 静止画生成設定

export const SCENERY_QUALITY = {
  fast: {
    maximumScreenSpaceError: 32,
    width: 960,
    height: 600,
    quality: 0.9,
    timeoutMs: 30000,
  },

  high: {
    maximumScreenSpaceError: 8,
    width: 1920,
    height: 1200,
    quality: 0.98,
    timeoutMs: 60000,
  },
} as const;

// 操作可能な3Dプレビュー設定

export const INTERACTIVE_QUALITY = {
  maximumScreenSpaceError: 12,
  resolutionScale: 1.5,
  msaaSamples: 4,
} as const;

export const SCENE_OPTIONS = {
  requestRenderMode: true,
  globeBaseColor: "#334155",
  backgroundColor: "#0f172a",
} as const;

// 既存の地図・テスト画面との互換性を維持

export const INITIAL_CAMERA = {
  longitude: 139.6314,
  latitude: 35.4480,
  heightMeters: 150,
  headingDegrees: 0,
  pitchDegrees: -10,
  rollDegrees: 0,
} as const;

export const LOD_DESCRIPTIONS: Readonly<
  Record<Lod, string>
> = {
  1: "建築物の外形を軽量に表示します。",
  2: "LOD2整備対象の建築物を詳細に表示します。",
};

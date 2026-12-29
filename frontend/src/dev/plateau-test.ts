import {
  Viewer,
  Cesium3DTileset,
  Cartesian3,
  Color,
  EllipsoidTerrainProvider,
  Math as CesiumMath,
} from "cesium";

import "cesium/Build/Cesium/Widgets/widgets.css";

import {
  MIB,
  DEFAULT_LOD,
  DETAIL_LOD,
  TILESET_CONFIGS,
  TILESET_OPTIONS,
  SCENE_OPTIONS,
  INITIAL_CAMERA,
  LOD_DESCRIPTIONS,
  type Lod,
  type TilesetConfig,
} from "../config/plateau";
interface TilesetState {
  config: TilesetConfig;
  lod: Lod;
  tileset: Cesium3DTileset;

  loadedTiles: number;
  unloadedTiles: number;
  failedTiles: number;

  initialLoaded: boolean;
  initialLoadSeconds: number | null;
}

const states = new Map<string, TilesetState>();
const initializationFailures = new Set<string>();

let viewer: Viewer;
let currentLod: Lod = DEFAULT_LOD;
let switching = false;

let createdTilesets = 0;
let destroyedTilesets = 0;
let switchCount = 0;

const statusElement =
  document.getElementById("status");

const datasetLabel =
  document.getElementById("datasetLabel");

const lodDescription =
  document.getElementById("lodDescription");

const lod1Button =
  document.getElementById(
    "lod1Button",
  ) as HTMLButtonElement;

const lod2Button =
  document.getElementById(
    "lod2Button",
  ) as HTMLButtonElement;

function setStatus(
  message: string,
  color = "#facc15",
): void {
  if (statusElement) {
    statusElement.textContent = message;
    statusElement.style.color = color;
  }

  console.log("[PhotoCycle]", message);
}

function updateControls(): void {
  const active =
    states.size === TILESET_CONFIGS.length &&
    initializationFailures.size === 0;

  lod1Button.disabled =
    switching || (active && currentLod === 1);

  lod2Button.disabled =
    switching || (active && currentLod === 2);

  lod1Button.classList.toggle(
    "active",
    currentLod === 1,
  );

  lod2Button.classList.toggle(
    "active",
    currentLod === 2,
  );

  if (datasetLabel) {
    datasetLabel.textContent =
      `横浜市西区・中区 / 建築物LOD${currentLod}`;
  }

if (lodDescription) {
  lodDescription.textContent =
    LOD_DESCRIPTIONS[currentLod];
}
}

function updateStatus(): void {
  const lines: string[] = [];

  if (switching) {
    lines.push(`LOD${currentLod} 切り替え中...`);
  }

  for (const config of TILESET_CONFIGS) {
    const state = states.get(config.id);

    if (initializationFailures.has(config.id)) {
      lines.push(
        `${config.name}: Initialization failed`,
      );

      continue;
    }

    if (!state) {
      lines.push(`${config.name}: Initializing...`);
      continue;
    }

    if (!state.initialLoaded) {
      lines.push(
        `${config.name}: Loading` +
          ` | ${state.loadedTiles} tiles` +
          ` | Failed: ${state.failedTiles}`,
      );

      continue;
    }

    lines.push(
      `${config.name}: Ready` +
        ` | ${state.initialLoadSeconds?.toFixed(2)} s` +
        ` | Failed: ${state.failedTiles}`,
    );
  }

  const allReady =
    TILESET_CONFIGS.every(
      (config) =>
        states.get(config.id)?.initialLoaded === true,
    );

  const hasFailures =
    initializationFailures.size > 0 ||
    [...states.values()].some(
      (state) => state.failedTiles > 0,
    );

  setStatus(
    lines.join("\n"),
    hasFailures
      ? "#f87171"
      : allReady && !switching
        ? "#86efac"
        : "#facc15",
  );
}

async function loadTileset(
  config: TilesetConfig,
  lod: Lod,
): Promise<boolean> {
  const started = performance.now();

  let tileset: Cesium3DTileset | undefined;

  try {
    tileset = await Cesium3DTileset.fromUrl(
      config.urls[lod],
      // Experimental LOD2 cache targets; these are not process memory limits.
      {
        ...TILESET_OPTIONS,
        ...(lod === DETAIL_LOD
          ? {
              maximumScreenSpaceError: 128,
              cacheBytes: 64 * MIB,
              maximumCacheOverflowBytes: 32 * MIB,
              dynamicScreenSpaceError: true,
              preloadFlightDestinations: false,
            }
          : {}),
      },
    );

    createdTilesets += 1;

    const state: TilesetState = {
      config,
      lod,
      tileset,

      loadedTiles: 0,
      unloadedTiles: 0,
      failedTiles: 0,

      initialLoaded: false,
      initialLoadSeconds: null,
    };

    states.set(config.id, state);

    tileset.tileLoad.addEventListener(() => {
      state.loadedTiles += 1;
    });

    tileset.tileUnload.addEventListener(() => {
      state.unloadedTiles += 1;
    });

    tileset.tileFailed.addEventListener((error) => {
      state.failedTiles += 1;

      console.error(
        `[PhotoCycle] ${config.name} LOD${lod}: Tile failed`,
        error,
      );

      updateStatus();
    });

    tileset.initialTilesLoaded.addEventListener(() => {
      state.initialLoaded = true;

      state.initialLoadSeconds =
        (performance.now() - started) / 1000;

      updateStatus();
    });

    viewer.scene.primitives.add(tileset);

    console.log(
      `[PhotoCycle] ${config.name} LOD${lod}: Added`,
    );

    viewer.scene.requestRender();

    updateStatus();

    return true;
  } catch (error) {
    states.delete(config.id);

    if (tileset && !tileset.isDestroyed()) {
      viewer.scene.primitives.remove(tileset);

      if (!tileset.isDestroyed()) {
        tileset.destroy();
      }

      destroyedTilesets += 1;
    }

    initializationFailures.add(config.id);

    console.error(
      `[PhotoCycle] ${config.name} LOD${lod}: Initialization failed`,
      error,
    );

    updateStatus();

    return false;
  }
}

function destroyAllTilesets(): void {
  const oldStates = [...states.values()];

  states.clear();

  for (const state of oldStates) {
    const tileset = state.tileset;

    if (tileset.isDestroyed()) {
      continue;
    }

    viewer.scene.primitives.remove(tileset);

    if (!tileset.isDestroyed()) {
      tileset.destroy();
    }

    if (tileset.isDestroyed()) {
      destroyedTilesets += 1;
    }

    console.log(
      `[PhotoCycle] ${state.config.name}` +
        ` LOD${state.lod}: Destroyed`,
      tileset.isDestroyed(),
    );
  }

  initializationFailures.clear();

  viewer.scene.requestRender();
}

async function loadAllTilesets(
  lod: Lod,
): Promise<boolean> {
  initializationFailures.clear();

  const results = await Promise.all(
    TILESET_CONFIGS.map((config) =>
      loadTileset(config, lod),
    ),
  );

  return results.every((result) => result);
}

async function switchLod(
  targetLod: Lod,
): Promise<void> {
  if (switching) {
    return;
  }

  if (
    targetLod === currentLod &&
    states.size === TILESET_CONFIGS.length &&
    initializationFailures.size === 0
  ) {
    return;
  }

  const previousLod = currentLod;
  const started = performance.now();

  switching = true;
  switchCount += 1;

  updateControls();

  try {
    console.log(
      `[PhotoCycle] Switching LOD${previousLod}` +
        ` -> LOD${targetLod}`,
    );

    destroyAllTilesets();

    currentLod = targetLod;

    updateControls();
    updateStatus();

    const success =
      await loadAllTilesets(targetLod);

    if (!success) {
      console.warn(
        "[PhotoCycle] Switch failed. Restoring previous LOD.",
      );

      destroyAllTilesets();

      currentLod = previousLod;

      updateControls();
      updateStatus();

      const restored =
        await loadAllTilesets(previousLod);

      if (!restored) {
        console.error(
          "[PhotoCycle] Previous LOD restoration failed.",
        );
      }
    }

    console.log(
      "[PhotoCycle] Switch initialization time:",
      ((performance.now() - started) / 1000).toFixed(2),
      "seconds",
    );
  } catch (error) {
    console.error(
      "[PhotoCycle] LOD switch failed",
      error,
    );
  } finally {
    switching = false;

    updateControls();
    updateStatus();

    viewer.scene.requestRender();

    diagnostic();
  }
}

function diagnostic(): void {
  const rows = [...states.values()].map((state) => ({
    district: state.config.name,
    lod: state.lod,

    maximumScreenSpaceError:
      state.tileset.maximumScreenSpaceError,

    cacheMiB:
      state.tileset.cacheBytes / MIB,

    maximumCacheOverflowMiB:
      state.tileset.maximumCacheOverflowBytes / MIB,

    estimatedTileMemoryMiB:
      state.tileset.totalMemoryUsageInBytes / MIB,

    loadedTiles: state.loadedTiles,

    unloadedTiles: state.unloadedTiles,

    netTileLoadEvents:
      state.loadedTiles - state.unloadedTiles,

    failedTiles: state.failedTiles,

    initialLoadSeconds:
      state.initialLoadSeconds,

    tilesLoaded:
      state.tileset.tilesLoaded,
  }));

  console.table(rows);

  console.table({
    currentLod,

    switching,

    switchCount,

    expectedTilesets:
      TILESET_CONFIGS.length,

    initializedTilesets:
      rows.length,

    initializationFailures:
      initializationFailures.size,

    createdTilesets,

    destroyedTilesets,

    activeTilesets:
      createdTilesets - destroyedTilesets,

    totalEstimatedTileMemoryMiB:
      rows.reduce(
        (sum, row) =>
          sum + row.estimatedTileMemoryMiB,
        0,
      ),

    totalCacheMiB:
      rows.reduce(
        (sum, row) => sum + row.cacheMiB,
        0,
      ),

    totalCacheOverflowMiB:
      rows.reduce(
        (sum, row) =>
          sum + row.maximumCacheOverflowMiB,
        0,
      ),

    totalLoadedTiles:
      rows.reduce(
        (sum, row) => sum + row.loadedTiles,
        0,
      ),

    totalUnloadedTiles:
      rows.reduce(
        (sum, row) => sum + row.unloadedTiles,
        0,
      ),

    totalFailedTiles:
      rows.reduce(
        (sum, row) => sum + row.failedTiles,
        0,
      ),

    allTilesLoaded:
      rows.length === TILESET_CONFIGS.length &&
      initializationFailures.size === 0 &&
      rows.every((row) => row.tilesLoaded),
  });
}

async function initialize(): Promise<void> {
  try {
    switching = true;

    updateControls();

    setStatus("Initializing CesiumJS...");

    viewer = new Viewer("cesiumContainer", {
      animation: false,
      timeline: false,
      baseLayerPicker: false,
      geocoder: false,
      homeButton: false,
      sceneModePicker: false,
      navigationHelpButton: false,
      fullscreenButton: false,
      infoBox: false,
      selectionIndicator: false,

      baseLayer: false,

      terrainProvider:
        new EllipsoidTerrainProvider(),

      requestRenderMode:
      SCENE_OPTIONS.requestRenderMode,
    });

    viewer.scene.globe.baseColor =
  Color.fromCssColorString(
    SCENE_OPTIONS.globeBaseColor,
  );

viewer.scene.backgroundColor =
  Color.fromCssColorString(
    SCENE_OPTIONS.backgroundColor,
  );
    viewer.camera.setView({
  destination: Cartesian3.fromDegrees(
    INITIAL_CAMERA.longitude,
    INITIAL_CAMERA.latitude,
    INITIAL_CAMERA.heightMeters,
  ),

  orientation: {
    heading: CesiumMath.toRadians(
      INITIAL_CAMERA.headingDegrees,
    ),
    pitch: CesiumMath.toRadians(
      INITIAL_CAMERA.pitchDegrees,
    ),
    roll: CesiumMath.toRadians(
      INITIAL_CAMERA.rollDegrees,
    ),
  },
});
lod1Button.addEventListener("click", () => {
  void switchLod(DEFAULT_LOD);
});

lod2Button.addEventListener("click", () => {
  void switchLod(DETAIL_LOD);
});

    Object.assign(window, {
      photoCycleDiagnostic: diagnostic,
    });

    updateStatus();

    await loadAllTilesets(DEFAULT_LOD);

    switching = false;

    updateControls();
    updateStatus();

    viewer.scene.requestRender();

    diagnostic();
  } catch (error) {
    console.error(
      "[PhotoCycle] Initialization failed",
      error,
    );

    setStatus(
      `ERROR: ${String(error)}`,
      "#f87171",
    );
  }
}

void initialize();
import {
  cp,
  mkdir,
  rm,
  stat,
} from "node:fs/promises";

import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDirectory = path.dirname(
  fileURLToPath(import.meta.url),
);

const frontendDirectory = path.resolve(
  scriptDirectory,
  "..",
);

const sourceDirectory = path.join(
  frontendDirectory,
  "node_modules",
  "cesium",
  "Build",
  "Cesium",
);

const destinationDirectory = path.join(
  frontendDirectory,
  "public",
  "cesium",
);

const resourceDirectories = [
  "Workers",
  "Assets",
  "Widgets",
  "ThirdParty",
];

async function setupCesium() {
  const started = performance.now();

  console.log("[Cesium Setup] Starting...");

  // Validate all source directories before deleting anything.
  for (const name of resourceDirectories) {
    const source = path.join(
      sourceDirectory,
      name,
    );

    const info = await stat(source);

    if (!info.isDirectory()) {
      throw new Error(
        `Invalid resource directory: ${source}`,
      );
    }
  }

  await mkdir(destinationDirectory, {
    recursive: true,
  });

  for (const name of resourceDirectories) {
    const source = path.join(
      sourceDirectory,
      name,
    );

    const destination = path.join(
      destinationDirectory,
      name,
    );

    // Remove outdated resources from previous versions.
    await rm(destination, {
      recursive: true,
      force: true,
    });

    await cp(source, destination, {
      recursive: true,
      force: true,
    });

    console.log(`[Cesium Setup] Copied: ${name}`);
  }

  const elapsed =
    (performance.now() - started) / 1000;

  console.log(
    `[Cesium Setup] Completed in ${elapsed.toFixed(2)} s`,
  );

  console.log(
    `[Cesium Setup] Destination: ${destinationDirectory}`,
  );
}

setupCesium().catch((error) => {
  console.error("[Cesium Setup] Failed:", error);

  process.exitCode = 1;
});
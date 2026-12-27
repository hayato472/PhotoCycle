
import type {
  Viewer,
  Cesium3DTileset,
} from "cesium";

type CaptureOptions = {
  width?: number;
  quality?: number;
  timeoutMs?: number;
  signal?: AbortSignal;
};

export async function captureScenery(
  viewer: Viewer,
  tilesets: Cesium3DTileset[],
  options: CaptureOptions = {}
): Promise<string> {
  const {
    width = 960,
    quality = 0.9,
    timeoutMs = 30000,
    signal,
  } = options;

  if (viewer.isDestroyed()) {
    throw new Error(
      "3D Viewerが破棄されています。"
    );
  }

  if (tilesets.length === 0) {
    throw new Error(
      "3D都市モデルが読み込まれていません。"
    );
  }

  return new Promise<string>(
    (resolve, reject) => {
      let settled = false;
      let stableFrames = 0;

      let timeoutId:
        ReturnType<typeof setTimeout>;

      let removeListener:
        (() => void) | undefined;

      function cleanup() {
        clearTimeout(timeoutId);

        removeListener?.();

        signal?.removeEventListener(
          "abort",
          handleAbort
        );
      }

      function fail(error: Error) {
        if (settled) return;

        settled = true;
        cleanup();
        reject(error);
      }

      function handleAbort() {
        fail(
          new DOMException(
            "画像生成がキャンセルされました。",
            "AbortError"
          )
        );
      }

      if (signal?.aborted) {
        handleAbort();
        return;
      }

      signal?.addEventListener(
        "abort",
        handleAbort,
        { once: true }
      );

      // 読み込み時間の上限

      timeoutId = setTimeout(() => {
        fail(
          new Error(
            "3Dモデルの読み込みがタイムアウトしました。"
          )
        );
      }, timeoutMs);

      // Cesiumの描画直後に画像を取得

      removeListener =
        viewer.scene.postRender.addEventListener(
          () => {
            if (settled) return;

            if (viewer.isDestroyed()) {
              fail(
                new Error(
                  "3D Viewerが破棄されました。"
                )
              );
              return;
            }

            // 現在の視点で必要なタイルの
            // 読み込みが完了しているか確認

            const allTilesLoaded =
              tilesets.every(
                (tileset) =>
                  !tileset.isDestroyed() &&
                  tileset.tilesLoaded
              );

            if (!allTilesLoaded) {
              stableFrames = 0;
              viewer.scene.requestRender();
              return;
            }

            stableFrames += 1;

            // 描画が安定するまで待機

            if (stableFrames < 3) {
              viewer.scene.requestRender();
              return;
            }

            try {
              const sourceCanvas =
                viewer.scene.canvas;

              if (
                sourceCanvas.width === 0 ||
                sourceCanvas.height === 0
              ) {
                throw new Error(
                  "描画サイズが無効です。"
                );
              }

              // 保存用Canvasを生成

              const outputCanvas =
                document.createElement("canvas");

              const scale = Math.min(
                1,
                width / sourceCanvas.width
              );

              outputCanvas.width =
                Math.max(
                  1,
                  Math.round(
                    sourceCanvas.width * scale
                  )
                );

              outputCanvas.height =
                Math.max(
                  1,
                  Math.round(
                    sourceCanvas.height * scale
                  )
                );

              const context =
                outputCanvas.getContext("2d");

              if (!context) {
                throw new Error(
                  "画像生成用Canvasを作成できません。"
                );
              }

              // Cesiumの描画結果をコピー

              context.drawImage(
                sourceCanvas,
                0,
                0,
                outputCanvas.width,
                outputCanvas.height
              );

              // WebP形式に変換

              const imageUrl =
                outputCanvas.toDataURL(
                  "image/webp",
                  quality
                );

              settled = true;

              cleanup();

              resolve(imageUrl);

            } catch (error) {
              fail(
                error instanceof Error
                  ? error
                  : new Error(
                      "静止画の取得に失敗しました。"
                    )
              );
            }
          }
        );

      viewer.scene.requestRender();
    }
  );
}

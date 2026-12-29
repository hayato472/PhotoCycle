import * as Cesium from "cesium";

// 夜景表現全体の有効・無効
export const ENABLE_NIGHT_BUILDING_MATERIAL = true;

// 仮想的な窓明かりの有効・無効
const ENABLE_SIMULATED_WINDOWS = true;

// 建物の壁面の明るさ
const FACADE_BRIGHTNESS = 0.52;

// 窓の点灯割合
const WINDOW_LIGHT_RATIO = 0.28;

// 窓の間隔（m）
const WINDOW_SPACING_X = 3.8;
const WINDOW_SPACING_Y = 3.3;

export function createNightBuildingShader(
  solarAltitude: number,
): Cesium.CustomShader | undefined {
  if (
    !ENABLE_NIGHT_BUILDING_MATERIAL ||
    !Number.isFinite(solarAltitude) ||
    solarAltitude >= -6
  ) {
    return undefined;
  }

  const strength = Cesium.Math.clamp(
    (-solarAltitude - 6) / 9,
    0,
    1,
  );

  // 横浜周辺のローカル座標系

  const origin = Cesium.Cartesian3.fromDegrees(
    139.641,
    35.452,
    0,
  );

  const enu =
    Cesium.Transforms.eastNorthUpToFixedFrame(
      origin
    );

  function getAxis(
    axis: Cesium.Cartesian3
  ): Cesium.Cartesian3 {
    return Cesium.Cartesian3.normalize(
      Cesium.Matrix4.multiplyByPointAsVector(
        enu,
        axis,
        new Cesium.Cartesian3()
      ),
      new Cesium.Cartesian3()
    );
  }

  return new Cesium.CustomShader({
    mode:
      Cesium.CustomShaderMode.MODIFY_MATERIAL,

    lightingModel:
      Cesium.LightingModel.UNLIT,

    uniforms: {
      u_origin: {
        type: Cesium.UniformType.VEC3,
        value: origin,
      },

      u_east: {
        type: Cesium.UniformType.VEC3,
        value: getAxis(
          Cesium.Cartesian3.UNIT_X
        ),
      },

      u_north: {
        type: Cesium.UniformType.VEC3,
        value: getAxis(
          Cesium.Cartesian3.UNIT_Y
        ),
      },

      u_up: {
        type: Cesium.UniformType.VEC3,
        value: getAxis(
          Cesium.Cartesian3.UNIT_Z
        ),
      },

      u_nightStrength: {
        type: Cesium.UniformType.FLOAT,
        value: strength,
      },

      u_facadeBrightness: {
        type: Cesium.UniformType.FLOAT,
        value: FACADE_BRIGHTNESS,
      },

      u_windowRatio: {
        type: Cesium.UniformType.FLOAT,
        value: ENABLE_SIMULATED_WINDOWS
          ? WINDOW_LIGHT_RATIO
          : 0,
      },

      u_spacingX: {
        type: Cesium.UniformType.FLOAT,
        value: WINDOW_SPACING_X,
      },

      u_spacingY: {
        type: Cesium.UniformType.FLOAT,
        value: WINDOW_SPACING_Y,
      },
    },

    fragmentShaderText: `

      // カメラを動かしても変化しない点灯パターン

      float windowHash(vec3 p) {
        return fract(
          sin(
            dot(p, vec3(
              12.9898,
              78.233,
              37.719
            ))
          ) * 43758.5453
        );
      }

      void fragmentMain(
        FragmentInput fsInput,
        inout czm_modelMaterial material
      ) {

        vec3 originalColor = clamp(
          material.diffuse,
          vec3(0.0),
          vec3(1.0)
        );

        // 建物の壁面は暗くする

        vec3 facadeColor =
          originalColor * u_facadeBrightness
          + vec3(0.012, 0.015, 0.020);

        // ワールド座標

        vec3 position =
          fsInput.attributes.positionWC
          - u_origin;

        // 壁面の法線

        vec3 normalWC = normalize(
          czm_inverseViewRotation
          * fsInput.attributes.normalEC
        );

        // 垂直面ほど1、屋根に近い面ほど0

        float wallMask =
          1.0 - smoothstep(
            0.25,
            0.55,
            abs(dot(normalWC, u_up))
          );

        // 壁面に沿った水平方向

        vec3 tangent =
          cross(u_up, normalWC);

        tangent /= max(
          length(tangent),
          0.0001
        );

        float horizontal =
          dot(position, tangent);

        float height =
          dot(position, u_up);

        // 壁面を窓の区画に分割

        vec2 grid = vec2(
          horizontal / u_spacingX,
          height / u_spacingY
        );

        vec2 cell = floor(grid);

        vec2 uv = fract(grid);

        // 窓の四角形

        vec2 aa = clamp(
          fwidth(grid) * 0.5,
          vec2(0.015),
          vec2(0.12)
        );

        float windowX =
          smoothstep(
            0.18 - aa.x,
            0.18 + aa.x,
            uv.x
          )
          * (
            1.0 - smoothstep(
              0.82 - aa.x,
              0.82 + aa.x,
              uv.x
            )
          );

        float windowY =
          smoothstep(
            0.28 - aa.y,
            0.28 + aa.y,
            uv.y
          )
          * (
            1.0 - smoothstep(
              0.72 - aa.y,
              0.72 + aa.y,
              uv.y
            )
          );

        float windowMask =
          windowX * windowY;

        // すべての窓を点灯させない

        float wallId = floor(
          dot(position, normalWC) / 5.0
        );

        float randomValue = windowHash(
          vec3(cell, wallId)
        );

        float occupied =
          step(
            1.0 - u_windowRatio,
            randomValue
          );

        // 暖色と白色の明かり

        float colorVariation = windowHash(
          vec3(
            cell + vec2(19.0),
            wallId
          )
        );

        vec3 warmLight =
          vec3(1.0, 0.72, 0.36);

        vec3 coolLight =
          vec3(0.79, 0.87, 1.0);

        vec3 windowColor = mix(
          warmLight,
          coolLight,
          step(0.68, colorVariation)
        );

        // 元のテクスチャが暗い部分を優先
        // 実際の窓を検出する処理ではない

        float luminance = dot(
          originalColor,
          vec3(0.2126, 0.7152, 0.0722)
        );

        float textureHint =
          1.0 - smoothstep(
            0.28,
            0.75,
            luminance
          );

        // 遠方で生じる格子模様のちらつきを軽減

        float footprint = max(
          fwidth(grid.x),
          fwidth(grid.y)
        );

        float distanceFade =
          1.0 - smoothstep(
            0.25,
            0.85,
            footprint
          );

        float lightAmount =
          windowMask
          * occupied
          * wallMask
          * distanceFade
          * mix(0.35, 1.0, textureHint);

        vec3 nightColor = mix(
          facadeColor,
          windowColor,
          lightAmount
        );

        material.diffuse = mix(
          originalColor,
          nightColor,
          u_nightStrength
        );
      }
    `,
  });
}

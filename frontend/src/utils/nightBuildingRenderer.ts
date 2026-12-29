import * as Cesium from "cesium";

// 夜景表現全体の有効・無効
export const ENABLE_NIGHT_BUILDING_MATERIAL = true;

// 仮想的な窓明かりの有効・無効
const ENABLE_SIMULATED_WINDOWS = true;

// 建物の壁面の明るさ
const FACADE_BRIGHTNESS = 0.18;

// 窓の点灯割合
const WINDOW_LIGHT_RATIO = 0.42;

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

  const towerGround =
    Cesium.Cartesian3.fromDegrees(
      139.63148,
      35.4546,
      45
    );

  const towerOffset =
    Cesium.Cartesian3.subtract(
      towerGround,
      origin,
      new Cesium.Cartesian3()
    );

  return new Cesium.CustomShader({
    mode:
      Cesium.CustomShaderMode.MODIFY_MATERIAL,

    lightingModel:
      Cesium.LightingModel.UNLIT,

    uniforms: {
      u_towerOffset: {
        type: Cesium.UniformType.VEC3,
        value: towerOffset,
      },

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

        // ランドマークタワー専用領域

        vec3 towerRelative =
          position - u_towerOffset;

        float towerEast =
          dot(towerRelative, u_east);

        float towerNorth =
          dot(towerRelative, u_north);

        float towerHeight =
          dot(towerRelative, u_up);

        float towerDistance =
          length(vec2(
            towerEast,
            towerNorth
          ));

        // 周辺の低層建物への影響を抑える

        float towerMask =
          (
            1.0 - smoothstep(
              38.0,
              50.0,
              towerDistance
            )
          )
          * smoothstep(
            35.0,
            60.0,
            towerHeight
          )
          * (
            1.0 - smoothstep(
              295.0,
              305.0,
              towerHeight
            )
          );

        // タワーの壁面は落ち着いた色に

        facadeColor = mix(
          facadeColor,
          originalColor * 0.24
            + vec3(0.018, 0.020, 0.025),
          towerMask
        );

        // 壁面の法線

        // モデルの法線属性に依存せず、
        // 描画される面の向きから法線を計算

        vec3 surfacePosition =
          fsInput.attributes.positionEC;

        vec3 surfaceNormal = cross(
          dFdx(surfacePosition),
          dFdy(surfacePosition)
        );

        float normalLength =
          length(surfaceNormal);

        vec3 normalWC = u_up;

        if (normalLength > 0.000001) {
          normalWC = normalize(
            czm_inverseViewRotation
            * (surfaceNormal / normalLength)
          );
        }
        facadeColor *= 0.8 + 0.2 * abs(dot(normalWC, normalize(u_east + u_north * 0.6)));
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

        float spacingX = mix(
          u_spacingX,
          2.7,
          towerMask
        );

        float spacingY = mix(
          u_spacingY,
          4.2,
          towerMask
        );

        vec2 grid = vec2(
          horizontal / spacingX,
          height / spacingY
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

        // 高層ビルの階ごとに明暗を変える

        float floorIndex =
          floor(towerHeight / 4.2);

        float floorRandom =
          windowHash(
            vec3(
              floorIndex,
              wallId,
              29.0
            )
          );

        // 一部フロアはほとんど消灯

        float floorDensity = mix(
          0.25,
          0.58,
          floorRandom
        );

        float towerLightRatio =
          floorDensity;

        float activeLightRatio =
          mix(
            u_windowRatio,
            towerLightRatio,
            towerMask
          );

        float occupied =
          step(
            1.0 - activeLightRatio,
            randomValue
          );

        occupied *= step(
          0.001,
          u_windowRatio
        );

        // 暖色と白色の明かり

        float colorVariation = windowHash(
          vec3(
            cell + vec2(19.0),
            wallId
          )
        );

        vec3 warmLight =
          vec3(1.0, 0.82, 0.52);

        vec3 coolLight =
          vec3(0.90, 0.95, 1.0);

        vec3 windowColor = mix(
          warmLight,
          coolLight,
          step(
            mix(0.68, 0.45, towerMask),
            colorVariation
          )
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

        // 画面上で細かい窓を解像できる割合

        float detailWeight =
          1.0 - smoothstep(
            0.28,
            0.95,
            footprint
          );

        // 近距離の個別の窓明かり

        float nearbyLight =
          windowMask
          * occupied
          * mix(0.78, 1.0, textureHint);

        // 窓の周囲の弱い光

        float haloX =
          smoothstep(0.02, 0.22, uv.x)
          * (
            1.0 - smoothstep(
              0.78, 0.98, uv.x
            )
          );

        float haloY =
          smoothstep(0.10, 0.32, uv.y)
          * (
            1.0 - smoothstep(
              0.68, 0.90, uv.y
            )
          );

        float halo =
          max(
            0.0,
            haloX * haloY - windowMask
          )
          * occupied
          * 0.16;

        nearbyLight += halo;

        // 遠方では複数の窓をまとめた
        // 光のまとまりとして表現

        vec2 coarseGrid = grid * 0.5;

        vec2 coarseCell =
          floor(coarseGrid);

        vec2 coarseUV =
          fract(coarseGrid);

        float coarseRandom =
          windowHash(
            vec3(
              coarseCell + vec2(13.0),
              wallId
            )
          );

        float coarseOccupied =
          step(
            1.0 - activeLightRatio,
            coarseRandom
          );

        float coarseX =
          smoothstep(
            0.17, 0.3, coarseUV.x
          )
          * (
            1.0 - smoothstep(
              0.70, 0.83, coarseUV.x
            )
          );

        float coarseY =
          smoothstep(
            0.18, 0.3, coarseUV.y
          )
          * (
            1.0 - smoothstep(
              0.70, 0.82, coarseUV.y
            )
          );

        float coarseLight =
          coarseX
          * coarseY
          * coarseOccupied
          * 0.62;

        // 遠すぎて光を個別に描画できない場合
        // 点灯面積に応じた平均的な明るさを残す

        float coarseFootprint =
          footprint * 0.5;

        float coarseDetail =
          1.0 - smoothstep(
            0.30,
            1.0,
            coarseFootprint
          );

        float averageLight =
          activeLightRatio * 0.17;

        float distantLight = mix(
          averageLight,
          coarseLight,
          coarseDetail
        );

        float lightAmount = clamp(
          mix(
            distantLight,
            nearbyLight,
            detailWeight
          )
          * wallMask
          * step(0.001, u_windowRatio),
          0.0,
          1.0
        );

        vec3 nightColor = mix(
          facadeColor,
          windowColor,
          lightAmount
        );

        // ==================================
        // ランドマークタワー専用ライトアップ
        // ==================================

        // 低層部や周囲の建物への影響を制限

        float landmarkAccentMask =
          towerMask
          * wallMask
          * smoothstep(
            55.0,
            85.0,
            towerHeight
          );

        // 一般建物より強い窓明かり

        vec3 landmarkWindowLight =
          vec3(
            1.0,
            0.92,
            0.75
          );

        float landmarkWindowAmount =
          clamp(
            lightAmount * 1.1,
            0.0,
            1.0
          );

        nightColor = mix(
          nightColor,
          landmarkWindowLight,
          landmarkWindowAmount
            * landmarkAccentMask
        );

        // 上層階の照明アクセント
        // 実際の点灯位置を示すものではない

        float upperSection =
          smoothstep(
            260.0,
            265.0,
            towerHeight
          )
          * (
            1.0 - smoothstep(
              280.0,
              284.0,
              towerHeight
            )
          );

        // フロア間に光の帯を作る

        float floorLightBand =
          smoothstep(
            0.25,
            0.4,
            uv.y
          )
          * (
            1.0 - smoothstep(
              0.65,
              0.8,
              uv.y
            )
          );

        float upperLight =
          upperSection
          * floorLightBand
          * landmarkAccentMask;

        nightColor = mix(
          nightColor,
          vec3(1.0, 0.88, 0.60),
          upperLight * 0.85
        );

        // タワー頂上付近の控えめな白い光

        float crownBand =
          smoothstep(
            286.0,
            289.0,
            towerHeight
          )
          * (
            1.0 - smoothstep(
              294.0,
              297.0,
              towerHeight
            )
          );

        nightColor = mix(
          nightColor,
          vec3(0.94, 0.96, 1.0),
          crownBand
            * landmarkAccentMask
            * 0.85
        );

        // 最終的な建物の夜景色

        material.diffuse = mix(
          originalColor,
          clamp(
            nightColor,
            vec3(0.0),
            vec3(1.0)
          ),
          u_nightStrength
        );
      
        // TOWER_DIAGNOSTIC

        vec3 diagnosticDelta =
          fsInput.attributes.positionWC -
          vec3(-3962867.156429, 3368911.683945, 3679066.038750);

        vec3 diagnosticUp =
          vec3(-0.620620345, 0.527601620, 0.580057685);

        float diagnosticHeight =
          dot(diagnosticDelta, diagnosticUp);

        float diagnosticDistance = length(
          diagnosticDelta -
          diagnosticUp * diagnosticHeight
        );

        bool diagnosticTower =
          diagnosticDistance < 85.0 &&
          diagnosticHeight > 100.0;

        // material.diffuse = diagnosticTower
        //   ? vec3(1.0, 0.0, 1.0)
        //   : vec3(0.03, 0.20, 0.85);
}
    `,
  });
}

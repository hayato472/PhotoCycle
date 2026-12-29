import json
import sys
from pathlib import Path

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from src.main import app

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)


OUTPUT_DIR = ROOT_DIR / "data" / "visualization"

DISTANCES = [100, 300, 500, 1000]
AZIMUTHS = list(range(0, 360, 45))


def ring_to_path(ring):

    coordinates = list(ring.coords)

    return (
        "M "
        + " L ".join(
            f"{x:.17g} {-y:.17g}"
            for x, y in coordinates
        )
        + " Z"
    )


def geometry_to_svg_path(geometry):

    if geometry.geom_type == "Polygon":
        polygons = [geometry]

    elif geometry.geom_type == "MultiPolygon":
        polygons = list(geometry.geoms)

    else:
        raise ValueError(
            f"Unsupported geometry: {geometry.geom_type}"
        )

    paths = []

    for polygon in polygons:

        paths.append(
            ring_to_path(polygon.exterior)
        )

        for interior in polygon.interiors:

            paths.append(
                ring_to_path(interior)
            )

    return " ".join(paths)


def collect_hole_areas(geometry):

    from shapely.geometry import Polygon

    polygons = (
        [geometry]
        if geometry.geom_type == "Polygon"
        else list(geometry.geoms)
    )

    return sorted([
        float(Polygon(interior).area)
        for polygon in polygons
        for interior in polygon.interiors
    ], reverse=True)


def generate_records():

    records = []

    with TestClient(app):

        service = app.state.shooting_service

        assert service is not None
        assert service.is_ready

        for landmark in service.landmarks.get_all():

            print("Processing:", landmark.landmark_id)

            center = (
                landmark.bounds_min
                + landmark.bounds_max
            ) / 2

            for distance in DISTANCES:

                for azimuth in AZIMUTHS:

                    angle = np.radians(azimuth)

                    origin = np.array([
                        center[0]
                        + distance * np.sin(angle),

                        center[1]
                        + distance * np.cos(angle),

                        landmark.bounds_min[2] + 1.5,
                    ])

                    if np.all(
                        (origin[:2] >= landmark.bounds_min[:2])
                        & (origin[:2] <= landmark.bounds_max[:2])
                    ):
                        continue

                    delta = center - origin

                    camera_azimuth = (
                        np.degrees(
                            np.arctan2(
                                delta[0],
                                delta[1],
                            )
                        ) % 360
                    )

                    camera_altitude = np.degrees(
                        np.arctan2(
                            delta[2],
                            np.linalg.norm(delta[:2]),
                        )
                    )

                    frame = create_camera_frame(
                        origin,
                        camera_azimuth,
                        camera_altitude,
                    )

                    result = build_landmark_silhouette(
                        frame,
                        landmark.vertices,
                        landmark.faces,
                    )

                    assert result.geometry.is_valid
                    assert not result.is_empty

                    xmin, ymin, xmax, ymax = result.bounds

                    bounding_area = (
                        (xmax - xmin)
                        * (ymax - ymin)
                    )

                    hole_areas = collect_hole_areas(
                        result.geometry
                    )

                    records.append({
                        "landmark_id": landmark.landmark_id,
                        "name": landmark.name,
                        "distance": distance,
                        "azimuth": azimuth,
                        "camera_azimuth": float(camera_azimuth),
                        "camera_altitude": float(camera_altitude),
                        "path": geometry_to_svg_path(
                            result.geometry
                        ),
                        "bounds": list(result.bounds),
                        "area": result.area,
                        "fill_ratio": (
                            result.area / bounding_area
                        ),
                        "triangles": result.input_triangle_count,
                        "components": result.component_count,
                        "holes": result.hole_count,
                        "hole_areas": hole_areas,
                        "hole_area_ratios": [
                            area / bounding_area
                            for area in hole_areas
                        ],
                        "elapsed_ms": result.elapsed_ms,
                        "synthetic": landmark.is_synthetic,
                    })

    return records


HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport"
      content="width=device-width, initial-scale=1">
<title>PhotoCycle - Silhouette Diagnostics</title>

<style>
body {
    margin: 0;
    background: #10151e;
    color: #e5eaf1;
    font-family: sans-serif;
}
main {
    max-width: 1400px;
    margin: auto;
    padding: 24px;
}
h1 {
    font-size: 24px;
}
.controls {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    margin: 20px 0;
}
label {
    display: flex;
    flex-direction: column;
    gap: 6px;
}
select {
    background: #202938;
    color: white;
    border: 1px solid #465368;
    border-radius: 6px;
    padding: 10px;
}
.layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 300px;
    gap: 20px;
}
.panel {
    background: #18212e;
    border: 1px solid #354154;
    border-radius: 12px;
    padding: 16px;
}
svg {
    display: block;
    width: 100%;
    height: 620px;
    background: #0c1119;
}
.metric {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 0;
    border-bottom: 1px solid #354154;
    font-size: 13px;
}
.note {
    color: #a9b6c8;
    font-size: 13px;
    line-height: 1.7;
}
pre {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    font-size: 12px;
    max-height: 240px;
    overflow: auto;
}
@media (max-width: 800px) {
    .layout {
        grid-template-columns: 1fr;
    }
    svg {
        height: 450px;
    }
}
</style>
</head>

<body>
<main>

<h1>PhotoCycle - Landmark Silhouette Diagnostics</h1>

<p class="note">
PLATEAUおよび独自生成モデルの透視投影結果。
他の建物による遮蔽は含まない。
</p>

<div class="controls">

<label>
対象施設
<select id="landmark"></select>
</label>

<label>
撮影距離
<select id="distance"></select>
</label>

<label>
撮影地点の方向
<select id="azimuth"></select>
</label>

<label>
表示方式
<select id="mode">
<option value="both">シルエット＋外接矩形</option>
<option value="silhouette">シルエットのみ</option>
<option value="bounds">外接矩形のみ</option>
</select>
</label>

</div>

<div class="layout">

<div class="panel">
<svg id="viewer"
     xmlns="http://www.w3.org/2000/svg"
     preserveAspectRatio="xMidYMid meet">

<rect id="boundingBox"
      fill="#e87979"
      fill-opacity="0.12"
      stroke="#e87979"
      stroke-width="1.5"
      stroke-dasharray="6 4"
      vector-effect="non-scaling-stroke"/>

<path id="silhouette"
      fill="#69a9e8"
      fill-rule="evenodd"/>

</svg>

<p class="note" id="description"></p>
</div>

<div class="panel">
<h3>投影情報</h3>
<div id="metrics"></div>
<h3>開口部の面積比</h3>
<p class="note">
外接矩形面積に対する各開口部の比率。
大きい順に表示。
</p>
<pre id="holes"></pre>
</div>

</div>

</main>

<script>

const records = __RECORDS__;

const landmarkSelect = document.getElementById("landmark");
const distanceSelect = document.getElementById("distance");
const azimuthSelect = document.getElementById("azimuth");
const modeSelect = document.getElementById("mode");

function setOptions(element, items, preferred) {

    element.replaceChildren();

    for (const [value, label] of items) {

        const option = document.createElement("option");

        option.value = value;
        option.textContent = label;

        element.appendChild(option);
    }

    if (items.some(([value]) => String(value) === String(preferred))) {
        element.value = preferred;
    }
}

const landmarks = new Map(
    records.map(record => [
        record.landmark_id,
        record.name
    ])
);

setOptions(
    landmarkSelect,
    [...landmarks.entries()]
);

function updateDistances() {

    const previous = distanceSelect.value;

    const available = [...new Set(
        records
            .filter(r => r.landmark_id === landmarkSelect.value)
            .map(r => r.distance)
    )].sort((a, b) => a - b);

    setOptions(
        distanceSelect,
        available.map(d => [d, `${d} m`]),
        previous || 300
    );

    updateAzimuths();
}

function updateAzimuths() {

    const previous = azimuthSelect.value;

    const available = records
        .filter(r =>
            r.landmark_id === landmarkSelect.value &&
            r.distance === Number(distanceSelect.value)
        )
        .map(r => r.azimuth)
        .sort((a, b) => a - b);

    setOptions(
        azimuthSelect,
        available.map(a => [a, `${a}°`]),
        previous
    );

    render();
}

function render() {

    const record = records.find(r =>
        r.landmark_id === landmarkSelect.value &&
        r.distance === Number(distanceSelect.value) &&
        r.azimuth === Number(azimuthSelect.value)
    );

    if (!record) return;

    const [xmin, ymin, xmax, ymax] = record.bounds;

    const width = xmax - xmin;
    const height = ymax - ymin;

    const padding = Math.max(width, height) * 0.08;

    const viewer = document.getElementById("viewer");

    viewer.setAttribute(
        "viewBox",
        [
            xmin - padding,
            -ymax - padding,
            width + 2 * padding,
            height + 2 * padding
        ].join(" ")
    );

    const boundingBox = document.getElementById("boundingBox");

    boundingBox.setAttribute("x", xmin);
    boundingBox.setAttribute("y", -ymax);
    boundingBox.setAttribute("width", width);
    boundingBox.setAttribute("height", height);

    const silhouette = document.getElementById("silhouette");

    silhouette.setAttribute("d", record.path);

    boundingBox.style.display =
        modeSelect.value === "silhouette" ? "none" : "";

    silhouette.style.display =
        modeSelect.value === "bounds" ? "none" : "";

    const metrics = [
        ["モデル", record.synthetic ? "独自生成" : "PLATEAU"],
        ["三角形数", record.triangles],
        ["充填率", (record.fill_ratio * 100).toFixed(3) + "%"],
        ["投影面積", record.area.toPrecision(8)],
        ["独立領域", record.components],
        ["開口部", record.holes],
        ["処理時間", record.elapsed_ms.toFixed(3) + " ms"],
        ["カメラ方位", record.camera_azimuth.toFixed(3) + "°"],
        ["カメラ仰角", record.camera_altitude.toFixed(3) + "°"]
    ];

    const metricsElement = document.getElementById("metrics");

    metricsElement.replaceChildren();

    for (const [name, value] of metrics) {

        const row = document.createElement("div");
        row.className = "metric";

        const left = document.createElement("span");
        const right = document.createElement("strong");

        left.textContent = name;
        right.textContent = value;

        row.append(left, right);
        metricsElement.appendChild(row);
    }

    document.getElementById("holes").textContent =
        record.hole_area_ratios.length
            ? record.hole_area_ratios.map(
                (ratio, index) =>
                    `${index + 1}: ${(ratio * 100).toExponential(6)}%`
              ).join("\\n")
            : "開口部なし";

    document.getElementById("description").textContent =
        `${record.name} / ${record.distance} m / ` +
        `撮影地点方向 ${record.azimuth}°`;
}

landmarkSelect.addEventListener("change", updateDistances);
distanceSelect.addEventListener("change", updateAzimuths);
azimuthSelect.addEventListener("change", render);
modeSelect.addEventListener("change", render);

updateDistances();

</script>
</body>
</html>
"""


def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    records = generate_records()

    assert len(records) == 342

    assert len({
        record["landmark_id"]
        for record in records
    }) == 11

    json_text = json.dumps(
        records,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )

    safe_json = json_text.replace(
        "<", "\\u003c"
    )

    html = HTML_TEMPLATE.replace(
        "__RECORDS__",
        safe_json,
    )

    html_path = (
        OUTPUT_DIR
        / "landmark_silhouettes.html"
    )

    json_path = (
        OUTPUT_DIR
        / "landmark_silhouettes.json"
    )

    html_path.write_text(
        html,
        encoding="utf-8",
    )

    json_path.write_text(
        json_text,
        encoding="utf-8",
    )

    print("\n=== Visualization summary ===")

    print("Records:", len(records))

    print(
        "HTML size (MiB):",
        html_path.stat().st_size / 1024**2,
    )

    print("HTML:", html_path)
    print("JSON:", json_path)

    print("\nPASS: Silhouette visualization generated")


if __name__ == "__main__":
    main()
import argparse
import json
import time

import numpy as np
import plotly.graph_objects as go

from config import (
    PROCESSED_DIR,
    VISUALIZATION_DIR,
    create_output_directories
)


NPZ_PATH = (
    PROCESSED_DIR
    / "yokohama_hybrid_mesh.npz"
)

REPORT_PATH = (
    PROCESSED_DIR
    / "yokohama_hybrid_report.json"
)

OUTPUT_PATH = (
    VISUALIZATION_DIR
    / "yokohama_region_preview.html"
)


def create_lod_trace(
    vertices,
    faces,
    face_lods,
    building_lods,
    lod
):

    selected_faces = faces[
        face_lods == lod
    ]

    if len(selected_faces) == 0:
        return None

    # Extract vertices used by this LOD

    used_indices, inverse = np.unique(
        selected_faces.reshape(-1),
        return_inverse=True
    )

    local_vertices = vertices[
        used_indices
    ].astype(np.float32)

    local_faces = inverse.reshape(
        -1, 3
    ).astype(np.int32)

    building_count = int(
        np.count_nonzero(building_lods == lod)
    )

    colors = {
        1: "#94a3b8",
        2: "#2563eb"
    }

    return go.Mesh3d(

        x=local_vertices[:, 0],
        y=local_vertices[:, 1],
        z=local_vertices[:, 2],

        i=local_faces[:, 0],
        j=local_faces[:, 1],
        k=local_faces[:, 2],

        color=colors[lod],

        name=f"LOD{lod} ({building_count:,} buildings)",

        opacity=1.0,
        flatshading=True,
        showlegend=True,
        hoverinfo="skip",

        lighting=dict(
            ambient=0.65,
            diffuse=0.8,
            specular=0.1,
            roughness=0.8
        )
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--lod",
        choices=["all", "1", "2"],
        default="all"
    )
    parser.add_argument(
        "--radius",
        type=float,
        default=None,
        help="Preview radius in metres"
    )

    parser.add_argument(
        "--center-x",
        type=float,
        default=0.0
    )

    parser.add_argument(
        "--center-y",
        type=float,
        default=0.0
    )
    args = parser.parse_args()

    start = time.perf_counter()

    create_output_directories()

    with REPORT_PATH.open(
        encoding="utf-8"
    ) as f:

        report = json.load(f)

    with np.load(
        NPZ_PATH,
        allow_pickle=False
    ) as data:

        vertices = data["vertices"]
        faces = data["faces"]
        face_lods = data["face_lods"]
        building_lods = data["building_lods"]

        face_building_indices = data[
            "face_building_indices"
        ]
    if args.radius is not None:

        if args.radius <= 0:
            raise ValueError("Radius must be positive")

        # Select vertices within the preview area

        dx = vertices[:, 0] - args.center_x
        dy = vertices[:, 1] - args.center_y

        inside = (
            dx**2 + dy**2 <= args.radius**2
        )

        # Find buildings intersecting the area

        nearby_faces = inside[faces].any(axis=1)

        selected_buildings = np.unique(
            face_building_indices[nearby_faces]
        )

        # Preserve complete building geometry

        mask = np.isin(
            face_building_indices,
            selected_buildings
        )

        faces = faces[mask]
        face_lods = face_lods[mask]

        building_lods = building_lods[
            selected_buildings
        ]

        if len(faces) == 0:
            raise ValueError("No buildings in preview area")

        print("Preview radius:", args.radius)
        print("Selected buildings:", len(selected_buildings))
        print("Selected triangles:", len(faces))
    print("=== Regional visualization ===")

    print("Vertices:", len(vertices))
    print("Triangles:", len(faces))

    selected_lods = (
        [1, 2]
        if args.lod == "all"
        else [int(args.lod)]
    )

    fig = go.Figure()

    for lod in selected_lods:

        print(
            f"Creating LOD{lod} trace...",
            flush=True
        )

        trace = create_lod_trace(
            vertices,
            faces,
            face_lods,
            building_lods,
            lod
        )

        if trace is not None:
            fig.add_trace(trace)

    displayed_buildings = int(
        np.count_nonzero(
            np.isin(building_lods, selected_lods)
        )
    )

    displayed_triangles = int(
        np.count_nonzero(
            np.isin(face_lods, selected_lods)
        )
    )

    fig.update_layout(

        title=(
            "PhotoCycle | Yokohama 3D Model"
            f"<br><sup>"
            f"{displayed_buildings:,} buildings | "
            f"{displayed_triangles:,} triangles"
            f"</sup>"
        ),

        scene=dict(

            xaxis_title="East (m)",
            yaxis_title="North (m)",
            zaxis_title="Elevation (m)",

            aspectmode="data",

            camera=dict(
                eye=dict(
                    x=1.5,
                    y=-1.5,
                    z=0.9
                )
            )
        ),

        legend=dict(
            x=0.01,
            y=0.99
        ),

        margin=dict(
            l=0,
            r=0,
            t=70,
            b=0
        ),

        template="plotly_white"
    )

    output_path = OUTPUT_PATH

    if args.lod != "all":

        output_path = OUTPUT_PATH.with_name(
            f"yokohama_lod{args.lod}_preview.html"
        )
    if args.radius is not None:

        output_path = output_path.with_name(
            f"{output_path.stem}_r{args.radius:g}.html"
        )
    print("Writing HTML...", flush=True)

    fig.write_html(
        output_path,
        include_plotlyjs=True,
        full_html=True
    )

    print(
        "HTML size (MiB):",
        round(
            output_path.stat().st_size / 1024**2,
            2
        )
    )

    print(
        "Elapsed seconds:",
        round(time.perf_counter() - start, 3)
    )

    print("Output:", output_path)
    print("Result: PASS")


if __name__ == "__main__":
    main()
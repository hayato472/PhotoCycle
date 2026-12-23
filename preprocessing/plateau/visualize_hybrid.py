from pathlib import Path

import numpy as np
import plotly.graph_objects as go


ROOT_DIR = Path(__file__).resolve().parents[2]

MESH_PATH = (
    ROOT_DIR
    / "data/processed/buildings"
    / "53391540_hybrid_mesh.npz"
)

OUTPUT_PATH = (
    ROOT_DIR
    / "data/visualization/plateau"
    / "53391540_hybrid_preview.html"
)


def main():

    with np.load(MESH_PATH, allow_pickle=False) as data:

        vertices = data["vertices"]
        faces = data["faces"]

        face_lods = data["face_lods"]
        building_lods = data["building_lods"]

        building_ids = data["building_ids"]

        face_building_indices = data[
            "face_building_indices"
        ]

    fig = go.Figure()

    colors = {
        1: "#94a3b8",
        2: "#2563eb"
    }

    for lod in [1, 2]:

        mask = face_lods == lod

        selected_faces = faces[mask]

        if len(selected_faces) == 0:
            continue

        used_indices, inverse = np.unique(
            selected_faces.ravel(),
            return_inverse=True
        )

        lod_vertices = vertices[used_indices]

        lod_faces = inverse.reshape(-1, 3)

        vertex_labels = np.full(
            len(lod_vertices),
            "",
            dtype=object
        )

        selected_building_indices = (
            face_building_indices[mask]
        )

        labels = building_ids[
            selected_building_indices
        ]

        vertex_labels[lod_faces.ravel()] = (
            np.repeat(labels, 3)
        )

        building_count = int(
            np.count_nonzero(building_lods == lod)
        )

        fig.add_trace(
            go.Mesh3d(

                x=lod_vertices[:, 0],
                y=lod_vertices[:, 1],
                z=lod_vertices[:, 2],

                i=lod_faces[:, 0],
                j=lod_faces[:, 1],
                k=lod_faces[:, 2],

                color=colors[lod],

                name=f"LOD{lod} ({building_count} buildings)",

                customdata=vertex_labels,

                hovertemplate=(
                    f"LOD: {lod}<br>"
                    "Building ID: %{customdata}<br>"
                    "East: %{x:.2f} m<br>"
                    "North: %{y:.2f} m<br>"
                    "Height: %{z:.2f} m"
                    "<extra></extra>"
                ),

                opacity=1.0,
                flatshading=True,
                showlegend=True,

                lighting=dict(
                    ambient=0.6,
                    diffuse=0.8,
                    specular=0.1
                )
            )
        )

    fig.update_layout(

        title="PhotoCycle - PLATEAU Hybrid Model",

        scene=dict(

            xaxis_title="East (m)",
            yaxis_title="North (m)",
            zaxis_title="Height (m)",

            aspectmode="data",

            camera=dict(
                eye=dict(
                    x=1.5,
                    y=-1.5,
                    z=1.0
                )
            )
        ),

        margin=dict(
            l=0,
            r=0,
            b=0,
            t=50
        )
    )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    fig.write_html(
        str(OUTPUT_PATH),
        include_plotlyjs=True
    )

    print("=== Hybrid visualization ===")
    print("Buildings:", len(building_ids))
    print("LOD1:", np.count_nonzero(building_lods == 1))
    print("LOD2:", np.count_nonzero(building_lods == 2))
    print("Vertices:", len(vertices))
    print("Triangles:", len(faces))
    print("Output:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
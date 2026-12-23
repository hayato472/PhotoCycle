from pathlib import Path

import numpy as np
import plotly.graph_objects as go


ROOT_DIR = Path(__file__).resolve().parents[2]

MESH_PATH = (
    ROOT_DIR
    / "data/processed/buildings"
    / "53391540_lod1_mesh.npz"
)

OUTPUT_DIR = (
    ROOT_DIR
    / "data/visualization/plateau"
)

OUTPUT_PATH = OUTPUT_DIR / "53391540_preview.html"


def main():

    with np.load(MESH_PATH, allow_pickle=False) as data:

        vertices = data["vertices"]
        faces = data["faces"]

        building_indices = data[
            "face_building_indices"
        ]

        building_ids = data["building_ids"]

    figure = go.Figure(
        data=[
            go.Mesh3d(
                x=vertices[:, 0],
                y=vertices[:, 1],
                z=vertices[:, 2],

                i=faces[:, 0],
                j=faces[:, 1],
                k=faces[:, 2],

                color="lightsteelblue",
                opacity=1.0,
                flatshading=True,

                lighting=dict(
                    ambient=0.6,
                    diffuse=0.8,
                    specular=0.1
                ),

                hoverinfo="skip"
            )
        ]
    )

    figure.update_layout(
        title=(
            "PhotoCycle - PLATEAU LOD1 "
            "53391540"
        ),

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
            l=0, r=0, t=50, b=0
        )
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    figure.write_html(
        OUTPUT_PATH,
        include_plotlyjs=True
    )

    print("=== Visualization ===")
    print("Buildings:", len(building_ids))
    print("Vertices:", len(vertices))
    print("Triangles:", len(faces))
    print("Output:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
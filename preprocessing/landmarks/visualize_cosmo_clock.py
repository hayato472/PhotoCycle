
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots


ROOT_DIR = Path(__file__).resolve().parents[2]

COSMO_PATH = (
    ROOT_DIR
    / "data/processed/landmarks/cosmo_clock_21.npz"
)

BUILDING_PATH = (
    ROOT_DIR
    / "data/processed/buildings/yokohama_hybrid_mesh.npz"
)

OUTPUT_PATH = (
    ROOT_DIR
    / "data/visualization/landmarks/cosmo_clock_21.html"
)

CENTER_EAST = 160.49561685
CENTER_NORTH = 41.20414792

SEARCH_RADIUS = 250.0


def load_cosmo_clock():

    with np.load(
        COSMO_PATH,
        allow_pickle=False,
    ) as data:

        return (
            data["vertices"],
            data["faces"],
        )


def load_nearby_buildings():

    with np.load(
        BUILDING_PATH,
        allow_pickle=False,
    ) as data:

        vertices = data["vertices"]
        faces = data["faces"]
        indices = data["face_building_indices"]

        distance = np.hypot(
            vertices[:, 0] - CENTER_EAST,
            vertices[:, 1] - CENTER_NORTH,
        )

        nearby_vertices = (
            distance <= SEARCH_RADIUS
        )

        nearby_faces = np.any(
            nearby_vertices[faces],
            axis=1,
        )

        selected_buildings = np.unique(
            indices[nearby_faces]
        )

        selected_faces = faces[
            np.isin(
                indices,
                selected_buildings,
            )
        ]

        used_vertices, inverse = np.unique(
            selected_faces,
            return_inverse=True,
        )

        return (
            vertices[used_vertices],
            inverse.reshape(-1, 3),
            len(selected_buildings),
        )


def create_mesh(
    vertices,
    faces,
    name,
    color,
    opacity=1.0,
):

    return go.Mesh3d(
        x=vertices[:, 0],
        y=vertices[:, 1],
        z=vertices[:, 2],
        i=faces[:, 0],
        j=faces[:, 1],
        k=faces[:, 2],
        name=name,
        color=color,
        opacity=opacity,
        flatshading=True,
        showlegend=True,
        lighting=dict(
            ambient=0.6,
            diffuse=0.8,
            specular=0.15,
            roughness=0.8,
        ),
    )


def main():

    cosmo_vertices, cosmo_faces = (
        load_cosmo_clock()
    )

    (
        building_vertices,
        building_faces,
        building_count,
    ) = load_nearby_buildings()

    fig = make_subplots(
        rows=1,
        cols=2,
        specs=[
            [
                {"type": "scene"},
                {"type": "scene"},
            ]
        ],
        subplot_titles=[
            "Cosmo Clock 21 - Synthetic Model",
            "Cosmo Clock 21 + PLATEAU",
        ],
        horizontal_spacing=0.03,
    )

    fig.add_trace(
        create_mesh(
            cosmo_vertices,
            cosmo_faces,
            "Synthetic wheel",
            "#e58b35",
        ),
        row=1,
        col=1,
    )

    fig.add_trace(
        create_mesh(
            building_vertices,
            building_faces,
            "PLATEAU buildings",
            "#9ba7b4",
        ),
        row=1,
        col=2,
    )

    fig.add_trace(
        create_mesh(
            cosmo_vertices,
            cosmo_faces,
            "Synthetic wheel",
            "#e58b35",
        ),
        row=1,
        col=2,
    )

    fig.update_scenes(
        aspectmode="data",
        xaxis_title="East (m)",
        yaxis_title="North (m)",
        zaxis_title="Elevation (m)",
        camera=dict(
            eye=dict(
                x=2.2,
                y=0.7,
                z=0.7,
            )
        ),
    )

    fig.update_layout(
        title="PhotoCycle - Cosmo Clock 21",
        template="plotly_white",
        height=780,
        margin=dict(
            l=0,
            r=0,
            t=80,
            b=0,
        ),
    )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig.write_html(
        OUTPUT_PATH,
        include_plotlyjs=True,
    )

    print("Cosmo vertices:", len(cosmo_vertices))
    print("Cosmo triangles:", len(cosmo_faces))
    print("Nearby buildings:", building_count)
    print("Building triangles:", len(building_faces))
    print("Output:", OUTPUT_PATH)

    print(
        "HTML size MB:",
        round(
            OUTPUT_PATH.stat().st_size / 1024**2,
            2,
        ),
    )

    print("\nPASS: Cosmo Clock visualization")


if __name__ == "__main__":
    main()

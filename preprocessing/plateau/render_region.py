import time

import numpy as np
import pyvista as pv

from config import (
    PROCESSED_DIR,
    VISUALIZATION_DIR,
    create_output_directories
)


NPZ_PATH = (
    PROCESSED_DIR
    / "yokohama_hybrid_mesh.npz"
)


def main():

    start = time.perf_counter()

    create_output_directories()

    print("Loading regional mesh...", flush=True)

    with np.load(NPZ_PATH, allow_pickle=False) as data:

        vertices = data["vertices"]
        faces = data["faces"]
        face_lods = data["face_lods"]

    print("Vertices:", len(vertices))
    print("Triangles:", len(faces))

    # Convert triangle indices to VTK format

    vtk_faces = np.column_stack([
        np.full(len(faces), 3, dtype=np.int64),
        faces
    ]).reshape(-1)

    mesh = pv.PolyData(
        vertices,
        vtk_faces
    )

    mesh.cell_data["LOD"] = face_lods

    print("Creating renderer...", flush=True)

    plotter = pv.Plotter(
        off_screen=True,
        window_size=(2400, 1800)
    )

    plotter.set_background("#e8eef5")

    plotter.add_mesh(
        mesh,
        scalars="LOD",
        cmap=["#94a3b8", "#2563eb"],
        clim=[1, 2],
        categories=True,
        show_scalar_bar=False,
        show_edges=False,
        smooth_shading=False,
        ambient=0.35,
        diffuse=0.8
    )

    plotter.add_axes()

    plotter.add_text(
        "PhotoCycle | Yokohama 3D Model",
        position="upper_left",
        font_size=16,
        color="black"
    )

    plotter.add_text(
        "LOD1: Gray / LOD2: Blue",
        position="lower_left",
        font_size=12,
        color="black"
    )

    # Isometric view

    plotter.view_isometric()
    plotter.reset_camera()

    output_path = (
        VISUALIZATION_DIR
        / "yokohama_region_overview.png"
    )

    print("Rendering overview...", flush=True)

    try:

        plotter.show(
            screenshot=str(output_path),
            auto_close=False
        )

        # Top-down view

        plotter.view_xy()
        plotter.reset_camera()

        top_path = (
            VISUALIZATION_DIR
            / "yokohama_region_top.png"
        )

        print("Rendering top view...", flush=True)

        plotter.screenshot(str(top_path))

    finally:

        plotter.close()

    print("Overview:", output_path)
    print("Top view:", top_path)

    print(
        "Elapsed seconds:",
        round(time.perf_counter() - start, 3)
    )

    print("Result: PASS")


if __name__ == "__main__":
    main()
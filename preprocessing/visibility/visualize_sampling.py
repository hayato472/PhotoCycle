
"""Visualize experimental celestial disk sampling methods."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle

from src.algorithm.visibility.celestial_disk import CelestialDisk

from .sampling_candidates import (
    sample_sunflower,
    sample_monte_carlo,
    sample_grid,
    sample_concentric,
    sample_sobol,
    sample_halton,
    sample_stratified,
)

from .solid_angle import (
    equal_solid_angle_coordinates,
)

from .disk_projection import (
    project_disk_samples,
)


ROOT_DIR = Path(__file__).resolve().parents[2]

OUTPUT_DIR = (
    ROOT_DIR / "data" / "visualization" / "visibility"
)

SEED = 42
DPI = 180

METHODS = {
    "Sunflower": sample_sunflower,
    "Monte Carlo": lambda n: sample_monte_carlo(n, seed=SEED),
    "Grid": sample_grid,
    "Concentric": sample_concentric,
    "Sobol": lambda n: sample_sobol(n, seed=SEED),
    "Halton": lambda n: sample_halton(n, seed=SEED),
    "Stratified": lambda n: sample_stratified(n, seed=SEED),
}

COLORS = {
    "sample": "#2563eb",
    "visible": "#d97706",
    "blocked": "#475569",
    "boundary": "#94a3b8",
    "original": "#94a3b8",
    "corrected": "#2563eb",
}

OCCLUSION_MODELS = (
    "Straight edge",
    "Building corner",
    "Narrow gap",
    "Small obstacle",
    "Multiple buildings",
)


def configure_disk_axis(ax):
    """Configure a two-dimensional unit disk axis."""

    ax.add_patch(
        Circle(
            (0, 0),
            radius=1,
            fill=False,
            edgecolor=COLORS["boundary"],
            linewidth=1.2,
        )
    )

    ax.set_xlim(-1.08, 1.08)
    ax.set_ylim(-1.08, 1.08)
    ax.set_aspect("equal")

    ax.set_xticks([-1, 0, 1])
    ax.set_yticks([-1, 0, 1])

    ax.grid(
        alpha=0.15,
        linewidth=0.5,
    )


def save_figure(fig, filename):
    """Save and close a Matplotlib figure."""

    path = OUTPUT_DIR / filename

    fig.savefig(
        path,
        dpi=DPI,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print(f"Saved: {path.name}")


def draw_samples(ax, sampling):
    """Draw sample positions with weight-dependent marker sizes."""

    coordinates = sampling.coordinates
    weights = sampling.weights

    marker_sizes = np.clip(
        10.0 * weights * sampling.actual_count,
        2.0,
        30.0,
    )

    ax.scatter(
        coordinates[:, 0],
        coordinates[:, 1],
        s=marker_sizes,
        color=COLORS["sample"],
        alpha=0.85,
        linewidths=0,
    )

    configure_disk_axis(ax)


def visualize_methods(count=128):
    """Compare all sampling methods at a common requested count."""

    fig, axes = plt.subplots(
        2, 4,
        figsize=(15, 8),
        constrained_layout=True,
    )

    summary = []

    for ax, (name, generator) in zip(
        axes.flat,
        METHODS.items(),
    ):
        sampling = generator(count)

        draw_samples(ax, sampling)

        ax.set_title(
            f"{name}\n"
            f"Requested: {count} / "
            f"Actual: {sampling.actual_count}",
            fontsize=11,
        )

        summary.append({
            "method": name,
            "requested_count": count,
            "actual_count": sampling.actual_count,
            "weight_sum": float(sampling.weights.sum()),
            "minimum_weight": float(sampling.weights.min()),
            "maximum_weight": float(sampling.weights.max()),
        })

    axes.flat[-1].axis("off")

    fig.suptitle(
        "Comparison of Celestial Disk Sampling Methods",
        fontsize=16,
    )

    save_figure(fig, "sampling_methods.png")

    return summary


def visualize_counts():
    """Compare the spatial distributions at increasing counts."""

    counts = [32, 128, 512]

    fig, axes = plt.subplots(
        len(METHODS),
        len(counts),
        figsize=(10, 20),
        constrained_layout=True,
    )

    for row, (name, generator) in enumerate(
        METHODS.items()
    ):
        for col, count in enumerate(counts):

            sampling = generator(count)

            ax = axes[row, col]

            draw_samples(ax, sampling)

            ax.set_title(
                f"{name}: "
                f"{sampling.actual_count} points",
                fontsize=10,
            )

    fig.suptitle(
        "Effect of Increasing Sample Count",
        fontsize=16,
    )

    save_figure(fig, "sampling_counts.png")


def visualize_solid_angle():
    """Compare the original and corrected disk coordinates."""

    diameters = [0.54, 30.0, 120.0, 179.0]

    sampling = sample_sunflower(128)
    original = sampling.coordinates

    fig, axes = plt.subplots(
        2, len(diameters),
        figsize=(15, 8),
        constrained_layout=True,
    )

    summary = []

    for col, diameter in enumerate(diameters):

        corrected = equal_solid_angle_coordinates(
            original,
            diameter,
        )

        ax = axes[0, col]

        ax.scatter(
            original[:, 0],
            original[:, 1],
            s=14,
            color=COLORS["original"],
            alpha=0.8,
            label="Original",
        )

        ax.scatter(
            corrected[:, 0],
            corrected[:, 1],
            s=8,
            color=COLORS["corrected"],
            label="Corrected",
        )

        for p, q in zip(original, corrected):
            ax.plot(
                [p[0], q[0]],
                [p[1], q[1]],
                color=COLORS["boundary"],
                linewidth=0.6,
            )

        configure_disk_axis(ax)

        ax.set_title(
            f"Diameter: {diameter} deg"
        )

        if col == 0:
            ax.legend(fontsize=8)

        radii = np.linspace(0, 1, 1001)

        radial_points = np.column_stack((
            radii,
            np.zeros_like(radii),
        ))

        radial_corrected = (
            equal_solid_angle_coordinates(
                radial_points,
                diameter,
            )
        )

        displacement = (
            radial_corrected[:, 0] - radii
        )

        ax = axes[1, col]

        ax.plot(
            radii,
            displacement,
            color=COLORS["corrected"],
        )

        ax.set_xlabel("Original radius")
        ax.set_ylabel("Radial displacement")
        ax.grid(alpha=0.25)

        max_displacement = float(
            np.max(np.abs(displacement))
        )

        summary.append({
            "angular_diameter_deg": diameter,
            "maximum_radial_displacement": max_displacement,
        })

    fig.suptitle(
        "Equal-Solid-Angle Correction",
        fontsize=16,
    )

    save_figure(
        fig,
        "solid_angle_comparison.png",
    )

    return summary


def visualize_projected_directions():
    """Visualize projected direction vectors in ENU coordinates."""

    sampling = sample_sunflower(128)

    diameters = [0.54, 60.0]

    fig = plt.figure(
        figsize=(14, 7),
        constrained_layout=True,
    )

    summary = []

    for index, diameter in enumerate(diameters):

        disk = CelestialDisk(
            azimuth_deg=180.0,
            altitude_deg=30.0,
            angular_diameter_deg=diameter,
        )

        result = project_disk_samples(
            disk,
            sampling,
        )

        directions = result.directions

        center = disk.center_direction

        ax = fig.add_subplot(
            1, 2, index + 1,
            projection="3d",
        )

        for direction in directions:
            ax.plot(
                [0, direction[0]],
                [0, direction[1]],
                [0, direction[2]],
                color=COLORS["sample"],
                alpha=0.12,
                linewidth=0.6,
            )

        ax.scatter(
            directions[:, 0],
            directions[:, 1],
            directions[:, 2],
            color=COLORS["sample"],
            s=10,
        )

        ax.plot(
            [0, center[0]],
            [0, center[1]],
            [0, center[2]],
            color="#d97706",
            linewidth=2.5,
            label="Center direction",
        )

        angles = np.linspace(
            0, 2*np.pi, 361
        )

        boundary_points = np.column_stack((
            np.cos(angles),
            np.sin(angles),
        ))

        boundary = disk.directions_at(
            boundary_points
        )

        ax.plot(
            boundary[:, 0],
            boundary[:, 1],
            boundary[:, 2],
            color="#475569",
            linewidth=1.2,
        )

        ax.scatter(
            [0], [0], [0],
            color="black",
            s=20,
        )

        ax.set_xlabel("East")
        ax.set_ylabel("North")
        ax.set_zlabel("Up")

        ax.set_xlim(-1, 1)
        ax.set_ylim(-1, 1)
        ax.set_zlim(-1, 1)

        ax.set_box_aspect((1, 1, 1))

        ax.view_init(
            elev=22,
            azim=35,
        )

        ax.set_title(
            f"Angular diameter: {diameter} deg"
        )

        ax.legend(fontsize=8)

        norms = np.linalg.norm(
            directions,
            axis=1,
        )

        summary.append({
            "angular_diameter_deg": diameter,
            "sample_count": result.actual_count,
            "solid_angle_sr": result.solid_angle_sr,
            "maximum_norm_error": float(
                np.max(np.abs(norms - 1))
            ),
        })

    fig.suptitle(
        "Projected Celestial Disk Directions in ENU",
        fontsize=16,
    )

    save_figure(
        fig,
        "projected_directions.png",
    )

    return summary


def blocked_mask(coordinates, model):
    """Return a synthetic occlusion mask in source disk space."""

    x = coordinates[:, 0]
    y = coordinates[:, 1]

    if model == "Straight edge":
        return y <= -0.2

    if model == "Building corner":
        return (x >= 0.1) & (y <= 0.15)

    if model == "Narrow gap":
        return np.abs(x) >= 0.1

    if model == "Small obstacle":
        return (
            (x - 0.25)**2
            + (y - 0.15)**2
        ) <= 0.18**2

    if model == "Multiple buildings":
        left_building = x <= -0.25
        bottom_building = y <= -0.35

        circular_obstacle = (
            (x - 0.45)**2
            + (y - 0.45)**2
        ) <= 0.2**2

        return (
            left_building
            | bottom_building
            | circular_obstacle
        )

    raise ValueError(
        f"Unknown occlusion model: {model}"
    )


def estimate_visible_fraction(sampling, model):
    """Estimate visible fraction using normalized sample weights."""

    blocked = blocked_mask(
        sampling.coordinates,
        model,
    )

    return float(
        np.sum(sampling.weights[~blocked])
    )


def draw_occlusion_background(ax, model):
    """Draw a synthetic occlusion region."""

    values = np.linspace(-1, 1, 501)

    x, y = np.meshgrid(values, values)

    coordinates = np.column_stack((
        x.ravel(),
        y.ravel(),
    ))

    blocked = blocked_mask(
        coordinates,
        model,
    ).reshape(x.shape)

    inside = x*x + y*y <= 1.0

    field = np.ma.masked_where(
        ~inside,
        blocked.astype(float),
    )

    ax.contourf(
        x,
        y,
        field,
        levels=[-0.5, 0.5, 1.5],
        colors=["#fef3c7", "#cbd5e1"],
    )


def draw_occlusion_samples(ax, sampling, model):
    """Draw visible and blocked samples."""

    draw_occlusion_background(
        ax,
        model,
    )

    coordinates = sampling.coordinates

    blocked = blocked_mask(
        coordinates,
        model,
    )

    visible = ~blocked

    sizes = np.clip(
        12 * sampling.weights * sampling.actual_count,
        3,
        35,
    )

    ax.scatter(
        coordinates[visible, 0],
        coordinates[visible, 1],
        s=sizes[visible],
        color=COLORS["visible"],
        linewidths=0,
    )

    ax.scatter(
        coordinates[blocked, 0],
        coordinates[blocked, 1],
        s=sizes[blocked],
        color=COLORS["blocked"],
        linewidths=0,
    )

    configure_disk_axis(ax)


def visualize_occlusion_examples():
    """Visualize five synthetic occlusion scenarios."""

    sampling = sample_sunflower(128)

    fig, axes = plt.subplots(
        2, 3,
        figsize=(12, 8),
        constrained_layout=True,
    )

    summary = []

    for ax, model in zip(
        axes.flat,
        OCCLUSION_MODELS,
    ):
        draw_occlusion_samples(
            ax,
            sampling,
            model,
        )

        visible = estimate_visible_fraction(
            sampling,
            model,
        )

        ax.set_title(
            f"{model}\n"
            f"Estimated visible: {visible*100:.2f}%"
        )

        summary.append({
            "model": model,
            "method": "Sunflower",
            "sample_count": sampling.actual_count,
            "estimated_visible_fraction": visible,
        })

    axes.flat[-1].axis("off")

    fig.suptitle(
        "Synthetic Occlusion Examples",
        fontsize=16,
    )

    save_figure(
        fig,
        "occlusion_examples.png",
    )

    return summary


def visualize_occlusion_comparison():
    """Compare all methods under the same synthetic occlusions."""

    count = 128

    fig, axes = plt.subplots(
        len(METHODS),
        len(OCCLUSION_MODELS),
        figsize=(17, 21),
        constrained_layout=True,
    )

    summary = []

    for row, (name, generator) in enumerate(
        METHODS.items()
    ):
        sampling = generator(count)

        for col, model in enumerate(
            OCCLUSION_MODELS
        ):
            ax = axes[row, col]

            draw_occlusion_samples(
                ax,
                sampling,
                model,
            )

            visible = estimate_visible_fraction(
                sampling,
                model,
            )

            ax.set_title(
                f"{name} / {model}\n"
                f"Visible: {visible*100:.2f}%",
                fontsize=9,
            )

            summary.append({
                "method": name,
                "model": model,
                "requested_count": count,
                "actual_count": sampling.actual_count,
                "estimated_visible_fraction": visible,
            })

    fig.suptitle(
        "Sampling Methods under Synthetic Occlusion",
        fontsize=16,
    )

    save_figure(
        fig,
        "occlusion_comparison.png",
    )

    return summary


def main():
    """Generate all experimental visualization artifacts."""

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("Output directory:", OUTPUT_DIR)
    print("NumPy version:", np.__version__)
    print("Matplotlib version:", matplotlib.__version__)
    print("Random seed:", SEED)

    summary = {
        "schema_version": 1,
        "random_seed": SEED,
        "numpy_version": np.__version__,
        "matplotlib_version": matplotlib.__version__,
        "sampling_methods": visualize_methods(),
    }

    visualize_counts()

    summary["solid_angle"] = (
        visualize_solid_angle()
    )

    summary["projected_directions"] = (
        visualize_projected_directions()
    )

    summary["occlusion_examples"] = (
        visualize_occlusion_examples()
    )

    summary["occlusion_comparison"] = (
        visualize_occlusion_comparison()
    )

    summary["limitations"] = [
        "Synthetic occlusion models in source disk coordinates.",
        "No PLATEAU building raycasting.",
        "No terrain, atmosphere, or weather evaluation.",
        "Estimated fractions are not analytical reference values.",
        "Fixed random seed for visualization only.",
    ]

    summary_path = (
        OUTPUT_DIR / "visualization_summary.json"
    )

    summary_path.write_text(
        json.dumps(
            summary,
            indent=2,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )

    print(f"Saved: {summary_path.name}")

    print("\nALL VISUALIZATIONS COMPLETED")


if __name__ == "__main__":
    main()

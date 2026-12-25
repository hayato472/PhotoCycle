"""Inspect floating-point errors at geoid grid boundaries."""

from pathlib import Path

import numpy as np
import rasterio


ROOT_DIR = Path(__file__).resolve().parents[2]

GRID_PATH = (
    ROOT_DIR
    / "data"
    / "raw"
    / "geoid"
    / "jp_gsi_gsigeo2011.tif"
)


def inspect_points(
    name,
    transform,
    width,
    height,
    expected_u,
    expected_v,
):

    expected_u = np.asarray(
        expected_u,
        dtype=np.float64,
    )

    expected_v = np.asarray(
        expected_v,
        dtype=np.float64,
    )

    # Convert center-based grid indices to coordinates.
    longitudes, latitudes = transform * (
        expected_u + 0.5,
        expected_v + 0.5,
    )

    # Convert geographic coordinates back to grid indices.
    inverse_transform = ~transform

    columns, rows = inverse_transform * (
        longitudes,
        latitudes,
    )

    actual_u = columns - 0.5
    actual_v = rows - 0.5

    error_u = actual_u - expected_u
    error_v = actual_v - expected_v

    expected_inside = (
        (expected_u >= 0)
        & (expected_u <= width - 1)
        & (expected_v >= 0)
        & (expected_v <= height - 1)
    )

    actual_inside = (
        (actual_u >= 0)
        & (actual_u <= width - 1)
        & (actual_v >= 0)
        & (actual_v <= height - 1)
    )

    false_rejections = (
        expected_inside & ~actual_inside
    )

    false_acceptances = (
        ~expected_inside & actual_inside
    )

    print(f"\n{name}")
    print("-" * 60)

    print(f"Points: {expected_u.size}")

    print(
        f"Max absolute column error: "
        f"{np.max(np.abs(error_u)):.15e}"
    )

    print(
        f"Max absolute row error: "
        f"{np.max(np.abs(error_v)):.15e}"
    )

    print(
        f"Column RMSE: "
        f"{np.sqrt(np.mean(error_u**2)):.15e}"
    )

    print(
        f"Row RMSE: "
        f"{np.sqrt(np.mean(error_v**2)):.15e}"
    )

    print(
        f"Expected inside: "
        f"{np.count_nonzero(expected_inside)}"
    )

    print(
        f"Actual inside: "
        f"{np.count_nonzero(actual_inside)}"
    )

    print(
        f"False rejections: "
        f"{np.count_nonzero(false_rejections)}"
    )

    print(
        f"False acceptances: "
        f"{np.count_nonzero(false_acceptances)}"
    )

    mismatch_indices = np.flatnonzero(
        expected_inside != actual_inside
    )

    for index in mismatch_indices[:5]:

        print(f"\n  Mismatch index: {index}")

        print(
            f"  Expected (u, v): "
            f"({expected_u[index]:.15e}, "
            f"{expected_v[index]:.15e})"
        )

        print(
            f"  Actual (u, v): "
            f"({actual_u[index]:.15e}, "
            f"{actual_v[index]:.15e})"
        )

        print(
            f"  Latitude: "
            f"{latitudes[index]:.15f}"
        )

        print(
            f"  Longitude: "
            f"{longitudes[index]:.15f}"
        )

    return {
        "points": expected_u.size,
        "max_error_u": float(
            np.max(np.abs(error_u))
        ),
        "max_error_v": float(
            np.max(np.abs(error_v))
        ),
        "false_rejections": int(
            np.count_nonzero(false_rejections)
        ),
        "false_acceptances": int(
            np.count_nonzero(false_acceptances)
        ),
    }


def main():

    print("=" * 60)
    print("Geoid grid boundary inspection")
    print("=" * 60)

    with rasterio.open(GRID_PATH) as dataset:

        transform = dataset.transform
        width = dataset.width
        height = dataset.height

    print(f"Grid: {GRID_PATH}")
    print(f"Width: {width}")
    print(f"Height: {height}")

    print(f"\nTransform:\n{transform}")

    print(
        f"\nLongitude resolution: "
        f"{transform.a:.16f}"
    )

    print(
        f"Latitude resolution: "
        f"{abs(transform.e):.16f}"
    )

    results = []

    # 1. Four corners.

    results.append(
        inspect_points(
            "Four corners",
            transform,
            width,
            height,
            [0, width - 1, 0, width - 1],
            [0, 0, height - 1, height - 1],
        )
    )

    # 2. North boundary.

    results.append(
        inspect_points(
            "North boundary",
            transform,
            width,
            height,
            np.arange(width),
            np.zeros(width),
        )
    )

    # 3. South boundary.

    results.append(
        inspect_points(
            "South boundary",
            transform,
            width,
            height,
            np.arange(width),
            np.full(height if False else width, height - 1),
        )
    )

    # 4. West boundary.

    results.append(
        inspect_points(
            "West boundary",
            transform,
            width,
            height,
            np.zeros(height),
            np.arange(height),
        )
    )

    # 5. East boundary.

    results.append(
        inspect_points(
            "East boundary",
            transform,
            width,
            height,
            np.full(height, width - 1),
            np.arange(height),
        )
    )

    # 6. All grid centers.

    columns, rows = np.meshgrid(
        np.arange(width, dtype=np.float64),
        np.arange(height, dtype=np.float64),
    )

    results.append(
        inspect_points(
            "All grid centers",
            transform,
            width,
            height,
            columns.ravel(),
            rows.ravel(),
        )
    )

    del columns, rows

    # 7. Random interior points.

    rng = np.random.default_rng(42)

    results.append(
        inspect_points(
            "Random interior points",
            transform,
            width,
            height,
            rng.uniform(0, width - 1, 100_000),
            rng.uniform(0, height - 1, 100_000),
        )
    )

    # 8. Points close to each boundary.

    offsets = [
        1e-14,
        1e-13,
        1e-12,
        1e-11,
        1e-10,
        1e-9,
        1e-8,
        1e-7,
        1e-6,
    ]

    for epsilon in offsets:

        middle_u = (width - 1) / 2
        middle_v = (height - 1) / 2

        results.append(
            inspect_points(
                f"Near-boundary points: "
                f"epsilon={epsilon:.1e}",
                transform,
                width,
                height,
                [
                    -epsilon,
                    epsilon,
                    width - 1 - epsilon,
                    width - 1 + epsilon,
                    middle_u,
                    middle_u,
                    middle_u,
                    middle_u,
                ],
                [
                    middle_v,
                    middle_v,
                    middle_v,
                    middle_v,
                    -epsilon,
                    epsilon,
                    height - 1 - epsilon,
                    height - 1 + epsilon,
                ],
            )
        )

    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)

    print(
        f"Total inspected points: "
        f"{sum(r['points'] for r in results):,}"
    )

    print(
        f"Maximum column error: "
        f"{max(r['max_error_u'] for r in results):.15e}"
    )

    print(
        f"Maximum row error: "
        f"{max(r['max_error_v'] for r in results):.15e}"
    )

    print(
        f"Total false rejections: "
        f"{sum(r['false_rejections'] for r in results):,}"
    )

    print(
        f"Total false acceptances: "
        f"{sum(r['false_acceptances'] for r in results):,}"
    )

    print("\nInspection completed.")


if __name__ == "__main__":
    main()
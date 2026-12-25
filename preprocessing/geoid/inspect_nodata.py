"""Inspect valid and NoData interpolation regions."""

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


def print_section(title):

    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def inspect_grid():

    with rasterio.open(GRID_PATH) as dataset:

        masked_values = dataset.read(
            1,
            masked=True,
        )

        values = np.asarray(
            masked_values.data
        )

        valid = (
            ~np.ma.getmaskarray(masked_values)
            & np.isfinite(values)
            & (values != dataset.nodata)
        )

        transform = dataset.transform

        height, width = values.shape

        print_section("Grid information")

        print(f"Path: {GRID_PATH}")
        print(f"Width: {width:,}")
        print(f"Height: {height:,}")
        print(f"CRS: {dataset.crs}")
        print(f"NoData value: {dataset.nodata}")
        print(f"Data type: {values.dtype}")
        print(f"Transform: {transform}")

        total = valid.size
        valid_count = int(valid.sum())
        invalid_count = total - valid_count

        print_section("Grid sample classification")

        print(f"Total samples: {total:,}")

        print(
            f"Valid samples: {valid_count:,}"
            f" ({valid_count / total * 100:.6f}%)"
        )

        print(
            f"Invalid samples: {invalid_count:,}"
            f" ({invalid_count / total * 100:.6f}%)"
        )

        # Each interpolation cell consists of
        # four neighboring grid samples.

        neighbor_counts = (
            valid[:-1, :-1].astype(np.uint8)
            + valid[:-1, 1:].astype(np.uint8)
            + valid[1:, :-1].astype(np.uint8)
            + valid[1:, 1:].astype(np.uint8)
        )

        total_cells = neighbor_counts.size

        distribution = np.bincount(
            neighbor_counts.ravel(),
            minlength=5,
        )

        print_section(
            "Interpolation cell classification"
        )

        print(
            f"Interpolation cells: "
            f"{total_cells:,}"
        )

        for count, frequency in enumerate(
            distribution
        ):

            percentage = (
                frequency / total_cells * 100
            )

            print(
                f"{count} valid neighbors:"
                f" {frequency:,}"
                f" ({percentage:.6f}%)"
            )

        fully_valid = int(distribution[4])

        fully_invalid = int(distribution[0])

        mixed = int(
            distribution[1:4].sum()
        )

        print()
        print(
            f"Interpolatable cells: "
            f"{fully_valid:,}"
        )

        print(
            f"Mixed valid/NoData cells: "
            f"{mixed:,}"
        )

        print(
            f"Fully NoData cells: "
            f"{fully_invalid:,}"
        )

        assert (
            fully_valid
            + mixed
            + fully_invalid
            == total_cells
        )

        print_section(
            "Representative interpolation cells"
        )

        rng = np.random.default_rng(42)

        for count in range(5):

            candidates = np.flatnonzero(
                neighbor_counts == count
            )

            print()
            print(
                f"Valid neighbors: {count}"
            )

            if candidates.size == 0:

                print("No matching cells.")
                continue

            selected = rng.choice(
                candidates,
                size=min(3, candidates.size),
                replace=False,
            )

            for flat_index in selected:

                row, column = np.unravel_index(
                    flat_index,
                    neighbor_counts.shape,
                )

                longitude, latitude = (
                    transform
                    @ (
                        float(column) + 1.0,
                        float(row) + 1.0,
                    )
                )

                cell_values = values[
                    row:row + 2,
                    column:column + 2,
                ]

                cell_valid = valid[
                    row:row + 2,
                    column:column + 2,
                ]

                print(
                    f"  Row={row}, "
                    f"Column={column}"
                )

                print(
                    f"  Latitude={latitude:.12f}, "
                    f"Longitude={longitude:.12f}"
                )

                print(
                    f"  Values: "
                    f"{cell_values.tolist()}"
                )

                print(
                    f"  Valid mask: "
                    f"{cell_valid.tolist()}"
                )

                print(
                    "  Expected: "
                    + (
                        "ACCEPTED"
                        if count == 4
                        else "REJECTED"
                    )
                )

        print_section(
            "Yokohama target area"
        )

        latitudes = np.linspace(
            35.440,
            35.470,
            101,
        )

        longitudes = np.linspace(
            139.620,
            139.660,
            101,
        )

        lon_grid, lat_grid = np.meshgrid(
            longitudes,
            latitudes,
        )

        inverse = ~transform

        columns, rows = inverse @ (
            lon_grid.ravel(),
            lat_grid.ravel(),
        )

        columns -= 0.5
        rows -= 0.5

        inside = (
            (columns >= 0)
            & (columns <= width - 1)
            & (rows >= 0)
            & (rows <= height - 1)
        )

        target_total = columns.size

        inside_count = int(
            inside.sum()
        )

        print(
            f"Target coordinates: "
            f"{target_total:,}"
        )

        print(
            f"Inside grid: "
            f"{inside_count:,}"
        )

        print(
            f"Outside grid: "
            f"{target_total - inside_count:,}"
        )

        if inside_count:

            column0 = np.minimum(
                np.floor(
                    columns[inside]
                ).astype(np.int64),
                width - 2,
            )

            row0 = np.minimum(
                np.floor(
                    rows[inside]
                ).astype(np.int64),
                height - 2,
            )

            target_counts = neighbor_counts[
                row0,
                column0,
            ]

            target_distribution = np.bincount(
                target_counts,
                minlength=5,
            )

            for count, frequency in enumerate(
                target_distribution
            ):

                print(
                    f"{count} valid neighbors:"
                    f" {frequency:,}"
                )

            accepted = int(
                target_distribution[4]
            )

            print(
                f"Interpolatable coordinates: "
                f"{accepted:,}"
            )

            print(
                f"Interpolation coverage: "
                f"{accepted / target_total * 100:.6f}%"
            )

            unique_cells = np.unique(
                np.column_stack(
                    (row0, column0)
                ),
                axis=0,
            )

            print(
                f"Unique interpolation cells: "
                f"{len(unique_cells):,}"
            )

        print()
        print("Inspection completed.")


if __name__ == "__main__":

    inspect_grid()
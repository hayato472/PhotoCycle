import math
import warnings

import numpy as np

from rasterio.io import MemoryFile
from rasterio.errors import NotGeoreferencedWarning

from config import (
    SOUTH,
    NORTH,
    WEST,
    EAST,
    MARGIN_DEG,
    TILE_SIZE,
    NODATA,
    RAW_DIR,
    WEB_MERCATOR_LIMIT,
)


def tile_position(latitude, longitude, zoom):

    n = 2 ** zoom

    x = (longitude + 180.0) / 360.0 * n

    y = (
        1.0
        - math.asinh(
            math.tan(math.radians(latitude))
        ) / math.pi
    ) / 2.0 * n

    return math.floor(x), math.floor(y)


def tile_range(zoom):

    x_min, y_min = tile_position(
        NORTH + MARGIN_DEG,
        WEST - MARGIN_DEG,
        zoom,
    )

    x_max, y_max = tile_position(
        SOUTH - MARGIN_DEG,
        EAST + MARGIN_DEG,
        zoom,
    )

    return x_min, y_min, x_max, y_max


def enumerate_tiles(zoom):

    x_min, y_min, x_max, y_max = tile_range(zoom)

    return [
        (x, y)
        for y in range(y_min, y_max + 1)
        for x in range(x_min, x_max + 1)
    ]


def tile_path(source, zoom, x, y):

    return (
        RAW_DIR
        / source
        / str(zoom)
        / str(x)
        / f"{y}.png"
    )


def pixel_resolution(zoom):

    return (
        2.0 * WEB_MERCATOR_LIMIT
        / (TILE_SIZE * 2 ** zoom)
    )


def decode_png(content):

    with warnings.catch_warnings():

        warnings.simplefilter(
            "ignore",
            NotGeoreferencedWarning,
        )

        with MemoryFile(content) as memory:

            with memory.open() as dataset:

                if dataset.driver != "PNG":
                    raise ValueError("Invalid PNG format")

                if dataset.width != TILE_SIZE:
                    raise ValueError("Invalid tile width")

                if dataset.height != TILE_SIZE:
                    raise ValueError("Invalid tile height")

                if dataset.count < 3:
                    raise ValueError("RGB bands missing")

                rgb = dataset.read(
                    [1, 2, 3]
                ).astype(np.int32)

    encoded = (
        rgb[0] * 65536
        + rgb[1] * 256
        + rgb[2]
    )

    missing = encoded == 8388608

    signed = np.where(
        encoded > 8388608,
        encoded - 16777216,
        encoded,
    )

    elevation = (
        signed * 0.01
    ).astype(np.float32)

    elevation[missing] = NODATA

    return elevation

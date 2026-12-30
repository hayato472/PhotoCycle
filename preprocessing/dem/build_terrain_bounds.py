"""Build optional terrain-only bounds from Yokohama PLATEAU relief triangles."""
import hashlib
import itertools
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
from pyproj import Transformer
import rasterio
import shapely as sh

ROOT = Path(__file__).resolve().parents[2] / 'data'
TERRAIN = ROOT / 'processed/terrain'
ARCHIVE = ROOT / 'raw/plateau/14100_yokohama-shi_city_2024_citygml_2_op.zip'
OUTPUT = TERRAIN / 'yokohama_relief_bounds.npz'
MEMBERS = ('533914_05', '533914_55', '533915_00', '533915_50')


def triangles(stream):
    # The specified CityGML export uses one closed posList per triangle.
    pattern = re.compile(rb'<gml:posList>([^<]+)</gml:posList>')
    tail = b''
    while chunk := stream.read(2**22):
        parts = (tail + chunk).split(b'</gml:Triangle>')
        tail = parts.pop()
        if len(tail) > 2**23:
            raise ValueError('Unsupported GML structure')
        for part in parts:
            match = pattern.search(part)
            if not match:
                raise ValueError('Missing triangle coordinates')
            yield match[1]
    if b'<gml:Triangle' in tail:
        raise ValueError('Incomplete triangle')


def accumulate(tree, xyz, low, high):
    if not np.isfinite(xyz).all() or not np.array_equal(xyz[:, 0], xyz[:, 3]):
        raise ValueError('Invalid relief triangle')
    faces = sh.polygons(xyz[:, :3, :2])
    if not sh.is_valid(faces).all():
        raise ValueError('Degenerate triangle')
    i, j = tree.query(faces, predicate='covers')
    np.minimum.at(low, j, xyz[i, :3, 2].min(axis=1))
    np.maximum.at(high, j, xyz[i, :3, 2].max(axis=1))


def main():
    if OUTPUT.exists():
        raise FileExistsError(OUTPUT)
    source = TERRAIN / 'yokohama_dem_source.tif'
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    with rasterio.open(source) as ds:
        if ds.crs.to_epsg() != 3857:
            raise ValueError('Unexpected DEM CRS')
        r, c = np.where(ds.read(1) == 0)
        x, y = ds.transform @ (c + 0.5, r + 0.5)
    lon, lat = Transformer.from_crs(3857, 6668, always_xy=True).transform(x, y)
    tree = sh.STRtree(sh.points(lat, lon))
    low = np.full(r.size, np.inf)
    high = -low
    with ZipFile(ARCHIVE) as archive:
        for key in MEMBERS:
            mesh, tile = key.split('_')
            with archive.open(f'udx/dem/{mesh}_dem_6697_{tile}_op.gml') as stream:
                count = 0
                for batch in itertools.batched(triangles(stream), 8192):
                    xyz = np.fromstring(b' '.join(batch), sep=' ').reshape(len(batch), 4, 3)
                    accumulate(tree, xyz, low, high)
                    count += len(batch)
                if not count:
                    raise ValueError('Empty tile')
                print(key, count, 'covered', np.isfinite(low).sum(), '/', r.size, flush=True)
    use = np.isfinite(low)
    if not use.any():
        raise ValueError('No relief support')
    with OUTPUT.open('xb') as f:
        np.savez_compressed(f, source=digest, row=r[use], col=c[use],
                            low=low[use], high=high[use])
    print('SHA256', hashlib.sha256(OUTPUT.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()

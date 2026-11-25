"""Download and convert the SRTM-derived DEM tile used for elevation sampling."""
import argparse
import gzip
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np
import rasterio
from rasterio.transform import from_origin

import config

HGT_GRID_SIZE = 3601
DEM_NODATA = -32768


def _atomic_write_json(path, payload):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    tmp.replace(path)


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tile_bounds(tile=config.DEM_TILE):
    """Return (west, south, east, north) for an SRTM-style tile name."""
    match = re.fullmatch(r"([NS])(\d{2})([EW])(\d{3})", tile)
    if not match:
        raise ValueError(f"invalid DEM tile name: {tile!r}")
    lat_hemi, lat_text, lon_hemi, lon_text = match.groups()
    lat = int(lat_text)
    lon = int(lon_text)
    south = -lat if lat_hemi == "S" else lat
    north = south + 1
    if lon_hemi == "W":
        east = -lon
        west = east - 1
    else:
        west = lon
        east = west + 1
    return west, south, east, north


def hgt_to_geotiff(hgt_bytes, path, bounds=None):
    """Write a raw big-endian SRTM HGT grid as a GeoTIFF."""
    if len(hgt_bytes) < 2:
        raise ValueError("HGT data is empty")
    size = math.isqrt(len(hgt_bytes) // 2)
    if size * size * 2 != len(hgt_bytes):
        raise ValueError("HGT byte length is not a square int16 grid")
    west, south, east, north = bounds or tile_bounds()
    x_cell = (east - west) / size
    y_cell = (north - south) / size
    transform = from_origin(west, north, x_cell, y_cell)
    grid = np.frombuffer(hgt_bytes, dtype=">i2").reshape((size, size))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=size,
        width=size,
        count=1,
        dtype="int16",
        crs="EPSG:4326",
        transform=transform,
        nodata=DEM_NODATA,
        compress="deflate",
    ) as raster:
        raster.write(grid, 1)
    return path


def load_dem_metadata(path=config.DEM_METADATA_PATH):
    """Load the provenance sidecar written by download_dem()."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"no DEM metadata at {path}; run 'python -m src.dem'")
    with open(path) as f:
        return json.load(f)


def download_dem(
    dest=config.DEM_PATH,
    metadata_path=config.DEM_METADATA_PATH,
    source_url=config.DEM_SOURCE_URL,
    force=False,
):
    """Download, convert, and describe the configured DEM tile."""
    dest = Path(dest)
    metadata_path = Path(metadata_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and metadata_path.exists() and not force:
        return load_dem_metadata(metadata_path)

    tmp_gz = metadata_path.with_name(metadata_path.name + ".tmp.gz")
    tmp_tif = dest.with_name(dest.name + ".tmp")
    urlretrieve(source_url, tmp_gz)
    with gzip.open(tmp_gz, "rb") as f:
        hgt_bytes = f.read()
    expected = HGT_GRID_SIZE * HGT_GRID_SIZE * 2
    if len(hgt_bytes) != expected:
        raise ValueError(
            f"unexpected HGT size for {config.DEM_TILE}: "
            f"got {len(hgt_bytes)} bytes, expected {expected}"
        )
    hgt_to_geotiff(hgt_bytes, tmp_tif)
    tmp_tif.replace(dest)
    bounds = tile_bounds()
    metadata = {
        "schema_version": 1,
        "tile": config.DEM_TILE,
        "source": source_url,
        "compiler": "Mapzen Terrain Tiles (Tilezen), SRTM-derived",
        "downloaded_on": datetime.now(timezone.utc).date().isoformat(),
        "file": dest.name,
        "sha256_gz": _sha256(tmp_gz),
        "sha256_tif": _sha256(dest),
        "hgt_bytes": len(hgt_bytes),
        "grid_shape": [HGT_GRID_SIZE, HGT_GRID_SIZE],
        "crs": "EPSG:4326",
        "bounds": list(bounds),
        "resolution_arcsec": 1,
        "nodata": DEM_NODATA,
        "vertical_datum": "EGM96",
        "limitations": (
            "1 arc-second grid is about 30 m near Mintal; values are sampled from a "
            "static 2016 compilation and cannot resolve short or narrow terrain features."
        ),
    }
    _atomic_write_json(metadata_path, metadata)
    tmp_gz.unlink(missing_ok=True)
    return metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="download even if cached")
    parser.add_argument("--url", default=config.DEM_SOURCE_URL, help="HGT.gz source URL")
    parser.add_argument("--output", default=config.DEM_PATH, help="output GeoTIFF path")
    parser.add_argument(
        "--metadata", default=config.DEM_METADATA_PATH, help="provenance JSON path"
    )
    args = parser.parse_args(argv)
    metadata = download_dem(
        dest=Path(args.output),
        metadata_path=Path(args.metadata),
        source_url=args.url,
        force=args.force,
    )
    print(f"saved {args.output} from {metadata['source']} ({metadata['downloaded_on']})")
    print(f"metadata {args.metadata}")
    return metadata


if __name__ == "__main__":
    main()

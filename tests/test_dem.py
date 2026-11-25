import gzip
import shutil

import numpy as np
import rasterio

from src import dem


def test_tile_bounds():
    assert dem.tile_bounds("N07E125") == (125, 7, 126, 8)
    assert dem.tile_bounds("S13W078") == (-79, -13, -78, -12)


def test_hgt_to_geotiff_preserves_grid_and_bounds(tmp_path):
    grid = np.array([[0, 1, 2], [3, -32768, 5], [6, 7, 8]], dtype=">i2")
    path = dem.hgt_to_geotiff(grid.tobytes(), tmp_path / "tiny.tif", bounds=(125, 7, 126, 8))

    with rasterio.open(path) as raster:
        assert raster.shape == (3, 3)
        assert raster.crs.to_epsg() == 4326
        assert raster.nodata == dem.DEM_NODATA
        assert tuple(round(value, 6) for value in raster.bounds) == (125.0, 7.0, 126.0, 8.0)
        np.testing.assert_array_equal(raster.read(1), grid.astype("int16"))


def test_download_dem_converts_and_caches_provenance(tmp_path, monkeypatch):
    monkeypatch.setattr(dem, "HGT_GRID_SIZE", 3)
    source = tmp_path / "N07E125.hgt.gz"
    with gzip.open(source, "wb") as f:
        f.write(np.arange(9, dtype=">i2").tobytes())

    calls = []

    def fake_retrieve(url, filename):
        calls.append(url)
        shutil.copyfile(source, filename)

    monkeypatch.setattr(dem, "urlretrieve", fake_retrieve)
    dest = tmp_path / "dem.tif"
    metadata_path = tmp_path / "dem.json"

    metadata = dem.download_dem(dest, metadata_path, source_url="https://example.test/tile.gz")
    assert calls == ["https://example.test/tile.gz"]
    assert metadata["tile"] == "N07E125"
    assert metadata["grid_shape"] == [3, 3]
    assert metadata["bounds"] == [125, 7, 126, 8]
    assert metadata["sha256_tif"]
    assert dest.exists()

    dem.download_dem(dest, metadata_path, source_url="https://example.test/tile.gz")
    assert len(calls) == 1

    dem.download_dem(dest, metadata_path, source_url="https://example.test/tile.gz", force=True)
    assert len(calls) == 2

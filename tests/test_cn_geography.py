"""Phase 1 geography invariants, independent of the untracked raw data directory."""

import io
import json
import unittest

from pipeline.build.world import FLAT, HILLS, MOUNTAINS, PEAKS, GeographicShape, classify_relief, sample_kind
from pipeline.core.geo import Albers, MapProjection, ShapeIndex, gcj02_to_wgs84
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA
from pipeline.sources.cn_boundaries import main_rings
from pipeline.sources.cn_landcover import pixel, read_grid


class ProjectionTest(unittest.TestCase):
    def test_china_origin_and_standard_parallels(self):
        import math
        from pipeline.core.geo import R_EARTH_KM
        a = Albers()
        self.assertEqual(a(105, 35), (0, 0))
        for lat in (25, 47):
            x, _ = a(105.00001, lat)
            expected = R_EARTH_KM * math.cos(math.radians(lat)) * math.radians(.00001)
            self.assertAlmostEqual(x, expected, places=9)

    def test_roundtrip_after_serialization(self):
        for p in (MapProjection(-2500, 2100, 200), MapProjection(-400, 50, 15, 23, 44, 32, 109)):
            restored = MapProjection(**json.loads(json.dumps(p.to_dict())))
            for lon, lat in ((116.4, 39.9), (78.8, 35.2), (121, 23.5), (112.28, 3.97)):
                x, y = p(lon, lat)
                a, b = restored.inverse(x, y)
                self.assertAlmostEqual(a, lon, places=9)
                self.assertAlmostEqual(b, lat, places=9)

    def test_gcj_beijing_and_outside_domain(self):
        x, y = gcj02_to_wgs84(116.403372494, 39.917930749)
        self.assertAlmostEqual(x, 116.397128, places=7)
        self.assertAlmostEqual(y, 39.916527, places=7)
        self.assertEqual(gcj02_to_wgs84(2.35, 48.86), (2.35, 48.86))


class SamplingTest(unittest.TestCase):
    def test_north_to_south_pixel_order(self):
        grid = read_grid(io.StringIO("crs=EPSG:4326\nlon0=100\nlat0=40\ndlon=1\ndlat=-1\n"
                                     "cols=2\nrows=2\nlegend=c:82,g:71,w:11,b:31\nBand 0:\ncg\nwb\n"))
        self.assertEqual([pixel(grid, *p) for p in [(100, 40), (101, 40), (100, 39), (101, 39), (100, 41)]],
                         [82, 71, 11, 31, 0])

    def test_domestic_boundary_wins_and_lake_stays_water(self):
        def square(x):
            return GeographicShape([[(x, 0), (x+1, 0), (x+1, 1), (x, 1)]])
        empty = ShapeIndex([])
        domestic, foreign = ShapeIndex([square(0)]), ShapeIndex([square(.5)])
        self.assertEqual(sample_kind((.8, .5), empty, domestic, foreign), 0)
        self.assertEqual(sample_kind((1.2, .5), empty, domestic, foreign), -2)
        self.assertEqual(sample_kind((.8, .5), domestic, domestic, foreign), "lake")
        self.assertEqual(sample_kind((2, .5), empty, domestic, foreign), "sea")

    def test_southern_components_are_inset_only(self):
        rings = [[(110, 18), (111, 18), (110, 19)], [(112, 4), (113, 4), (112, 5)]]
        self.assertEqual(main_rings(rings), rings[:1])

    def test_plateau_and_ridge_thresholds(self):
        for mean, std, plateau, expected in [
            (4500, 84.9, True, FLAT), (4500, 85, True, HILLS), (4500, 240, True, MOUNTAINS),
            (4500, 420, True, PEAKS), (5000, 219.9, True, HILLS), (5000, 220, True, PEAKS),
            (3199, 50, False, FLAT), (3200, 50, False, MOUNTAINS),
            (1200, 600, False, MOUNTAINS),  # steep subtropical mountains (e.g. Taiwan) stay non-alpine
        ]:
            with self.subTest(mean=mean, std=std, plateau=plateau):
                self.assertEqual(classify_relief(mean, std, plateau), expected)


class ShippedGeographyTest(unittest.TestCase):
    def test_plateau_grassland_and_qinghai_lake(self):
        w = json.loads((WEB_DATA / "world.json").read_text(encoding="utf-8"))
        proj, grid = MapProjection(**w["projection"]), HexGrid(**w["grid"])
        i = grid.cell_at(*proj(89.34448, 35.24747))
        self.assertGreater(w["elev"][i], 4200)
        self.assertEqual((w["relief"][i], w["cover"][i]), (FLAT, 5))
        self.assertEqual(w["relief"][grid.cell_at(*proj(86.9, 27.99))], PEAKS)
        self.assertEqual(w["water"][grid.cell_at(*proj(100.2, 36.9))], 3)
        self.assertEqual(next(c["level"] for c in w["counties"] if c["geoid"] == "710000"), "province_unit")

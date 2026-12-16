"""Tests for ref/crs.py + schema/example validation.

Run:  python3 -m pytest tests/ -q      (or)      python3 -m unittest discover -s tests -v

Golden pairs are NOT invented here; sources (SPEC S1.3 / Appendix B):
  G1  AI-GeoEarth internal/gis/twd97_test.go:8-9 (pyproj golden):
      EPSG:3826 (306000, 2770000) == EPSG:4326 (121.554946130175, 25.037085449678)
  G2  AI-GeoEarth cmd/geoearth/geo_test.go:11-18 (PROJ):
      EPSG:4326 (120.4491, 23.4801) -> EPSG:3826 (193727.0892, 2597555.4166) +-0.05 m
Taitung (121.15, 22.75) is a public approximate lon/lat used for round-trip
self-consistency ONLY (no projected truth exists in-repo for it).
"""

import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ref"))

import crs  # noqa: E402

G1_LONLAT = (121.554946130175, 25.037085449678)
G1_EN = (306000.0, 2770000.0)
G2_LONLAT = (120.4491, 23.4801)
G2_EN = (193727.0892, 2597555.4166)

ROUNDTRIP_LONLAT = [
    G1_LONLAT,
    G2_LONLAT,
    (121.15, 22.75),      # Taitung City, public approx (round-trip only)
    (121.6, 23.97),       # Hualien area approx (round-trip only)
    (120.8040, 23.5100),  # Alishan area (from AI-GeoEarth tools/gps-map/twd97.py)
    (120.3232, 23.4594),  # THSR Chiayi (same source)
    (121.0, 25.0330),     # Taipei approx
    (120.2, 23.5),        # mid-Taiwan
]

ROUNDTRIP_EN = [
    (306000.0, 2770000.0),
    (250000.0, 2600020.0),
    (193000.0, 2500000.0),
    (320000.0, 2650000.0),
    (265405.0, 2516608.0),  # near Taitung approx (round-trip only)
]


class TestGoldenPairs(unittest.TestCase):
    def test_g1_inverse_matches_pyproj_golden(self):
        lon, lat = crs.twd97_to_wgs84(*G1_EN)
        self.assertLessEqual(abs(lon - G1_LONLAT[0]), 1e-7, f"lon={lon}")
        self.assertLessEqual(abs(lat - G1_LONLAT[1]), 1e-7, f"lat={lat}")

    def test_g1_forward_matches_pyproj_golden(self):
        e, n = crs.wgs84_to_twd97(*G1_LONLAT)
        self.assertLessEqual(abs(e - G1_EN[0]), 0.01)
        self.assertLessEqual(abs(n - G1_EN[1]), 0.01)

    def test_g2_forward_matches_proj_reference(self):
        e, n = crs.wgs84_to_twd97(*G2_LONLAT)
        self.assertLessEqual(abs(e - G2_EN[0]), 0.05, f"E={e}")
        self.assertLessEqual(abs(n - G2_EN[1]), 0.05, f"N={n}")


class TestRoundTrip(unittest.TestCase):
    def test_forward_inverse_roundtrip_under_1mm(self):
        worst = 0.0
        for lon, lat in ROUNDTRIP_LONLAT:
            e, n = crs.wgs84_to_twd97(lon, lat)
            lon2, lat2 = crs.twd97_to_wgs84(e, n)
            e2, n2 = crs.wgs84_to_twd97(lon2, lat2)
            err = math.hypot(e2 - e, n2 - n)
            worst = max(worst, err)
            self.assertLess(err, 1e-3, f"({lon},{lat}) err={err * 1000:.4f} mm")
        print(f"[evidence] 4326->3826->4326->3826 worst planar err over {len(ROUNDTRIP_LONLAT)} pts: {worst * 1000:.4f} mm")

    def test_inverse_forward_roundtrip_under_1mm(self):
        worst = 0.0
        for e, n in ROUNDTRIP_EN:
            lon, lat = crs.twd97_to_wgs84(e, n)
            e2, n2 = crs.wgs84_to_twd97(lon, lat)
            err = math.hypot(e2 - e, n2 - n)
            worst = max(worst, err)
            self.assertLess(err, 1e-3, f"({e},{n}) err={err * 1000:.4f} mm")
        print(f"[evidence] 3826->4326->3826 worst planar err over {len(ROUNDTRIP_EN)} pts: {worst * 1000:.4f} mm")


class TestDomainGuards(unittest.TestCase):
    def test_rejects_impossible_latitude(self):
        with self.assertRaises(ValueError):
            crs.wgs84_to_twd97(121.5, 95.0)

    def test_rejects_nonfinite(self):
        with self.assertRaises(ValueError):
            crs.wgs84_to_twd97(float("inf"), 23.0)
        with self.assertRaises(ValueError):
            crs.twd97_to_wgs84(float("nan"), 2600000.0)

    def test_rejects_out_of_zone_extent(self):
        with self.assertRaises(ValueError):
            crs.twd97_to_wgs84(9_000_000.0, 9_000_000.0)


class TestLocalFrame(unittest.TestCase):
    def test_spec_vectors_azimuth_zero(self):
        f = crs.LocalFrame(origin_e_m=250000.0, origin_n_m=2600000.0, origin_h_m=100.0, azimuth_deg=0.0)
        # 100 m north of origin -> (+X=100, Y=0)
        self.assertEqual(crs.twd97_to_local(f, 250000.0, 2600100.0, 105.0), (100.0, 0.0, 5.0))
        # 100 m east of origin -> (X=0, +Y=100)
        self.assertEqual(crs.twd97_to_local(f, 250100.0, 2600000.0, 100.0), (0.0, 100.0, 0.0))

    def test_spec_vector_azimuth_90(self):
        f = crs.LocalFrame(origin_e_m=0.0, origin_n_m=0.0, origin_h_m=0.0, azimuth_deg=90.0)
        x, y, _ = crs.twd97_to_local(f, 0.0, 100.0, 0.0)  # point 100 m north -> (0, -100)
        self.assertAlmostEqual(x, 0.0, places=9)
        self.assertAlmostEqual(y, -100.0, places=9)

    def test_roundtrip_arbitrary_azimuth(self):
        f = crs.LocalFrame(origin_e_m=292405.704, origin_n_m=2619874.9815, origin_h_m=152.83, azimuth_deg=37.5)
        for e, n, h in [(292405.704, 2619874.9815, 152.83), (293000.0, 2620000.0, 160.0), (250000.0, 2600000.0, 0.0)]:
            x, y, z = crs.twd97_to_local(f, e, n, h)
            e2, n2, h2 = crs.local_to_twd97(f, x, y, z)
            self.assertLess(math.hypot(e2 - e, n2 - n), 1e-6)
            self.assertAlmostEqual(h2, h, places=9)

    def test_azimuth_helper(self):
        self.assertAlmostEqual(crs.azimuth_deg(0, 1), 0.0)
        self.assertAlmostEqual(crs.azimuth_deg(1, 0), 90.0)
        self.assertAlmostEqual(crs.azimuth_deg(0, -1), 180.0)
        self.assertAlmostEqual(crs.azimuth_deg(-1, 0), 270.0)


class TestUnitsAndHeight(unittest.TestCase):
    def test_length_conversions(self):
        self.assertAlmostEqual(crs.mm_to_m(1000.0), 1.0)
        self.assertAlmostEqual(crs.m_to_mm(1.0), 1000.0)
        self.assertAlmostEqual(crs.convert_length(1.0, "km", "m"), 1000.0)
        self.assertAlmostEqual(crs.convert_length(250.0, "cm", "mm"), 2500.0)
        with self.assertRaises(ValueError):
            crs.convert_length(1.0, "inch", "m")

    def test_height_conversion_requires_source(self):
        # Illustrative N=23.5 m (NOT a measured/local value; SPEC S3 example only)
        self.assertAlmostEqual(crs.twvd2001_to_ellipsoidal(100.0, 23.5, "example-grid-illustrative"), 123.5)
        self.assertAlmostEqual(crs.ellipsoidal_to_twvd2001(123.5, 23.5, "example-grid-illustrative"), 100.0)
        with self.assertRaises(ValueError):
            crs.ellipsoidal_to_twvd2001(123.5, 23.5, "")
        # Identity (no offset) never needs a source
        self.assertAlmostEqual(crs.convert_height(100.0, 0.0, 0.0), 100.0)


class TestSchemaAndExample(unittest.TestCase):
    def test_example_manifest_validates_against_schema(self):
        schema = json.loads((ROOT / "schema" / "engcontract-v1.json").read_text(encoding="utf-8"))
        example = json.loads((ROOT / "examples" / "manifest.example.json").read_text(encoding="utf-8"))
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed (stdlib-only environment); structural checks only")
            return
        jsonschema.Draft202012Validator(schema).validate(example)

    def test_schema_rejects_wrong_contract_version_major(self):
        schema = json.loads((ROOT / "schema" / "engcontract-v1.json").read_text(encoding="utf-8"))
        example = json.loads((ROOT / "examples" / "manifest.example.json").read_text(encoding="utf-8"))
        example["contract_version"] = "2.0.0"
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed")
            return
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.Draft202012Validator(schema).validate(example)

    def test_enums_match_spec_lists(self):
        self.assertEqual(crs.MATERIALS[0], "concrete")
        self.assertIn("rock", crs.MATERIALS)
        schema = json.loads((ROOT / "schema" / "engcontract-v1.json").read_text(encoding="utf-8"))
        self.assertEqual(tuple(schema["$defs"]["material"]["enum"]), crs.MATERIALS)
        self.assertEqual(tuple(schema["$defs"]["layerRole"]["enum"]), crs.LAYER_ROLES)
        self.assertEqual(tuple(schema["properties"]["condition"]["enum"]), crs.CONDITIONS)
        self.assertEqual(tuple(schema["properties"]["construction_stage"]["enum"]), crs.CONSTRUCTION_STAGES)

    def test_w4_generator_layers_locked(self):
        # Lead W4 ruling: the three generator layers are canonical in SPEC S5,
        # locked in ref/crs.py; new generator layers require a SPEC change first.
        self.assertEqual(crs.CANONICAL_GENERATOR_LAYERS, ("C-ROAD-PAVE", "C-ROAD-BRIDGE", "C-ROAD-BRIDGE2"))
        spec = (ROOT / "SPEC.md").read_text(encoding="utf-8")
        for name in crs.CANONICAL_GENERATOR_LAYERS:
            self.assertIn(f"`{name}`", spec)
        self.assertIn("Lead 裁定 W4", spec)
        self.assertIn("禁止合併", spec)

    def test_v11_blocks_present_in_example(self):
        example = json.loads((ROOT / "examples" / "manifest.example.json").read_text(encoding="utf-8"))
        self.assertEqual(example["contract_version"], "1.1.0")
        self.assertEqual(example["structures"]["rebar_dowel"]["diameter_mm"], 16)
        self.assertEqual(example["structures"]["slab_cantilever"]["material"], "concrete")
        self.assertEqual(example["camera"]["aspect"], [16, 9])
        self.assertEqual(example["camera"]["origin_crs"], 3826)


if __name__ == "__main__":
    unittest.main(verbosity=2)

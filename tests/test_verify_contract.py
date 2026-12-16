"""Tests for tools/verify_contract.py (D-route validator)."""

import copy
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import verify_contract as vc  # noqa: E402

EXAMPLE = json.loads((ROOT / "examples" / "manifest.example.json").read_text(encoding="utf-8"))
SCHEMA = ROOT / "schema" / "engcontract-v1.json"
DWG_LAYERS_26106 = {l["source_layer"] for l in EXAMPLE["layers"] if l.get("source_layer")} | {"橋墩位置", "LPD-_橋梁河道", "94432管涵", "94433擋土牆"}


def check(manifest, dwg_layers=None):
    rep = vc.Report()
    vc.verify_manifest(copy.deepcopy(manifest), dwg_layers, SCHEMA, rep)
    return rep


class TestManifestChecks(unittest.TestCase):
    def test_example_passes_with_real_layers(self):
        rep = check(EXAMPLE, DWG_LAYERS_26106)
        self.assertEqual(rep.fails, [], rep.fails)

    def test_fake_tunnel_layer_from_26106_fails(self):
        m = copy.deepcopy(EXAMPLE)
        m["layers"].append({"name": "C-TUNNEL-FAKE", "source_layer": "隧道圖層", "role": "structure"})
        rep = check(m, DWG_LAYERS_26106 | {"隧道圖層"})
        self.assertTrue(any("L04" in f for f in rep.fails), rep.fails)

    def test_fake_layer_not_in_dwg_fails(self):
        m = copy.deepcopy(EXAMPLE)
        m["layers"].append({"name": "FAKE-LAYER", "source_layer": "不存在的層XYZ", "role": "other"})
        rep = check(m, DWG_LAYERS_26106)
        self.assertTrue(any("L05" in f for f in rep.fails), rep.fails)

    def test_corrupt_layer_name_fails(self):
        m = copy.deepcopy(EXAMPLE)
        m["layers"][0]["source_layer"] = "中心線�標註"
        rep = check(m, None)
        self.assertTrue(any("L02" in f for f in rep.fails), rep.fails)

    def test_mm_without_scale_fails(self):
        m = copy.deepcopy(EXAMPLE)
        del m["units"]["unit_scale_to_m"]
        rep = check(m, None)
        self.assertTrue(any("U02" in f or "V02" in f for f in rep.fails), rep.fails)

    def test_bad_quaternion_and_both_rotations_fail(self):
        m = copy.deepcopy(EXAMPLE)
        m["models"][1]["rotation_quaternion"] = [2, 0, 0, 0]
        rep = check(m, None)
        self.assertTrue(any("M02" in f for f in rep.fails), rep.fails)
        m2 = copy.deepcopy(EXAMPLE)
        m2["models"][0]["rotation_quaternion"] = [1, 0, 0, 0]
        rep2 = check(m2, None)
        self.assertTrue(any("M02" in f for f in rep2.fails), rep2.fails)

    def test_geoid_without_source_fails(self):
        m = copy.deepcopy(EXAMPLE)
        m["vertical"]["geoid_offset_m"] = 23.5
        m["vertical"]["geoid_source"] = ""
        rep = check(m, None)
        self.assertTrue(any("H01" in f or "V02" in f for f in rep.fails), rep.fails)

    def test_bad_condition_stage_fail(self):
        m = copy.deepcopy(EXAMPLE)
        m["condition"] = "future"
        m["construction_stage"] = "stage9"
        rep = check(m, None)
        self.assertTrue(any("S01" in f for f in rep.fails), rep.fails)

    def test_dwgread_json_extraction(self):
        import tempfile
        doc = {"OBJECTS": [{"object": "LAYER", "name": "橋墩位置"}, {"object": "LAYER", "name": "0"}, {"object": "LINE"}]}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "d.json"
            p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(vc.layers_from_dwgread_json(p), {"橋墩位置", "0"})


class TestGlbChecks(unittest.TestCase):
    def _write_glb(self, path, doc):
        js = json.dumps(doc).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        total = 12 + 8 + len(js)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, total))
            f.write(struct.pack("<I4s", len(js), b"JSON"))
            f.write(js)

    def test_minimal_glb_passes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.glb"
            self._write_glb(p, {"asset": {"version": "2.0"}, "nodes": [{"translation": [0, 0, 0]}], "meshes": []})
            rep = vc.Report()
            vc.verify_glb(p, rep)
            self.assertEqual(rep.fails, [], rep.fails)

    def test_truncated_glb_fails(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.glb"
            p.write_bytes(b"glTF\x02\x00\x00\x00\xff\xff\xff\xff")
            rep = vc.Report()
            vc.verify_glb(p, rep)
            self.assertTrue(rep.fails)


if __name__ == "__main__":
    unittest.main(verbosity=2)

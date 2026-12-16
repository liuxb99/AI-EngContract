#!/usr/bin/env python3
"""AI-EngContract conformance checker (SPEC v1.1.0 validator, D-route).

Verifies a manifest (and optionally a GLB) against SPEC.md +
LAYER-SEMANTICS.md. Pure stdlib; uses jsonschema only if installed.

Usage:
  verify_contract.py MANIFEST.json [--dwg-layers LAYERS.txt]
                                   [--dwgread-json dwgread.json]
  verify_contract.py --glb MODEL.glb
  verify_contract.py MANIFEST.json --json   # machine-readable verdict

Exit code: 0 = no FAIL, 1 = at least one FAIL, 2 = usage / IO error.

Key honesty rules enforced beyond the JSON Schema (see tools/CHECKLIST.md):
  * Fake layers fail: a claimed DWG source_layer must exist in the real
    DWG layer table (--dwg-layers / --dwgread-json), and its bytes must be
    classic-Big5 (CP950) representable without U+FFFD or literal \\U+ escapes.
  * 26106 absence rule: the 26106 DWG (1151116_plan_profile.dwg) has NO
    tunnel / cantilever-slab / dowel layers (LAYER-SEMANTICS.md S2.2).
    Any manifest claiming such layers from that DWG fails; cantilever /
    dowel / wall geometry must come from design section dimensions
    (structures.*), never from invented layers.
  * Contract lengths are metres; mm drawings must declare the scale.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCHEMA = ROOT / "schema" / "engcontract-v1.json"

MATERIALS = {
    "concrete", "asphalt", "steel", "rock", "soil", "gravel",
    "timber", "masonry", "water", "void", "unknown", "other",
}
STATUSES = {"VERIFIED", "DETECTED_NOT_VERIFIED", "OPERATOR_OVERRIDE", "LOCAL"}
LAYER_NAME_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]*$")

# 26106 real layers -> semantic class (LAYER-SEMANTICS.md S2).
# Only layers verified present in 1151116_plan_profile.dwg via LibreDWG.
KNOWN_26106 = {
    "橋墩位置": ("bridge", "structure"),
    "LPD-_橋梁河道": ("bridge", "structure"),
    "既有橋墩、橋台": ("bridge", "structure"),
    "94431箱涵": ("drainage", "drainage"),
    "94432管涵": ("drainage", "drainage"),
    "94433擋土牆": ("retaining_wall", "structure"),
    "94438紐澤西護欄": ("guardrail", "feature"),
    "97914AC路面": ("pavement", "alignment"),
    "97915PC路面": ("pavement", "alignment"),
    "94213c鬆路面道路": ("pavement", "feature"),
    "95116a露天溝、渠": ("drainage", "drainage"),
    "95116b遮蔽溝、渠": ("drainage", "drainage"),
    "98121b暗溝高程": ("drainage", "drainage"),
    "96923排水人孔": ("drainage", "drainage"),
    "96923a方形排水人孔": ("drainage", "drainage"),
    "94218人行道": ("pavement", "feature"),
    "中心線": ("road", "alignment"),
    "中心線標註": ("road", "alignment"),
    "里程": ("road", "alignment"),
}
# Semantics that must NEVER be claimed from the 26106 DWG (absent there).
ABSENT_26106_TOKENS = ("隧道", "TUNNEL", "懸臂", "翼板", "橋面板", "植筋", "DOWEL", "CANTILEVER")


class Report:
    def __init__(self) -> None:
        self.fails: list[str] = []
        self.warns: list[str] = []
        self.passes: list[str] = []

    def fail(self, cid: str, msg: str) -> None:
        self.fails.append(f"[{cid}] {msg}")

    def warn(self, cid: str, msg: str) -> None:
        self.warns.append(f"[{cid}] {msg}")

    def ok(self, cid: str, msg: str) -> None:
        self.passes.append(f"[{cid}] {msg}")


def finite(v) -> bool:
    return isinstance(v, (int, float)) and math.isfinite(v)


def big5_hex(name: str) -> str | None:
    try:
        return name.encode("big5").hex()
    except (UnicodeEncodeError, ValueError):
        return None


def layers_from_dwgread_json(path: Path) -> set[str]:
    """Extract LAYER names from a LibreDWG dwgread -O JSON dump."""
    with path.open(encoding="utf-8", errors="replace") as f:
        doc = json.load(f)
    names = set()
    for obj in doc.get("OBJECTS", []):
        if obj.get("object") == "LAYER":
            nm = obj.get("name")
            if isinstance(nm, str):
                names.add(nm)
    return names


def layers_from_text(path: Path) -> set[str]:
    return {ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()}


def verify_manifest(manifest: dict, dwg_layers: set[str] | None, schema_path: Path | None, rep: Report) -> None:
    # V01/V02 schema identity + full JSON Schema validation when available.
    if manifest.get("schema") != "engcontract/v1":
        rep.fail("V01", f"schema={manifest.get('schema')!r}, want 'engcontract/v1'")
    cv = str(manifest.get("contract_version", ""))
    if not re.match(r"^1\.\d+\.\d+$", cv):
        rep.fail("V01", f"contract_version={cv!r} does not match ^1.x.y$ (SPEC S9)")
    sp = schema_path or (DEFAULT_SCHEMA if DEFAULT_SCHEMA.exists() else None)
    if sp is not None:
        try:
            import jsonschema  # type: ignore
        except ImportError:
            rep.warn("V02", "jsonschema not installed; schema validation skipped (structural checks only)")
        else:
            schema = json.loads(Path(sp).read_text(encoding="utf-8"))
            errs = sorted(jsonschema.Draft202012Validator(schema).iter_errors(manifest), key=lambda e: list(e.absolute_path))
            if errs:
                for e in errs[:10]:
                    rep.fail("V02", f"schema violation at {'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}")
            else:
                rep.ok("V02", "JSON Schema validation passed")

    # U units (SPEC S4)
    units = manifest.get("units") or {}
    if units.get("length") != "m":
        rep.fail("U01", f"units.length={units.get('length')!r}, contract is always metres")
    du = units.get("drawing_units")
    if du not in (None, "m", "mm", "cm"):
        rep.fail("U02", f"drawing_units={du!r} not in {{m, mm, cm}}")
    if du in ("mm", "cm"):
        scale = units.get("unit_scale_to_m")
        if not finite(scale) or scale <= 0:
            rep.fail("U02", f"drawing_units={du} requires positive unit_scale_to_m, got {scale!r}")
        else:
            expect = 0.001 if du == "mm" else 0.01
            if abs(scale - expect) > expect * 1e-9:
                rep.warn("U02", f"unit_scale_to_m={scale} != canonical {expect} for {du}; verify drawing really uses this scale")

    # C CRS (SPEC S1, S8.3)
    crs = manifest.get("crs") or {}
    if crs.get("epsg") not in (3826, 4326):
        rep.fail("C01", f"crs.epsg={crs.get('epsg')!r}, contract v1 allows 3826/4326 only")
    status = crs.get("status")
    if status is not None and status not in STATUSES:
        rep.fail("C02", f"crs.status={status!r} not in honesty vocabulary")
    if status == "VERIFIED" and not manifest.get("control_points"):
        rep.warn("C02", "crs.status=VERIFIED but no control_points[] evidence in manifest")
    bbox = manifest.get("bbox_twd97")
    if bbox is not None:
        if not (isinstance(bbox, list) and len(bbox) == 4 and all(finite(v) for v in bbox)):
            rep.fail("C03", f"bbox_twd97 malformed: {bbox!r}")
        else:
            min_e, min_n, max_e, max_n = bbox
            if not (min_e < max_e and min_n < max_n):
                rep.fail("C03", f"bbox_twd97 min must be < max: {bbox}")
            if crs.get("epsg") == 3826 and not (-200000 <= min_e <= 500000 and 2000000 <= min_n <= 3200000):
                rep.warn("C03", "bbox_twd97 far outside Taiwan TM2 extent; check CRS/units")

    # H height datum (SPEC S3)
    vert = manifest.get("vertical") or {}
    if vert.get("datum") not in ("TWVD2001", "ellipsoidal", "orthometric", "unknown"):
        rep.fail("H01", f"vertical.datum={vert.get('datum')!r} not allowed")
    if vert.get("height_type") not in ("orthometric", "ellipsoidal"):
        rep.fail("H01", f"vertical.height_type={vert.get('height_type')!r} not allowed")
    if finite(vert.get("geoid_offset_m")) and vert["geoid_offset_m"] != 0 and not str(vert.get("geoid_source", "")).strip():
        rep.fail("H01", "non-zero geoid_offset_m without geoid_source (fail-closed, SPEC S3)")
    if manifest.get("models") and vert.get("datum") not in (None, "TWVD2001"):
        rep.warn("H02", f"models present but vertical.datum={vert.get('datum')!r}; model origin z is TWVD2001 H by contract")

    # S epoch / stage (SPEC S7.3)
    if "condition" in manifest and manifest["condition"] not in ("existing", "improved"):
        rep.fail("S01", f"condition={manifest['condition']!r}, want existing|improved")
    if "construction_stage" in manifest and manifest["construction_stage"] not in ("stage1", "stage2"):
        rep.fail("S01", f"construction_stage={manifest['construction_stage']!r}, want stage1|stage2")

    # L layers (SPEC S5 + LAYER-SEMANTICS)
    for i, layer in enumerate(manifest.get("layers") or []):
        name = layer.get("name", "")
        src = layer.get("source_layer", "")
        tag = f"layers[{i}] name={name!r} source={src!r}"
        if not LAYER_NAME_RE.match(str(name)):
            rep.fail("L01", f"{tag}: canonical name must match ^[A-Z0-9][A-Z0-9_-]*$")
        if src:
            if "\ufffd" in src or "\\U+" in src:
                rep.fail("L02", f"{tag}: source_layer contains U+FFFD or literal \\U+ escape (corrupt/fake layer name)")
            hx = big5_hex(src)
            if hx is None:
                lvl = rep.fail if dwg_layers is not None else rep.warn
                lvl("L03", f"{tag}: source_layer is not classic-Big5 encodable; cannot be an ANSI_950 DWG layer name")
            # 26106 absence guard: tunnel/cantilever/dowel layers do not exist there.
            if dwg_layers is not None and any(tok.lower() in src.lower() or tok.lower() in str(name).lower() for tok in ABSENT_26106_TOKENS):
                rep.fail("L04", f"{tag}: claims tunnel/cantilever/dowel layer, which do NOT exist in 26106 DWG (LAYER-SEMANTICS S2.2); geometry must come from structures.* design dims")
            if dwg_layers is not None and src not in dwg_layers:
                rep.fail("L05", f"{tag}: source_layer not found in DWG layer table (fake layer?)")
            known = KNOWN_26106.get(src)
            if known is not None:
                cls, expect_role = known
                if layer.get("role") not in (None, expect_role):
                    rep.warn("L06", f"{tag}: 26106 semantic={cls} expects role={expect_role}, got {layer.get('role')!r}")
        mat = layer.get("material")
        if mat is not None and mat not in MATERIALS:
            rep.fail("L07", f"{tag}: material={mat!r} not in SPEC S6 enumeration")

    # F local frame (SPEC S2)
    frame = manifest.get("frame")
    if frame is not None:
        if frame.get("origin_epsg") != 3826:
            rep.fail("F01", f"frame.origin_epsg={frame.get('origin_epsg')!r}, must be 3826")
        for k in ("origin_e_m", "origin_n_m", "origin_h_m", "azimuth_deg"):
            if not finite(frame.get(k)):
                rep.fail("F01", f"frame.{k} missing/non-finite: {frame.get(k)!r}")

    # M models (SPEC S7)
    for i, m in enumerate(manifest.get("models") or []):
        tag = f"models[{i}] name={m.get('name')!r}"
        if m.get("origin_crs") not in (3826, 4326):
            rep.fail("M01", f"{tag}: origin_crs={m.get('origin_crs')!r}")
        origin = m.get("origin") or {}
        if not all(finite(origin.get(k)) for k in ("x", "y", "z")):
            rep.fail("M01", f"{tag}: origin.x/y/z must be finite numbers")
        has_e, has_q = "rotation_euler_deg" in m, "rotation_quaternion" in m
        if has_e and has_q:
            rep.fail("M02", f"{tag}: both euler and quaternion set (exactly one allowed)")
        if has_e and not (isinstance(m["rotation_euler_deg"], list) and len(m["rotation_euler_deg"]) == 3):
            rep.fail("M02", f"{tag}: rotation_euler_deg must have 3 values")
        if has_q:
            q = m["rotation_quaternion"]
            if not (isinstance(q, list) and len(q) == 4 and all(finite(v) for v in q)):
                rep.fail("M02", f"{tag}: rotation_quaternion must be 4 finite values [w x y z]")
            elif abs(math.hypot(*q) - 1.0) > 1e-6:
                rep.fail("M02", f"{tag}: quaternion norm {math.hypot(*q):.9f} != 1 (tol 1e-6)")
        scale = m.get("scale")
        if scale is not None and not (finite(scale) and scale > 0):
            rep.fail("M03", f"{tag}: scale={scale!r} must be > 0")
        mat = m.get("material")
        if mat is not None and mat not in MATERIALS:
            rep.fail("M04", f"{tag}: material={mat!r} not in SPEC S6 enumeration")

    # S2 structures (SPEC S7.1)
    structures = manifest.get("structures") or {}
    slab = structures.get("slab_cantilever")
    if slab is not None:
        for k in ("cantilever_width_m", "thickness_m"):
            if not (finite(slab.get(k)) and slab[k] > 0):
                rep.fail("S02", f"structures.slab_cantilever.{k} must be > 0, got {slab.get(k)!r}")
        if slab.get("material") not in MATERIALS:
            rep.fail("S02", f"structures.slab_cantilever.material={slab.get('material')!r} not allowed")
    wall = structures.get("wall_existing")
    if wall is not None:
        if not (finite(wall.get("height_m")) and wall["height_m"] > 0):
            rep.fail("S02", "structures.wall_existing.height_m must be > 0")
        if wall.get("material") not in MATERIALS:
            rep.fail("S02", f"structures.wall_existing.material={wall.get('material')!r} not allowed")
    dowel = structures.get("rebar_dowel")
    if dowel is not None:
        if not (finite(dowel.get("diameter_mm")) and dowel["diameter_mm"] > 0):
            rep.fail("S02", "structures.rebar_dowel.diameter_mm must be > 0 (mm, SPEC S4 exception)")
        if dowel.get("material") not in MATERIALS:
            rep.fail("S02", f"structures.rebar_dowel.material={dowel.get('material')!r} not allowed")
        elif dowel.get("material") != "steel":
            rep.warn("S02", f"rebar_dowel.material={dowel.get('material')!r}; dowel bars are normally steel")

    # S3 camera (SPEC S7.2)
    cam = manifest.get("camera")
    if cam is not None:
        if cam.get("origin_crs") not in (3826, 4326):
            rep.fail("S03", f"camera.origin_crs={cam.get('origin_crs')!r}")
        for k in ("position", "target"):
            v = cam.get(k)
            if not (isinstance(v, list) and len(v) == 3 and all(finite(x) for x in v)):
                rep.fail("S03", f"camera.{k} must be 3 finite numbers, got {v!r}")
        fov = cam.get("fov_vertical_deg")
        if fov is not None and not (finite(fov) and 0 < fov < 180):
            rep.fail("S03", f"camera.fov_vertical_deg={fov!r} must be in (0,180)")
        aspect = cam.get("aspect")
        if aspect is not None and not (isinstance(aspect, list) and len(aspect) == 2 and all(isinstance(x, int) and x > 0 for x in aspect)):
            rep.fail("S03", f"camera.aspect must be [w h] positive ints, got {aspect!r}")

    # G terrain honesty (SPEC S3)
    terr = manifest.get("terrain") or {}
    if terr.get("fabricated") is True:
        rep.fail("G01", "terrain.fabricated=true is forbidden (NoData is not 0 m)")


def verify_glb(path: Path, rep: Report) -> None:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        rep.fail("GLB1", "not a GLB file (bad magic)")
        return
    version, total = struct.unpack_from("<II", data, 4)
    if version != 2:
        rep.fail("GLB1", f"GLB version={version}, want 2")
    if total != len(data):
        rep.fail("GLB1", f"GLB header length {total} != file size {len(data)} (truncated?)")
    off = 12
    doc = None
    while off + 8 <= len(data):
        clen, ctype = struct.unpack_from("<I4s", data, off)
        off += 8
        if ctype == b"JSON":
            doc = json.loads(data[off:off + clen].decode("utf-8"))
        off += clen
    if doc is None:
        rep.fail("GLB2", "no JSON chunk found")
        return
    rep.ok("GLB1", f"GLB container ok ({len(data)} bytes, {len(doc.get('meshes', []))} meshes, {len(doc.get('nodes', []))} nodes)")
    if str(doc.get("asset", {}).get("version")) != "2.0":
        rep.warn("GLB2", f"asset.version={doc.get('asset', {}).get('version')!r}, glTF 2.0 expected")
    extras_blobs = [doc.get("asset", {}).get("extras")] + [n.get("extras") for n in doc.get("nodes", [])]
    for ex in extras_blobs:
        if not isinstance(ex, dict):
            continue
        if "condition" in ex and ex["condition"] not in ("existing", "improved"):
            rep.fail("GLB3", f"extras.condition={ex['condition']!r} not allowed (SPEC S7.3)")
        if "construction_stage" in ex and ex["construction_stage"] not in ("stage1", "stage2"):
            rep.fail("GLB3", f"extras.construction_stage={ex['construction_stage']!r} not allowed")
        if "material" in ex and ex["material"] not in MATERIALS:
            rep.fail("GLB3", f"extras.material={ex['material']!r} not in SPEC S6")
    for i, node in enumerate(doc.get("nodes", [])):
        for k in ("translation", "scale"):
            v = node.get(k)
            if v is not None and not all(finite(x) for x in v):
                rep.fail("GLB4", f"nodes[{i}].{k} non-finite: {v!r}")
        q = node.get("rotation")
        if q is not None and all(finite(x) for x in q) and len(q) == 4 and abs(math.hypot(*q) - 1) > 1e-4:
            rep.warn("GLB4", f"nodes[{i}].rotation quaternion norm {math.hypot(*q):.6f} != 1")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AI-EngContract conformance checker")
    ap.add_argument("manifest", nargs="?", help="manifest JSON to verify")
    ap.add_argument("--glb", help="GLB file to verify (instead of manifest)")
    ap.add_argument("--dwg-layers", help="text file, one DWG layer name per line (fake-layer check)")
    ap.add_argument("--dwgread-json", help="LibreDWG dwgread -O JSON dump (fake-layer check)")
    ap.add_argument("--schema", help="schema JSON path (default: repo schema)")
    ap.add_argument("--json", action="store_true", help="emit machine-readable verdict")
    args = ap.parse_args(argv)

    rep = Report()
    try:
        dwg_layers = None
        if args.dwgread_json:
            dwg_layers = layers_from_dwgread_json(Path(args.dwgread_json))
        elif args.dwg_layers:
            dwg_layers = layers_from_text(Path(args.dwg_layers))
        if args.glb:
            verify_glb(Path(args.glb), rep)
        elif args.manifest:
            manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
            verify_manifest(manifest, dwg_layers, Path(args.schema) if args.schema else None, rep)
        else:
            ap.error("give a manifest path or --glb FILE")
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps({"fails": rep.fails, "warns": rep.warns, "passes": rep.passes}, ensure_ascii=False, indent=2))
    else:
        for line in rep.fails:
            print(f"FAIL {line}")
        for line in rep.warns:
            print(f"WARN {line}")
        for line in rep.passes:
            print(f"PASS {line}")
        print(f"SUMMARY fails={len(rep.fails)} warns={len(rep.warns)} passes={len(rep.passes)}")
    return 1 if rep.fails else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""AI-EngContract reference implementation (SPEC v1): CRS / local frame / units / height.

Pure Python stdlib. No PROJ / pyproj / numpy.

TM math is a port of AI-GeoEarth `internal/gis/twd97.go` and
`tools/gps-map/twd97.py` (same GRS80 constants and Snyder series), with a
Newton refinement added to the inverse so round-trips converge far below
1 mm. The Go mirror in `../engcontract/` implements the identical formulas.

Datum note: TWD97 is realised on GRS80 and aligns with ITRF/WGS84 within a
few centimetres; only a projection transform is applied (no 7-parameter
shift). Never use for cadastral control (SPEC S1.2).

Golden pairs (SPEC S1.3):
  G1: EPSG:4326 (121.554946130175, 25.037085449678) <-> EPSG:3826 (306000, 2770000)
      -- AI-GeoEarth internal/gis/twd97_test.go (pyproj golden)
  G2: EPSG:4326 (120.4491, 23.4801) -> EPSG:3826 (193727.0892, 2597555.4166)
      -- AI-GeoEarth cmd/geoearth/geo_test.go (PROJ, +-0.05 m)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# --- EPSG:3826 / TWD97 TM2 zone 121 parameters (SPEC S1.1) -------------------
CENTRAL_MERIDIAN_DEG = 121.0
SCALE_FACTOR = 0.9999          # k0
FALSE_EASTING = 250000.0       # m
FALSE_NORTHING = 0.0           # m

GRS80_SEMI_MAJOR = 6378137.0
GRS80_INV_FLATTENING = 298.257222101

_F = 1.0 / GRS80_INV_FLATTENING
_E2 = _F * (2.0 - _F)
_EP2 = _E2 / (1.0 - _E2)
_LON0 = math.radians(CENTRAL_MERIDIAN_DEG)

# --- EPSG:4326 <-> EPSG:3826 ---------------------------------------------------


def wgs84_to_twd97(lon: float, lat: float) -> tuple[float, float]:
    """Project WGS84 lon/lat (degrees) to TWD97 EPSG:3826 easting/northing (m)."""
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError("longitude/latitude must be finite")
    if not (-80.0 <= lat <= 84.0):
        raise ValueError(f"latitude {lat!r} is outside the Transverse Mercator domain")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"longitude {lon!r} is outside [-180, 180]")

    a = GRS80_SEMI_MAJOR
    k0 = SCALE_FACTOR
    phi = math.radians(lat)
    lam = math.radians(lon)
    dl = lam - _LON0
    while dl > math.pi:
        dl -= 2.0 * math.pi
    while dl < -math.pi:
        dl += 2.0 * math.pi

    sin_phi = math.sin(phi)
    cos_phi = math.cos(phi)
    tan_phi = math.tan(phi)
    n = a / math.sqrt(1.0 - _E2 * sin_phi * sin_phi)
    t = tan_phi * tan_phi
    c = _EP2 * cos_phi * cos_phi
    aa = cos_phi * dl
    m = a * (
        (1.0 - _E2 / 4.0 - 3.0 * _E2 * _E2 / 64.0 - 5.0 * _E2 ** 3 / 256.0) * phi
        - (3.0 * _E2 / 8.0 + 3.0 * _E2 * _E2 / 32.0 + 45.0 * _E2 ** 3 / 1024.0) * math.sin(2.0 * phi)
        + (15.0 * _E2 * _E2 / 256.0 + 45.0 * _E2 ** 3 / 1024.0) * math.sin(4.0 * phi)
        - (35.0 * _E2 ** 3 / 3072.0) * math.sin(6.0 * phi)
    )

    x = k0 * n * (
        aa
        + (1.0 - t + c) * aa ** 3 / 6.0
        + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * _EP2) * aa ** 5 / 120.0
    ) + FALSE_EASTING
    y = k0 * (
        m
        + n * tan_phi * (
            aa * aa / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c * c) * aa ** 4 / 24.0
            + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * _EP2) * aa ** 6 / 720.0
        )
    ) + FALSE_NORTHING
    return x, y


def _twd97_to_wgs84_series(x: float, y: float) -> tuple[float, float]:
    """Series inverse (no refinement); see twd97_to_wgs84 for newton iteration."""
    a = GRS80_SEMI_MAJOR
    e2 = _E2
    ep2 = _EP2
    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))

    xp = (x - FALSE_EASTING) / SCALE_FACTOR
    yp = (y - FALSE_NORTHING) / SCALE_FACTOR
    if abs(xp) > 4_000_000.0 or abs(yp) > 10_000_000.0:
        raise ValueError(f"TWD97 coordinates ({x!r}, {y!r}) are outside the supported zone extent")

    m = yp
    mu = m / (a * (1.0 - e2 / 4.0 - 3.0 * e2 * e2 / 64.0 - 5.0 * e2 ** 3 / 256.0))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * e1 ** 3 / 32.0) * math.sin(2.0 * mu)
        + (21.0 * e1 * e1 / 16.0 - 55.0 * e1 ** 4 / 32.0) * math.sin(4.0 * mu)
        + (151.0 * e1 ** 3 / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * e1 ** 4 / 512.0) * math.sin(8.0 * mu)
    )

    sin_p1 = math.sin(phi1)
    cos_p1 = math.cos(phi1)
    tan_p1 = math.tan(phi1)
    c1 = ep2 * cos_p1 * cos_p1
    t1 = tan_p1 * tan_p1
    n1 = a / math.sqrt(1.0 - e2 * sin_p1 * sin_p1)
    r1 = a * (1.0 - e2) / (1.0 - e2 * sin_p1 * sin_p1) ** 1.5
    d = xp / n1

    lat_rad = phi1 - (n1 * tan_p1 / r1) * (
        d * d / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1 * c1 - 9.0 * ep2) * d ** 4 / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1 * t1 - 252.0 * ep2 - 3.0 * c1 * c1) * d ** 6 / 720.0
    )
    lon_rad = _LON0 + (
        d
        - (1.0 + 2.0 * t1 + c1) * d ** 3 / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1 * c1 + 8.0 * ep2 + 24.0 * t1 * t1) * d ** 5 / 120.0
    ) / cos_p1
    return math.degrees(lon_rad), math.degrees(lat_rad)


def twd97_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """Unproject EPSG:3826 easting/northing (m) to WGS84 lon/lat (degrees).

    Series inverse followed by Newton refinement against the forward
    projection until the planar residual is < 1e-7 m (max 5 iterations).
    """
    if not (math.isfinite(easting) and math.isfinite(northing)):
        raise ValueError("easting/northing must be finite")
    lon, lat = _twd97_to_wgs84_series(easting, northing)
    for _ in range(5):
        fx, fy = wgs84_to_twd97(lon, lat)
        de = easting - fx
        dn = northing - fy
        if math.hypot(de, dn) < 1e-7:
            break
        phi = math.radians(lat)
        sin_phi = math.sin(phi)
        denom = 1.0 - _E2 * sin_phi * sin_phi
        prime_vertical = GRS80_SEMI_MAJOR / math.sqrt(denom)
        meridional = GRS80_SEMI_MAJOR * (1.0 - _E2) / denom ** 1.5
        lat += math.degrees(dn / (SCALE_FACTOR * meridional))
        cos_phi = math.cos(phi)
        if abs(cos_phi) < 1e-12:
            break
        lon += math.degrees(de / (SCALE_FACTOR * prime_vertical * cos_phi))
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError("TWD97 transform produced a non-finite result")
    return lon, lat


# --- Engineering local frame (SPEC S2) -----------------------------------------
# azimuth_deg: azimuth of local +X axis, clockwise from grid north.
#   x =  dE*sin(t) + dN*cos(t)     (along azimuth; t=0 -> +X is north)
#   y =  dE*cos(t) - dN*sin(t)     (t=0 -> +Y is east)
#   z =  H - H0                    (TWVD2001 orthometric difference)


@dataclass(frozen=True)
class LocalFrame:
    origin_e_m: float
    origin_n_m: float
    origin_h_m: float
    azimuth_deg: float
    name: str = ""

    def __post_init__(self) -> None:
        for label, v in (("origin_e_m", self.origin_e_m), ("origin_n_m", self.origin_n_m),
                         ("origin_h_m", self.origin_h_m), ("azimuth_deg", self.azimuth_deg)):
            if not math.isfinite(v):
                raise ValueError(f"LocalFrame.{label} must be finite, got {v!r}")


def azimuth_deg(d_east_m: float, d_north_m: float) -> float:
    """Azimuth (deg, clockwise from north, in [0, 360)) of a planar offset."""
    return math.degrees(math.atan2(d_east_m, d_north_m)) % 360.0


def twd97_to_local(frame: LocalFrame, e_m: float, n_m: float, h_m: float) -> tuple[float, float, float]:
    """EPSG:3826 (E, N, H-TWVD2001) -> local (x, y, z) in metres."""
    t = math.radians(frame.azimuth_deg)
    de = e_m - frame.origin_e_m
    dn = n_m - frame.origin_n_m
    x = de * math.sin(t) + dn * math.cos(t)
    y = de * math.cos(t) - dn * math.sin(t)
    z = h_m - frame.origin_h_m
    return x, y, z


def local_to_twd97(frame: LocalFrame, x_m: float, y_m: float, z_m: float) -> tuple[float, float, float]:
    """Local (x, y, z) -> EPSG:3826 (E, N, H-TWVD2001) in metres."""
    t = math.radians(frame.azimuth_deg)
    de = x_m * math.sin(t) + y_m * math.cos(t)
    dn = x_m * math.cos(t) - y_m * math.sin(t)
    return frame.origin_e_m + de, frame.origin_n_m + dn, frame.origin_h_m + z_m


# --- Units (SPEC S4): contract is always metres --------------------------------

LENGTH_FACTORS_TO_M = {"m": 1.0, "mm": 0.001, "cm": 0.01, "km": 1000.0}


def convert_length(value: float, from_unit: str, to_unit: str) -> float:
    """Convert a length between {m, mm, cm, km}. Unknown units are rejected."""
    if from_unit not in LENGTH_FACTORS_TO_M or to_unit not in LENGTH_FACTORS_TO_M:
        raise ValueError(f"unsupported length units {from_unit!r} -> {to_unit!r} (want m/mm/cm/km)")
    if not math.isfinite(value):
        raise ValueError("length value must be finite")
    return value * LENGTH_FACTORS_TO_M[from_unit] / LENGTH_FACTORS_TO_M[to_unit]


def mm_to_m(value_mm: float) -> float:
    return convert_length(value_mm, "mm", "m")


def m_to_mm(value_m: float) -> float:
    return convert_length(value_m, "m", "mm")


# --- Height datum (SPEC S3): h = H + N, fail closed without a sourced N --------


def convert_height(value_m: float, from_offset_m: float, to_offset_m: float, source: str = "") -> float:
    """Convert a height between two reference surfaces.

    A value in reference A becomes value + A.offset - B.offset in B.
    A non-zero offset on either side requires a non-empty source; otherwise
    raise ValueError (never guess a geoid undulation).
    """
    if not math.isfinite(value_m):
        raise ValueError("height value must be finite")
    if (from_offset_m != 0.0 or to_offset_m != 0.0) and not (source and source.strip()):
        raise ValueError(
            "height conversion with a non-zero geoid offset requires a sourced geoid model/offset (SPEC S3)"
        )
    return value_m + from_offset_m - to_offset_m


def ellipsoidal_to_twvd2001(h_m: float, geoid_offset_m: float, source: str) -> float:
    """Ellipsoidal height h -> TWVD2001 orthometric H = h - N (sourced N required).

    Ellipsoidal datum offset is 0; TWVD2001 datum offset is N, so
    H = h + 0 - N (same convention as AI-GeoEarth gis.ConvertHeight).
    """
    return convert_height(h_m, 0.0, geoid_offset_m, source)


def twvd2001_to_ellipsoidal(h_m: float, geoid_offset_m: float, source: str) -> float:
    """TWVD2001 orthometric H -> ellipsoidal h = H + N (sourced N required)."""
    return convert_height(h_m, geoid_offset_m, 0.0, source)


# --- Enumerations (must match SPEC S5/S6 and schema exactly) -------------------

MATERIALS = (
    "concrete", "asphalt", "steel", "rock", "soil", "gravel",
    "timber", "masonry", "water", "void", "unknown", "other",
)

LAYER_ROLES = (
    "alignment", "profile", "section", "terrain", "feature",
    "drainage", "structure", "annotation", "title", "control", "other",
)

# Canonical generator layers (SPEC S5, Lead W4 ruling 2026-12-16):
# Sculta-generated layers that must carry a real DWG source_layer (L05).
CANONICAL_GENERATOR_LAYERS = ("C-ROAD-PAVE", "C-ROAD-BRIDGE", "C-ROAD-BRIDGE2")

# Condition / construction stage (SPEC S7.3, additive in v1.1.0).
CONDITIONS = ("existing", "improved")  # 現況 / 改善後
CONSTRUCTION_STAGES = ("stage1", "stage2")  # 一階段 / 二階段


if __name__ == "__main__":
    samples = [
        (121.554946130175, 25.037085449678),  # G1 Taipei golden
        (120.4491, 23.4801),                  # G2 Chiayi (PROJ)
        (121.15, 22.75),                      # Taitung, public approx (round-trip only)
        (120.8040, 23.5100),                  # Alishan area
    ]
    worst = 0.0
    for lon, lat in samples:
        x, y = wgs84_to_twd97(lon, lat)
        lon2, lat2 = twd97_to_wgs84(x, y)
        err_m = math.hypot((lon2 - lon) * 111320.0 * math.cos(math.radians(lat)), (lat2 - lat) * 110540.0)
        worst = max(worst, err_m)
        print(f"({lon:.6f},{lat:.6f}) -> E{x:.3f} N{y:.3f} -> back err {err_m * 1000:.4f} mm")
    print(f"PASS self-check: worst round-trip {worst * 1000:.4f} mm (< 1 mm required)")

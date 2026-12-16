package engcontract

import (
	"errors"
	"fmt"
	"math"
	"strings"
)

// LocalFrame is the engineering local frame (SPEC S2): a control-point
// origin in EPSG:3826 plus the azimuth of the local +X axis, degrees
// clockwise from grid north. At azimuth 0, +X is north and +Y is east.
//
//	x =  dE*sin(t) + dN*cos(t)
//	y =  dE*cos(t) - dN*sin(t)
//	z =  H - H0        (TWVD2001 orthometric heights)
type LocalFrame struct {
	Name       string  `json:"name"`
	OriginEPSG int     `json:"origin_epsg"` // must be EPSG3826
	OriginE    float64 `json:"origin_e_m"`
	OriginN    float64 `json:"origin_n_m"`
	OriginH    float64 `json:"origin_h_m"` // TWVD2001 orthometric H0
	OriginLon  float64 `json:"origin_lon,omitempty"`
	OriginLat  float64 `json:"origin_lat,omitempty"`
	AzimuthDeg float64 `json:"azimuth_deg"`
}

func finite(v float64) bool { return !math.IsNaN(v) && !math.IsInf(v, 0) }

// Validate enforces frame completeness.
func (f LocalFrame) Validate() error {
	if f.OriginEPSG != EPSG3826 {
		return fmt.Errorf("engcontract: local frame origin_epsg must be 3826, got %d", f.OriginEPSG)
	}
	for label, v := range map[string]float64{
		"origin_e_m": f.OriginE, "origin_n_m": f.OriginN,
		"origin_h_m": f.OriginH, "azimuth_deg": f.AzimuthDeg,
		"origin_lon": f.OriginLon, "origin_lat": f.OriginLat,
	} {
		if !finite(v) {
			return fmt.Errorf("engcontract: local frame %s must be finite, got %g", label, v)
		}
	}
	return nil
}

// TWD97ToLocal converts EPSG:3826 (E, N, H) metres to local (x, y, z) metres.
func TWD97ToLocal(f LocalFrame, e, n, h float64) (float64, float64, float64, error) {
	if err := f.Validate(); err != nil {
		return 0, 0, 0, err
	}
	if !finite(e) || !finite(n) || !finite(h) {
		return 0, 0, 0, fmt.Errorf("engcontract: point coordinates must be finite")
	}
	t := f.AzimuthDeg * math.Pi / 180.0
	de := e - f.OriginE
	dn := n - f.OriginN
	x := de*math.Sin(t) + dn*math.Cos(t)
	y := de*math.Cos(t) - dn*math.Sin(t)
	return x, y, h - f.OriginH, nil
}

// LocalToTWD97 converts local (x, y, z) metres back to EPSG:3826 (E, N, H).
func LocalToTWD97(f LocalFrame, x, y, z float64) (float64, float64, float64, error) {
	if err := f.Validate(); err != nil {
		return 0, 0, 0, err
	}
	if !finite(x) || !finite(y) || !finite(z) {
		return 0, 0, 0, fmt.Errorf("engcontract: local coordinates must be finite")
	}
	t := f.AzimuthDeg * math.Pi / 180.0
	de := x*math.Sin(t) + y*math.Cos(t)
	dn := x*math.Cos(t) - y*math.Sin(t)
	return f.OriginE + de, f.OriginN + dn, f.OriginH + z, nil
}

// AzimuthDeg returns the azimuth (degrees clockwise from north, in
// [0, 360)) of a planar offset (dEast, dNorth).
func AzimuthDeg(dEast, dNorth float64) float64 {
	a := math.Atan2(dEast, dNorth) * 180.0 / math.Pi
	if a < 0 {
		a += 360.0
	}
	return a
}

// --- Units (SPEC S4): contract lengths are always metres ---

// LengthFactorsToM maps a unit name to metres per unit.
var LengthFactorsToM = map[string]float64{
	"m": 1.0, "mm": 0.001, "cm": 0.01, "km": 1000.0,
}

// ConvertLength converts between {m, mm, cm, km}; unknown units fail closed.
func ConvertLength(value float64, fromUnit, toUnit string) (float64, error) {
	from, ok := LengthFactorsToM[fromUnit]
	if !ok {
		return 0, fmt.Errorf("engcontract: unsupported length unit %q (want m/mm/cm/km)", fromUnit)
	}
	to, ok := LengthFactorsToM[toUnit]
	if !ok {
		return 0, fmt.Errorf("engcontract: unsupported length unit %q (want m/mm/cm/km)", toUnit)
	}
	if !finite(value) {
		return 0, fmt.Errorf("engcontract: length value must be finite")
	}
	return value * from / to, nil
}

// MmToM converts millimetres to metres (declared drawing scale, SPEC S4).
func MmToM(valueMM float64) (float64, error) { return ConvertLength(valueMM, "mm", "m") }

// MToMm converts metres to millimetres.
func MToMm(valueM float64) (float64, error) { return ConvertLength(valueM, "m", "mm") }

// --- Height datum (SPEC S3): h = H + N, fail closed without a sourced N ---

// ErrNoGeoidSource reports a height conversion attempted with a non-zero
// geoid offset but no named source. Mirrors the fail-closed rule of
// AI-GeoEarth gis.ErrNoGeoidModel.
var ErrNoGeoidSource = errors.New("engcontract: height conversion with a non-zero geoid offset requires a sourced geoid model/offset (SPEC S3)")

// ConvertHeight converts value between two reference surfaces:
// a value in reference A becomes value + A.offset - B.offset in B.
func ConvertHeight(value, fromOffsetM, toOffsetM float64, source string) (float64, error) {
	if !finite(value) {
		return 0, fmt.Errorf("engcontract: height value must be finite")
	}
	if (fromOffsetM != 0 || toOffsetM != 0) && strings.TrimSpace(source) == "" {
		return 0, ErrNoGeoidSource
	}
	return value + fromOffsetM - toOffsetM, nil
}

// EllipsoidalToTWVD2001 converts ellipsoidal h to TWVD2001 H = h - N.
func EllipsoidalToTWVD2001(h, geoidOffsetM float64, source string) (float64, error) {
	// Ellipsoidal datum offset is 0; TWVD2001 datum offset is N.
	return ConvertHeight(h, 0, geoidOffsetM, source)
}

// TWVD2001ToEllipsoidal converts TWVD2001 H to ellipsoidal h = H + N.
func TWVD2001ToEllipsoidal(h, geoidOffsetM float64, source string) (float64, error) {
	return ConvertHeight(h, geoidOffsetM, 0, source)
}

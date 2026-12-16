package engcontract

import (
	"math"
	"testing"
)

// Golden pairs (SPEC S1.3; same sources as tests/test_crs.py):
// G1 pyproj golden - AI-GeoEarth internal/gis/twd97_test.go:8-9
// G2 PROJ - AI-GeoEarth cmd/geoearth/geo_test.go:11-18
var (
	g1LonLat = [2]float64{121.554946130175, 25.037085449678}
	g1EN     = [2]float64{306000, 2770000}
	g2LonLat = [2]float64{120.4491, 23.4801}
	g2EN     = [2]float64{193727.0892, 2597555.4166}
)

func TestGoldenG1Inverse(t *testing.T) {
	lon, lat, err := TWD97ToWGS84(g1EN[0], g1EN[1])
	if err != nil {
		t.Fatal(err)
	}
	if math.Abs(lon-g1LonLat[0]) > 1e-7 || math.Abs(lat-g1LonLat[1]) > 1e-7 {
		t.Fatalf("G1 inverse = %.12f %.12f; want %.12f %.12f (±1e-7 deg)", lon, lat, g1LonLat[0], g1LonLat[1])
	}
}

func TestGoldenG1Forward(t *testing.T) {
	e, n, err := WGS84ToTWD97(g1LonLat[0], g1LonLat[1])
	if err != nil {
		t.Fatal(err)
	}
	if math.Abs(e-g1EN[0]) > 0.01 || math.Abs(n-g1EN[1]) > 0.01 {
		t.Fatalf("G1 forward = %.4f %.4f; want %.3f %.3f (±0.01 m)", e, n, g1EN[0], g1EN[1])
	}
}

func TestGoldenG2ForwardPROJ(t *testing.T) {
	e, n, err := WGS84ToTWD97(g2LonLat[0], g2LonLat[1])
	if err != nil {
		t.Fatal(err)
	}
	if math.Abs(e-g2EN[0]) > 0.05 || math.Abs(n-g2EN[1]) > 0.05 {
		t.Fatalf("G2 forward = %.4f %.4f; want %.4f %.4f (±0.05 m PROJ)", e, n, g2EN[0], g2EN[1])
	}
}

func TestRoundTripUnder1mm(t *testing.T) {
	lonLats := [][2]float64{
		g1LonLat, g2LonLat,
		{121.15, 22.75}, // Taitung public approx: round-trip only, not truth
		{121.6, 23.97},
		{120.8040, 23.5100},
		{120.3232, 23.4594},
		{121.0, 25.0330},
		{120.2, 23.5},
	}
	worst := 0.0
	for _, p := range lonLats {
		e, n, err := WGS84ToTWD97(p[0], p[1])
		if err != nil {
			t.Fatal(err)
		}
		lon, lat, err := TWD97ToWGS84(e, n)
		if err != nil {
			t.Fatal(err)
		}
		e2, n2, err := WGS84ToTWD97(lon, lat)
		if err != nil {
			t.Fatal(err)
		}
		if d := math.Hypot(e2-e, n2-n); d > worst {
			worst = d
		}
		if math.Hypot(e2-e, n2-n) >= 1e-3 {
			t.Fatalf("round trip %v err %.4f mm >= 1 mm", p, math.Hypot(e2-e, n2-n)*1000)
		}
	}
	t.Logf("[evidence] 4326->3826->4326->3826 worst planar err over %d pts: %.4f mm", len(lonLats), worst*1000)

	ens := [][2]float64{
		{306000, 2770000}, {250000, 2600020}, {193000, 2500000}, {320000, 2650000}, {265405, 2516608},
	}
	worst = 0
	for _, p := range ens {
		lon, lat, err := TWD97ToWGS84(p[0], p[1])
		if err != nil {
			t.Fatal(err)
		}
		e2, n2, err := WGS84ToTWD97(lon, lat)
		if err != nil {
			t.Fatal(err)
		}
		if d := math.Hypot(e2-p[0], n2-p[1]); d > worst {
			worst = d
		}
		if math.Hypot(e2-p[0], n2-p[1]) >= 1e-3 {
			t.Fatalf("round trip %v err %.4f mm >= 1 mm", p, math.Hypot(e2-p[0], n2-p[1])*1000)
		}
	}
	t.Logf("[evidence] 3826->4326->3826 worst planar err over %d pts: %.4f mm", len(ens), worst*1000)
}

func TestDomainGuards(t *testing.T) {
	if _, _, err := WGS84ToTWD97(121.5, 95); err == nil {
		t.Fatal("latitude 95 must fail closed")
	}
	if _, _, err := WGS84ToTWD97(math.Inf(1), 23); err == nil {
		t.Fatal("infinite longitude must fail closed")
	}
	if _, _, err := TWD97ToWGS84(9_000_000, 9_000_000); err == nil {
		t.Fatal("out-of-zone extent must fail closed")
	}
	if _, _, err := TWD97ToWGS84(math.NaN(), 2600000); err == nil {
		t.Fatal("NaN easting must fail closed")
	}
}

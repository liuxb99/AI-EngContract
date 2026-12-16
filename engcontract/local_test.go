package engcontract

import (
	"errors"
	"math"
	"testing"
)

func TestLocalSpecVectors(t *testing.T) {
	f := LocalFrame{Name: "t", OriginEPSG: EPSG3826, OriginE: 250000, OriginN: 2600000, OriginH: 100, AzimuthDeg: 0}
	x, y, z, err := TWD97ToLocal(f, 250000, 2600100, 105) // 100 m north
	if err != nil {
		t.Fatal(err)
	}
	if x != 100 || y != 0 || z != 5 {
		t.Fatalf("north point local = %g %g %g; want 100 0 5", x, y, z)
	}
	x, y, z, err = TWD97ToLocal(f, 250100, 2600000, 100) // 100 m east
	if err != nil {
		t.Fatal(err)
	}
	if x != 0 || y != 100 || z != 0 {
		t.Fatalf("east point local = %g %g %g; want 0 100 0", x, y, z)
	}

	f90 := LocalFrame{OriginEPSG: EPSG3826, AzimuthDeg: 90}
	x, y, _, err = TWD97ToLocal(f90, 0, 100, 0) // SPEC: azimuth 90, north point -> (0,-100)
	if err != nil {
		t.Fatal(err)
	}
	if math.Abs(x) > 1e-9 || math.Abs(y+100) > 1e-9 {
		t.Fatalf("azimuth90 north point = %g %g; want 0 -100", x, y)
	}
}

func TestLocalRoundTrip(t *testing.T) {
	f := LocalFrame{Name: "T9K233 illustrative", OriginEPSG: EPSG3826,
		OriginE: 292405.704, OriginN: 2619874.9815, OriginH: 152.83, AzimuthDeg: 37.5}
	for _, p := range [][3]float64{
		{292405.704, 2619874.9815, 152.83},
		{293000, 2620000, 160},
		{250000, 2600000, 0},
	} {
		x, y, z, err := TWD97ToLocal(f, p[0], p[1], p[2])
		if err != nil {
			t.Fatal(err)
		}
		e2, n2, h2, err := LocalToTWD97(f, x, y, z)
		if err != nil {
			t.Fatal(err)
		}
		if math.Hypot(e2-p[0], n2-p[1]) > 1e-6 || math.Abs(h2-p[2]) > 1e-9 {
			t.Fatalf("local round trip %v -> %v", p, [3]float64{e2, n2, h2})
		}
	}
	bad := f
	bad.OriginEPSG = EPSG4326
	if _, _, _, err := TWD97ToLocal(bad, 0, 0, 0); err == nil {
		t.Fatal("frame with origin_epsg 4326 must be refused (SPEC S2 origin is 3826)")
	}
}

func TestAzimuthDeg(t *testing.T) {
	cases := []struct{ de, dn, want float64 }{{0, 1, 0}, {1, 0, 90}, {0, -1, 180}, {-1, 0, 270}}
	for _, c := range cases {
		if got := AzimuthDeg(c.de, c.dn); math.Abs(got-c.want) > 1e-9 {
			t.Fatalf("AzimuthDeg(%g,%g) = %g; want %g", c.de, c.dn, got, c.want)
		}
	}
}

func TestUnitsAndHeight(t *testing.T) {
	if v, err := MmToM(1000); err != nil || v != 1 {
		t.Fatalf("MmToM(1000) = %g %v; want 1", v, err)
	}
	if v, err := MToMm(1); err != nil || v != 1000 {
		t.Fatalf("MToMm(1) = %g %v; want 1000", v, err)
	}
	if _, err := ConvertLength(1, "inch", "m"); err == nil {
		t.Fatal("unknown unit must fail closed")
	}
	// Illustrative N only (SPEC S3 example; not a measured value).
	if v, err := TWVD2001ToEllipsoidal(100, 23.5, "example-grid-illustrative"); err != nil || v != 123.5 {
		t.Fatalf("TWVD2001ToEllipsoidal = %g %v; want 123.5", v, err)
	}
	if v, err := EllipsoidalToTWVD2001(123.5, 23.5, "example-grid-illustrative"); err != nil || v != 100 {
		t.Fatalf("EllipsoidalToTWVD2001 = %g %v; want 100", v, err)
	}
	if _, err := EllipsoidalToTWVD2001(123.5, 23.5, ""); !errors.Is(err, ErrNoGeoidSource) {
		t.Fatalf("unsourced offset err = %v; want ErrNoGeoidSource", err)
	}
}

func TestContractBlocksAndPlacement(t *testing.T) {
	if err := (Units{Length: "m", DrawingUnits: "mm", UnitScaleToM: 0.001}).Validate(); err != nil {
		t.Fatal(err)
	}
	if err := (Units{Length: "m", DrawingUnits: "mm"}).Validate(); err == nil {
		t.Fatal("mm drawing without scale must fail (SPEC S4)")
	}
	if err := (Units{Length: "mm"}).Validate(); err == nil {
		t.Fatal("contract unit other than m must fail")
	}
	if err := (VerticalRef{Datum: VerticalTWVD2001, HeightType: HeightOrthometric}).Validate(); err != nil {
		t.Fatal(err)
	}
	if err := (VerticalRef{Datum: VerticalTWVD2001, HeightType: HeightOrthometric, GeoidOffsetM: 23.5}).Validate(); err == nil {
		t.Fatal("non-zero offset without source must fail (SPEC S3)")
	}
	if err := (CRSRef{EPSG: 3825}).Validate(); err == nil {
		t.Fatal("EPSG:3825 is out of contract v1 scope and must be refused here")
	}
	ok := ModelPlacement{Name: "w", OriginCRS: EPSG3826,
		Origin:           OriginXYZ{X: 292405.704, Y: 2619874.9815, Z: 152.83},
		RotationEulerDeg: []float64{0, 0, 37.5}, Scale: 1}
	if err := ok.Validate(); err != nil {
		t.Fatal(err)
	}
	both := ok
	both.RotationQuaternion = []float64{1, 0, 0, 0}
	if err := both.Validate(); err == nil {
		t.Fatal("euler+quaternion together must fail (SPEC S7)")
	}
	badQuat := ModelPlacement{Name: "q", OriginCRS: EPSG3826, Origin: OriginXYZ{},
		RotationQuaternion: []float64{2, 0, 0, 0}}
	if err := badQuat.Validate(); err == nil {
		t.Fatal("non-unit quaternion must fail")
	}
	if got := NormalizeMaterial(Material("unobtainium")); got != MaterialOther {
		t.Fatalf("unknown material normalized to %q; want other", got)
	}
	if len(Materials) != 12 || len(LayerRoles) != 11 {
		t.Fatalf("enum sizes drifted: materials=%d roles=%d (SPEC S5/S6)", len(Materials), len(LayerRoles))
	}
}

func TestW4CanonicalGeneratorLayers(t *testing.T) {
	want := []string{"C-ROAD-PAVE", "C-ROAD-BRIDGE", "C-ROAD-BRIDGE2"}
	if len(CanonicalGeneratorLayers) != len(want) {
		t.Fatalf("CanonicalGeneratorLayers = %v; want %v (SPEC S5 W4 lock)", CanonicalGeneratorLayers, want)
	}
	for i, w := range want {
		if CanonicalGeneratorLayers[i] != w {
			t.Fatalf("CanonicalGeneratorLayers[%d] = %q; want %q (SPEC S5 W4 lock)", i, CanonicalGeneratorLayers[i], w)
		}
	}
	// BRIDGE and BRIDGE2 are distinct semantic domains; merging is forbidden.
	if LayerGeneratorBridge == LayerGeneratorBridge2 {
		t.Fatal("BRIDGE and BRIDGE2 must remain distinct layers (SPEC S5 W4)")
	}
}

func TestV11ExpansionBlocks(t *testing.T) {
	if !ConditionExisting.Valid() || !ConditionImproved.Valid() || Condition("future").Valid() {
		t.Fatal("condition enum drift (SPEC S7.3)")
	}
	if !Stage1.Valid() || !Stage2.Valid() || ConstructionStage("stage3").Valid() {
		t.Fatal("construction_stage enum drift (SPEC S7.3)")
	}
	ok := Structures{
		SlabCantilever: &SlabCantilever{CantileverWidthM: 1.5, ThicknessM: 0.25, Material: MaterialConcrete},
		WallExisting:   &WallExisting{HeightM: 3.2, Material: MaterialConcrete},
		RebarDowel:     &RebarDowel{DiameterMM: 16, SpacingM: 0.2, EmbedmentM: 0.3, Material: MaterialSteel},
	}
	if err := ok.Validate(); err != nil {
		t.Fatal(err)
	}
	bad := Structures{RebarDowel: &RebarDowel{DiameterMM: 0, Material: MaterialSteel}}
	if err := bad.Validate(); err == nil {
		t.Fatal("dowel with diameter 0 must fail")
	}
	badSlab := Structures{SlabCantilever: &SlabCantilever{CantileverWidthM: 1.5, ThicknessM: 0.25, Material: Material("unobtainium")}}
	if err := badSlab.Validate(); err == nil {
		t.Fatal("slab with unknown material must fail schema-conformance validation")
	}
	cam := CameraParams{OriginCRS: EPSG3826,
		Position:       []float64{292405.704, 2619874.9815, 152.83},
		Target:         []float64{292505.704, 2619974.9815, 150},
		FOVVerticalDeg: 55, Aspect: []int{16, 9}, Up: []float64{0, 0, 1}}
	if err := cam.Validate(); err != nil {
		t.Fatal(err)
	}
	cam.FOVVerticalDeg = 180
	if err := cam.Validate(); err == nil {
		t.Fatal("fov 180 must fail (open interval)")
	}
	cam.FOVVerticalDeg = 55
	cam.Position = []float64{1, 2}
	if err := cam.Validate(); err == nil {
		t.Fatal("position with 2 values must fail")
	}
}

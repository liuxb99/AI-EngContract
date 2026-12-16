// Package engcontract is the Go mirror of AI-EngContract SPEC v1
// (CivilCAD / GeoEarth / Sculta shared exchange contract).
//
// This package is intentionally dependency-free (stdlib only): the same
// files are vendored into AI-GeoEarth/internal/engcontract and may be
// mirrored into AI-CivilCAD (SPEC Appendix A). Keep formulas byte-identical
// with ref/crs.py; on any semantic change update SPEC + schema + both
// implementations + tests together (SPEC S9).
package engcontract

import (
	"fmt"
	"math"
	"strings"
)

// Schema is the contract identifier locked to MAJOR 1 (SPEC S9).
const Schema = "engcontract/v1"

// Version is the full semver of this specification line.
const Version = "1.1.0"

// EPSG codes allowed by the contract (SPEC S1.1).
const (
	EPSG4326 = 4326 // WGS84 geographic; contract objects use x=lon, y=lat
	EPSG3826 = 3826 // TWD97 TM2 zone 121: lon0=121E, k0=0.9999, FE=250000
)

// Status is the provenance-honesty vocabulary (SPEC S8.3).
type Status string

const (
	StatusVerified            Status = "VERIFIED"
	StatusDetectedNotVerified Status = "DETECTED_NOT_VERIFIED"
	StatusOperatorOverride    Status = "OPERATOR_OVERRIDE"
	StatusLocal               Status = "LOCAL"
)

func (s Status) Valid() bool {
	switch s {
	case StatusVerified, StatusDetectedNotVerified, StatusOperatorOverride, StatusLocal:
		return true
	}
	return false
}

// Material is the material enumeration (SPEC S6). Values must match
// schema/engcontract-v1.json $defs.material exactly.
type Material string

const (
	MaterialConcrete Material = "concrete"
	MaterialAsphalt  Material = "asphalt"
	MaterialSteel    Material = "steel"
	MaterialRock     Material = "rock"
	MaterialSoil     Material = "soil"
	MaterialGravel   Material = "gravel"
	MaterialTimber   Material = "timber"
	MaterialMasonry  Material = "masonry"
	MaterialWater    Material = "water"
	MaterialVoid     Material = "void"
	MaterialUnknown  Material = "unknown"
	MaterialOther    Material = "other"
)

// Materials lists every published material value. Published values are
// never recycled (SPEC S9).
var Materials = []Material{
	MaterialConcrete, MaterialAsphalt, MaterialSteel, MaterialRock,
	MaterialSoil, MaterialGravel, MaterialTimber, MaterialMasonry,
	MaterialWater, MaterialVoid, MaterialUnknown, MaterialOther,
}

func (m Material) Valid() bool {
	for _, v := range Materials {
		if m == v {
			return true
		}
	}
	return false
}

// NormalizeMaterial maps an unknown (e.g. future-version) material to
// MaterialOther while preserving the original string at the call site
// (SPEC S6/S9: never crash, never silently rewrite).
func NormalizeMaterial(m Material) Material {
	if m.Valid() {
		return m
	}
	return MaterialOther
}

// LayerRole is the semantic role of a layer (SPEC S5).
type LayerRole string

const (
	RoleAlignment  LayerRole = "alignment"
	RoleProfile    LayerRole = "profile"
	RoleSection    LayerRole = "section"
	RoleTerrain    LayerRole = "terrain"
	RoleFeature    LayerRole = "feature"
	RoleDrainage   LayerRole = "drainage"
	RoleStructure  LayerRole = "structure"
	RoleAnnotation LayerRole = "annotation"
	RoleTitle      LayerRole = "title"
	RoleControl    LayerRole = "control"
	RoleOther      LayerRole = "other"
)

// LayerRoles lists every published role value.
var LayerRoles = []LayerRole{
	RoleAlignment, RoleProfile, RoleSection, RoleTerrain, RoleFeature,
	RoleDrainage, RoleStructure, RoleAnnotation, RoleTitle, RoleControl, RoleOther,
}

func (r LayerRole) Valid() bool {
	for _, v := range LayerRoles {
		if r == v {
			return true
		}
	}
	return false
}

// VerticalDatum names a height reference surface (SPEC S3).
type VerticalDatum string

const (
	VerticalTWVD2001    VerticalDatum = "TWVD2001"
	VerticalEllipsoidal VerticalDatum = "ellipsoidal"
	VerticalOrthometric VerticalDatum = "orthometric"
	VerticalUnknown     VerticalDatum = "unknown"
)

// HeightType distinguishes orthometric H from ellipsoidal h.
type HeightType string

const (
	HeightOrthometric HeightType = "orthometric"
	HeightEllipsoidal HeightType = "ellipsoidal"
)

// VerticalRef is the vertical block of a manifest (SPEC S3).
type VerticalRef struct {
	Datum        VerticalDatum `json:"datum"`
	HeightType   HeightType    `json:"height_type"`
	GeoidOffsetM float64       `json:"geoid_offset_m"`
	GeoidSource  string        `json:"geoid_source,omitempty"`
}

// Validate enforces the fail-closed height rule: a non-zero geoid offset
// requires a named source.
func (v VerticalRef) Validate() error {
	switch v.Datum {
	case VerticalTWVD2001, VerticalEllipsoidal, VerticalOrthometric, VerticalUnknown:
	default:
		return fmt.Errorf("engcontract: vertical datum %q not allowed", v.Datum)
	}
	switch v.HeightType {
	case HeightOrthometric, HeightEllipsoidal:
	default:
		return fmt.Errorf("engcontract: height_type %q not allowed", v.HeightType)
	}
	if v.GeoidOffsetM != 0 && strings.TrimSpace(v.GeoidSource) == "" {
		return fmt.Errorf("engcontract: non-zero geoid_offset_m requires geoid_source (SPEC S3)")
	}
	return nil
}

// CRSRef is the primary-plane declaration of a manifest (SPEC S8.1).
type CRSRef struct {
	EPSG   int    `json:"epsg"`
	Name   string `json:"name,omitempty"`
	Status Status `json:"status,omitempty"`
}

func (c CRSRef) Validate() error {
	if c.EPSG != EPSG3826 && c.EPSG != EPSG4326 {
		return fmt.Errorf("engcontract: epsg %d not allowed by contract v1 (want 3826 or 4326)", c.EPSG)
	}
	if c.Status != "" && !c.Status.Valid() {
		return fmt.Errorf("engcontract: crs status %q not allowed", c.Status)
	}
	return nil
}

// Units is the units block (SPEC S4). Length is always metres.
type Units struct {
	Length       string  `json:"length"`
	DrawingUnits string  `json:"drawing_units,omitempty"`
	UnitScaleToM float64 `json:"unit_scale_to_m,omitempty"`
}

func (u Units) Validate() error {
	if u.Length != "m" {
		return fmt.Errorf("engcontract: contract length unit must be \"m\", got %q", u.Length)
	}
	switch u.DrawingUnits {
	case "", "m":
		return nil
	case "mm", "cm":
		if !(u.UnitScaleToM > 0) || math.IsNaN(u.UnitScaleToM) || math.IsInf(u.UnitScaleToM, 0) {
			return fmt.Errorf("engcontract: drawing_units %q requires unit_scale_to_m > 0 (SPEC S4)", u.DrawingUnits)
		}
		return nil
	default:
		return fmt.Errorf("engcontract: drawing_units %q not allowed (want m/mm/cm)", u.DrawingUnits)
	}
}

// ModelPlacement places a model in the engineering scene (SPEC S7).
// Exactly one of RotationEulerDeg / RotationQuaternion may be set;
// both empty means identity rotation. Rotation is R = Rz*Ry*Rx
// (column-vector convention).
type ModelPlacement struct {
	Name               string    `json:"name"`
	Layer              string    `json:"layer,omitempty"`
	Material           Material  `json:"material,omitempty"`
	OriginCRS          int       `json:"origin_crs"`
	RotationEulerDeg   []float64 `json:"rotation_euler_deg,omitempty"`
	RotationQuaternion []float64 `json:"rotation_quaternion,omitempty"`
	Scale              float64   `json:"scale,omitempty"`
	Origin             OriginXYZ `json:"origin"`
}

// OriginXYZ is a placement origin: 3826 -> (E, N, H-TWVD2001);
// 4326 -> (lon, lat, H-TWVD2001). Matches schema modelPlacement.origin.
type OriginXYZ struct {
	X float64 `json:"x"`
	Y float64 `json:"y"`
	Z float64 `json:"z"`
}

// Validate checks the placement rules that JSON Schema cannot fully
// express: euler/quaternion exclusivity, unit-quaternion norm, scale > 0.
func (p ModelPlacement) Validate() error {
	if strings.TrimSpace(p.Name) == "" {
		return fmt.Errorf("engcontract: model name is required")
	}
	if p.OriginCRS != EPSG3826 && p.OriginCRS != EPSG4326 {
		return fmt.Errorf("engcontract: model %q origin_crs %d not allowed (want 3826 or 4326)", p.Name, p.OriginCRS)
	}
	for _, v := range []float64{p.Origin.X, p.Origin.Y, p.Origin.Z} {
		if math.IsNaN(v) || math.IsInf(v, 0) {
			return fmt.Errorf("engcontract: model %q origin must be finite", p.Name)
		}
	}
	hasEuler := len(p.RotationEulerDeg) > 0
	hasQuat := len(p.RotationQuaternion) > 0
	if hasEuler && hasQuat {
		return fmt.Errorf("engcontract: model %q sets both euler and quaternion (SPEC S7: exactly one)", p.Name)
	}
	if hasEuler && len(p.RotationEulerDeg) != 3 {
		return fmt.Errorf("engcontract: model %q rotation_euler_deg must have 3 values", p.Name)
	}
	if hasQuat {
		if len(p.RotationQuaternion) != 4 {
			return fmt.Errorf("engcontract: model %q rotation_quaternion must have 4 values [w x y z]", p.Name)
		}
		var n float64
		for _, v := range p.RotationQuaternion {
			if math.IsNaN(v) || math.IsInf(v, 0) {
				return fmt.Errorf("engcontract: model %q quaternion must be finite", p.Name)
			}
			n += v * v
		}
		if math.Abs(math.Sqrt(n)-1) > 1e-6 {
			return fmt.Errorf("engcontract: model %q quaternion norm %.9f is not 1 (tolerance 1e-6)", p.Name, math.Sqrt(n))
		}
	}
	if p.Scale != 0 && !(p.Scale > 0) {
		return fmt.Errorf("engcontract: model %q scale must be > 0 (0 means default 1.0)", p.Name)
	}
	if p.Material != "" && !p.Material.Valid() {
		// Unknown materials are preserved by callers via NormalizeMaterial;
		// a placement claiming schema conformance must not carry them.
		return fmt.Errorf("engcontract: model %q material %q not in SPEC S6 enumeration", p.Name, p.Material)
	}
	return nil
}

// Canonical generator layers (SPEC S5, Lead W4 ruling 2026-12-16):
// Sculta-generated layers that must carry a real DWG source_layer (L05).
// C-ROAD-BRIDGE (pier positions) and C-ROAD-BRIDGE2 (bridge/rivercourse
// lines) have different semantic domains and must never be merged.
const (
	LayerGeneratorPavement = "C-ROAD-PAVE"
	LayerGeneratorBridge   = "C-ROAD-BRIDGE"
	LayerGeneratorBridge2  = "C-ROAD-BRIDGE2"
)

// CanonicalGeneratorLayers lists every legalised generator layer (W4).
var CanonicalGeneratorLayers = []string{
	LayerGeneratorPavement, LayerGeneratorBridge, LayerGeneratorBridge2,
}

// --- v1.1.0 additive blocks (SPEC S7.1-S7.3) ---

// Condition is the site-condition epoch: existing (現況) or improved (改善後).
type Condition string

const (
	ConditionExisting Condition = "existing"
	ConditionImproved Condition = "improved"
)

func (c Condition) Valid() bool { return c == ConditionExisting || c == ConditionImproved }

// ConstructionStage is stage1 (一階段) or stage2 (二階段).
type ConstructionStage string

const (
	Stage1 ConstructionStage = "stage1"
	Stage2 ConstructionStage = "stage2"
)

func (s ConstructionStage) Valid() bool { return s == Stage1 || s == Stage2 }

func positiveDim(name string, v float64) error {
	if !finite(v) || !(v > 0) {
		return fmt.Errorf("engcontract: %s must be a positive finite number, got %g", name, v)
	}
	return nil
}

// SlabCantilever is a cantilever slab declaration (SPEC S7.1 懸臂版).
type SlabCantilever struct {
	CantileverWidthM float64  `json:"cantilever_width_m"`
	ThicknessM       float64  `json:"thickness_m"`
	LengthM          float64  `json:"length_m,omitempty"`
	Material         Material `json:"material"`
	MaterialDetail   string   `json:"material_detail,omitempty"`
}

func (s SlabCantilever) Validate() error {
	if err := positiveDim("slab_cantilever.cantilever_width_m", s.CantileverWidthM); err != nil {
		return err
	}
	if err := positiveDim("slab_cantilever.thickness_m", s.ThicknessM); err != nil {
		return err
	}
	if s.LengthM != 0 {
		if err := positiveDim("slab_cantilever.length_m", s.LengthM); err != nil {
			return err
		}
	}
	if !s.Material.Valid() {
		return fmt.Errorf("engcontract: slab_cantilever.material %q not in SPEC S6 enumeration", s.Material)
	}
	return nil
}

// WallExisting is an existing retaining-wall declaration (SPEC S7.1 既有擋土牆).
type WallExisting struct {
	HeightM        float64  `json:"height_m"`
	ThicknessM     float64  `json:"thickness_m,omitempty"`
	LengthM        float64  `json:"length_m,omitempty"`
	Material       Material `json:"material"`
	MaterialDetail string   `json:"material_detail,omitempty"`
}

func (w WallExisting) Validate() error {
	if err := positiveDim("wall_existing.height_m", w.HeightM); err != nil {
		return err
	}
	if w.ThicknessM != 0 {
		if err := positiveDim("wall_existing.thickness_m", w.ThicknessM); err != nil {
			return err
		}
	}
	if w.LengthM != 0 {
		if err := positiveDim("wall_existing.length_m", w.LengthM); err != nil {
			return err
		}
	}
	if !w.Material.Valid() {
		return fmt.Errorf("engcontract: wall_existing.material %q not in SPEC S6 enumeration", w.Material)
	}
	return nil
}

// RebarDowel is a dowel-bar declaration (SPEC S7.1 植筋).
// DiameterMM is the single documented mm exception (SPEC S4).
type RebarDowel struct {
	DiameterMM     float64  `json:"diameter_mm"`
	SpacingM       float64  `json:"spacing_m,omitempty"`
	EmbedmentM     float64  `json:"embedment_m,omitempty"`
	Count          int      `json:"count,omitempty"`
	Material       Material `json:"material"`
	MaterialDetail string   `json:"material_detail,omitempty"`
}

func (r RebarDowel) Validate() error {
	if err := positiveDim("rebar_dowel.diameter_mm", r.DiameterMM); err != nil {
		return err
	}
	if r.SpacingM != 0 {
		if err := positiveDim("rebar_dowel.spacing_m", r.SpacingM); err != nil {
			return err
		}
	}
	if r.EmbedmentM != 0 {
		if err := positiveDim("rebar_dowel.embedment_m", r.EmbedmentM); err != nil {
			return err
		}
	}
	if r.Count < 0 {
		return fmt.Errorf("engcontract: rebar_dowel.count must be >= 0, got %d", r.Count)
	}
	if !r.Material.Valid() {
		return fmt.Errorf("engcontract: rebar_dowel.material %q not in SPEC S6 enumeration", r.Material)
	}
	return nil
}

// Structures groups the SPEC S7.1 declarations; nil members are absent.
type Structures struct {
	SlabCantilever *SlabCantilever `json:"slab_cantilever,omitempty"`
	WallExisting   *WallExisting   `json:"wall_existing,omitempty"`
	RebarDowel     *RebarDowel     `json:"rebar_dowel,omitempty"`
}

func (st Structures) Validate() error {
	if st.SlabCantilever != nil {
		if err := st.SlabCantilever.Validate(); err != nil {
			return err
		}
	}
	if st.WallExisting != nil {
		if err := st.WallExisting.Validate(); err != nil {
			return err
		}
	}
	if st.RebarDowel != nil {
		if err := st.RebarDowel.Validate(); err != nil {
			return err
		}
	}
	return nil
}

// CameraParams is the shared viewpoint declaration (SPEC S7.2) so
// GeoEarth (B) and render (E) reproduce the same view.
type CameraParams struct {
	OriginCRS      int       `json:"origin_crs"`
	Position       []float64 `json:"position"`
	Target         []float64 `json:"target"`
	FOVVerticalDeg float64   `json:"fov_vertical_deg,omitempty"`
	Aspect         []int     `json:"aspect,omitempty"`
	Up             []float64 `json:"up,omitempty"`
}

func (c CameraParams) Validate() error {
	if c.OriginCRS != EPSG3826 && c.OriginCRS != EPSG4326 {
		return fmt.Errorf("engcontract: camera origin_crs %d not allowed (want 3826 or 4326)", c.OriginCRS)
	}
	for label, v := range map[string][]float64{"position": c.Position, "target": c.Target} {
		if len(v) != 3 {
			return fmt.Errorf("engcontract: camera %s must have 3 values, got %d", label, len(v))
		}
		for _, x := range v {
			if !finite(x) {
				return fmt.Errorf("engcontract: camera %s must be finite", label)
			}
		}
	}
	if len(c.Up) != 0 && len(c.Up) != 3 {
		return fmt.Errorf("engcontract: camera up must have 3 values, got %d", len(c.Up))
	}
	if c.FOVVerticalDeg != 0 && !(c.FOVVerticalDeg > 0 && c.FOVVerticalDeg < 180) {
		return fmt.Errorf("engcontract: camera fov_vertical_deg must be in (0,180), got %g", c.FOVVerticalDeg)
	}
	if len(c.Aspect) != 0 {
		if len(c.Aspect) != 2 || c.Aspect[0] <= 0 || c.Aspect[1] <= 0 {
			return fmt.Errorf("engcontract: camera aspect must be [w h] positive integers, got %v", c.Aspect)
		}
	}
	return nil
}

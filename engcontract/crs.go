package engcontract

import (
	"fmt"
	"math"
)

// EPSG:3826 (TWD97 / TM2 zone 121) parameters, SPEC S1.1.
const (
	tmCentralMeridianDeg = 121.0
	tmScaleFactor        = 0.9999
	tmFalseEasting       = 250000.0
	tmFalseNorthing      = 0.0

	grs80SemiMajor   = 6378137.0
	grs80InverseFlat = 298.257222101
)

// WGS84ToTWD97 projects EPSG:4326 lon/lat (degrees) to EPSG:3826
// easting/northing (metres). Pure TM series (Snyder), identical to
// ref/crs.py wgs84_to_twd97 and AI-GeoEarth internal/gis tmForward.
func WGS84ToTWD97(lon, lat float64) (float64, float64, error) {
	if math.IsNaN(lon) || math.IsNaN(lat) || math.IsInf(lon, 0) || math.IsInf(lat, 0) {
		return 0, 0, fmt.Errorf("engcontract: longitude/latitude must be finite")
	}
	if lat < -80 || lat > 84 {
		return 0, 0, fmt.Errorf("engcontract: latitude %g is outside the Transverse Mercator domain", lat)
	}
	if lon < -180 || lon > 180 {
		return 0, 0, fmt.Errorf("engcontract: longitude %g is outside [-180, 180]", lon)
	}
	f := 1.0 / grs80InverseFlat
	e2 := f * (2 - f)
	ep2 := e2 / (1 - e2)
	lon0 := tmCentralMeridianDeg * math.Pi / 180.0

	phi := lat * math.Pi / 180.0
	lam := lon * math.Pi / 180.0
	dl := lam - lon0
	for dl > math.Pi {
		dl -= 2 * math.Pi
	}
	for dl < -math.Pi {
		dl += 2 * math.Pi
	}

	sinPhi := math.Sin(phi)
	cosPhi := math.Cos(phi)
	tanPhi := math.Tan(phi)
	n := grs80SemiMajor / math.Sqrt(1-e2*sinPhi*sinPhi)
	t := tanPhi * tanPhi
	c := ep2 * cosPhi * cosPhi
	a := cosPhi * dl
	m := grs80SemiMajor * ((1-e2/4-3*e2*e2/64-5*e2*e2*e2/256)*phi -
		(3*e2/8+3*e2*e2/32+45*e2*e2*e2/1024)*math.Sin(2*phi) +
		(15*e2*e2/256+45*e2*e2*e2/1024)*math.Sin(4*phi) -
		(35*e2*e2*e2/3072)*math.Sin(6*phi))

	x := tmScaleFactor*n*(a+(1-t+c)*a*a*a/6+(5-18*t+t*t+72*c-58*ep2)*a*a*a*a*a/120) + tmFalseEasting
	y := tmScaleFactor*(m+n*tanPhi*(a*a/2+(5-t+9*c+4*c*c)*a*a*a*a/24+
		(61-58*t+t*t+600*c-330*ep2)*a*a*a*a*a*a/720)) + tmFalseNorthing
	return x, y, nil
}

// TWD97ToWGS84 unprojects EPSG:3826 easting/northing (metres) to
// EPSG:4326 lon/lat (degrees): series inverse followed by Newton
// refinement against WGS84ToTWD97 until the planar residual is
// < 1e-7 m (max 5 iterations). Identical to ref/crs.py twd97_to_wgs84.
func TWD97ToWGS84(easting, northing float64) (float64, float64, error) {
	if math.IsNaN(easting) || math.IsNaN(northing) || math.IsInf(easting, 0) || math.IsInf(northing, 0) {
		return 0, 0, fmt.Errorf("engcontract: easting/northing must be finite")
	}
	lon, lat, err := tmInverseSeries(easting, northing)
	if err != nil {
		return 0, 0, err
	}
	f := 1.0 / grs80InverseFlat
	e2 := f * (2 - f)
	for i := 0; i < 5; i++ {
		fx, fy, ferr := WGS84ToTWD97(lon, lat)
		if ferr != nil {
			return 0, 0, ferr
		}
		de := easting - fx
		dn := northing - fy
		if math.Hypot(de, dn) < 1e-7 {
			break
		}
		phi := lat * math.Pi / 180.0
		sinPhi := math.Sin(phi)
		denom := 1 - e2*sinPhi*sinPhi
		primeVertical := grs80SemiMajor / math.Sqrt(denom)
		meridional := grs80SemiMajor * (1 - e2) / math.Pow(denom, 1.5)
		lat += (dn / (tmScaleFactor * meridional)) * 180.0 / math.Pi
		cosPhi := math.Cos(phi)
		if math.Abs(cosPhi) < 1e-12 {
			break
		}
		lon += (de / (tmScaleFactor * primeVertical * cosPhi)) * 180.0 / math.Pi
	}
	if math.IsNaN(lon) || math.IsNaN(lat) || math.IsInf(lon, 0) || math.IsInf(lat, 0) {
		return 0, 0, fmt.Errorf("engcontract: TWD97 transform produced a non-finite result")
	}
	return lon, lat, nil
}

func tmInverseSeries(x, y float64) (float64, float64, error) {
	f := 1.0 / grs80InverseFlat
	e2 := f * (2 - f)
	ep2 := e2 / (1 - e2)
	e1 := (1 - math.Sqrt(1-e2)) / (1 + math.Sqrt(1-e2))
	lon0 := tmCentralMeridianDeg * math.Pi / 180.0

	xp := (x - tmFalseEasting) / tmScaleFactor
	yp := (y - tmFalseNorthing) / tmScaleFactor
	if math.Abs(xp) > 4_000_000 || math.Abs(yp) > 10_000_000 {
		return 0, 0, fmt.Errorf("engcontract: TWD97 coordinates (%g, %g) are outside the supported zone extent", x, y)
	}

	mu := yp / (grs80SemiMajor * (1 - e2/4 - 3*e2*e2/64 - 5*e2*e2*e2/256))
	phi1 := mu +
		(3*e1/2-27*e1*e1*e1/32)*math.Sin(2*mu) +
		(21*e1*e1/16-55*e1*e1*e1*e1/32)*math.Sin(4*mu) +
		(151*e1*e1*e1/96)*math.Sin(6*mu) +
		(1097*e1*e1*e1*e1/512)*math.Sin(8*mu)

	sinPhi1 := math.Sin(phi1)
	cosPhi1 := math.Cos(phi1)
	tanPhi1 := math.Tan(phi1)
	c1 := ep2 * cosPhi1 * cosPhi1
	t1 := tanPhi1 * tanPhi1
	n1 := grs80SemiMajor / math.Sqrt(1-e2*sinPhi1*sinPhi1)
	r1 := grs80SemiMajor * (1 - e2) / math.Pow(1-e2*sinPhi1*sinPhi1, 1.5)
	d := xp / n1

	latRad := phi1 - (n1*tanPhi1/r1)*(d*d/2-
		(5+3*t1+10*c1-4*c1*c1-9*ep2)*d*d*d*d/24+
		(61+90*t1+298*c1+45*t1*t1-252*ep2-3*c1*c1)*d*d*d*d*d*d/720)
	lonRad := lon0 + (d-(1+2*t1+c1)*d*d*d/6+
		(5-2*c1+28*t1-3*c1*c1+8*ep2+24*t1*t1)*d*d*d*d*d/120)/cosPhi1

	return lonRad * 180.0 / math.Pi, latRad * 180.0 / math.Pi, nil
}

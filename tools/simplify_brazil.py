"""Regenerates Brazil.js from a states GeoJSON.

    curl -sLo brazil-states.geojson \
      https://raw.githubusercontent.com/codeforgermany/click_that_hood/main/public/data/brazil-states.geojson
    python3 -I tools/simplify_brazil.py brazil-states.geojson Brazil.js

Equirectangular projection, Douglas-Peucker simplification, islands smaller
than 8% of a state's main body dropped.
"""
import json, sys, math
if len(sys.argv) != 3:
    sys.exit(__doc__)
src, out = sys.argv[1], sys.argv[2]
d = json.load(open(src))
LON0, LON1, LAT0, LAT1 = -74.2, -34.6, 5.4, -33.9
W = LON1 - LON0; H = LAT0 - LAT1; S = max(W, H)
def proj(p): return ((p[0]-LON0)/S, (LAT0-p[1])/S)
def dp(pts, eps):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; dmax, idx = 0, 0
    for i in range(1, len(pts)-1):
        p = pts[i]
        num = abs((b[1]-a[1])*p[0]-(b[0]-a[0])*p[1]+b[0]*a[1]-b[1]*a[0])
        den = math.hypot(b[1]-a[1], b[0]-a[0]) or 1e-9
        dd = num/den
        if dd > dmax: dmax, idx = dd, i
    if dmax > eps:
        return dp(pts[:idx+1], eps)[:-1] + dp(pts[idx:], eps)
    return [a, b]
def area(r): return abs(sum(r[i][0]*r[i-1][1]-r[i-1][0]*r[i][1] for i in range(len(r))))/2
regions = {'1':'N','2':'NE','3':'N','4':'SE','5':'S','6':'CO'}
res = {}
total = 0
for f in d['features']:
    g = f['geometry']; polys = g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]
    rings = [[proj(p) for p in poly[0][:-1]] for poly in polys]
    rings.sort(key=area, reverse=True)
    keep = [r for r in rings if area(r) > area(rings[0])*0.08]
    simp = []
    for r in keep:
        s = dp(r, 0.0035)
        if len(s) < 6: s = dp(r, 0.0008)
        if len(s) >= 4: simp.append([[round(x,4), round(y,4)] for x,y in s])
    r0 = simp[0]; A = 0; cx = cy = 0
    for i in range(len(r0)):
        x0,y0 = r0[i-1]; x1,y1 = r0[i]; c = x0*y1-x1*y0; A += c; cx += (x0+x1)*c; cy += (y0+y1)*c
    A /= 2; cx /= 6*A; cy /= 6*A
    p = f['properties']
    res[p['sigla']] = {'name': p['name'], 'rings': simp, 'cx': round(cx,4), 'cy': round(cy,4)}
    total += sum(len(r) for r in simp)
js = ".pragma library\n\n// Brazil's 27 states, simplified by tools/simplify_brazil.py from\n// click_that_hood's brazil-states.geojson (MIT, Code for America; originally\n// CodeGeo's shapefiles of IBGE data). Equirectangular, x and y in 0..1 of the\n// country's longer side.\n\nvar aspect = %s\nvar states = %s\n" % (round((LAT0-LAT1)/S,4), json.dumps(res, ensure_ascii=False, separators=(',',':')))
open(out,'w').write(js)
print(total, len(js), round(W/S,3), round(H/S,3))

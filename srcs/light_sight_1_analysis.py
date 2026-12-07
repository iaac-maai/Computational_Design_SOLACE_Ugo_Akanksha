"""
SOLACE - Person A - COMPONENT 1: Grid and analysis
Paste into a Grasshopper Python 3 Script component.

INPUTS   rooms    Curve  List
         walls    Curve  List
         windows  Curve  List
         spacing  float  Item
         rays     int    Item
OUTPUTS  pts, nu, nv, inside, exposure, glare, info
(keep the default 'out' output too, it shows errors)

DATA CONTRACT: index i = v * nu + u, row by row from the bottom-left.
Points outside rooms stay in the list with value 0.
exposure = min(area/150, 1), glare = min(g/2, 1). 1 = more sensory load.
"""
import math
import System
import Rhino.Geometry as rg
import rhinoscriptsyntax as rs

RAY_LENGTH = 30.0
AREA_MAX = 150.0
GLARE_MAX = 2.0

s = spacing if spacing else 1.0
n_rays = int(rays) if rays else 24


def curves_from(x):
    if x is None:
        return []
    if not isinstance(x, (list, tuple, System.Collections.IList)):
        x = [x]
    out_ = []
    for c in x:
        if isinstance(c, System.Guid):
            c = rs.coercecurve(c)
        if c is not None:
            out_.append(c)
    return out_


def to_segments(curves):
    segs = []
    for c in curves:
        ok, pl = c.TryGetPolyline()
        if ok:
            p_ = [pl[k] for k in range(pl.Count)]
        else:
            params = c.DivideByCount(16, True)
            p_ = [c.PointAt(t) for t in params] if params else []
        for k in range(len(p_) - 1):
            a, b = p_[k], p_[k + 1]
            segs.append(((a.X, a.Y), (b.X, b.Y)))
    return segs


def ray_hit(px, py, dx, dy, segs):
    best = None
    for (ax, ay), (bx, by) in segs:
        ex, ey = bx - ax, by - ay
        den = dx * ey - dy * ex
        if abs(den) < 1e-9:
            continue
        apx, apy = ax - px, ay - py
        t = (apx * ey - apy * ex) / den
        u = (apx * dy - apy * dx) / den
        if t > 1e-6 and -1e-9 <= u <= 1 + 1e-9:
            if best is None or t < best:
                best = t
    return best


def isovist_area(px, py, segs, directions):
    hx, hy = [], []
    for dx, dy in directions:
        t = ray_hit(px, py, dx, dy, segs)
        if t is None or t > RAY_LENGTH:
            t = RAY_LENGTH
        hx.append(px + dx * t)
        hy.append(py + dy * t)
    area = 0.0
    n = len(hx)
    for k in range(n):
        k2 = (k + 1) % n
        area += hx[k] * hy[k2] - hx[k2] * hy[k]
    return abs(area) * 0.5


rooms = curves_from(rooms)
walls = curves_from(walls)
windows = curves_from(windows)

pts, inside, exposure, glare = [], [], [], []
nu = nv = 0
info = ""

if not rooms:
    info = "Connect SOLACE_Rooms curves to 'rooms'."
else:
    # ---- grid (starts half a cell inside so no point sits on a wall)
    bbox = rg.BoundingBox.Empty
    for c in rooms:
        bbox.Union(c.GetBoundingBox(True))
    x0, y0 = bbox.Min.X + s / 2.0, bbox.Min.Y + s / 2.0
    nu = int(math.floor((bbox.Max.X - x0) / s)) + 1
    nv = int(math.floor((bbox.Max.Y - y0) / s)) + 1

    for v in range(nv):
        for u in range(nu):
            p = rg.Point3d(x0 + u * s, y0 + v * s, 0)
            pts.append(p)
            ins = False
            for c in rooms:
                r = c.Contains(p, rg.Plane.WorldXY, 0.01)
                if r == rg.PointContainment.Inside or r == rg.PointContainment.Coincident:
                    ins = True
                    break
            inside.append(ins)

    # ---- visual exposure (isovist area)
    segs = to_segments(walls)
    directions = [(math.cos(math.radians(k * 360.0 / n_rays)),
                   math.sin(math.radians(k * 360.0 / n_rays))) for k in range(n_rays)]
    for i, p in enumerate(pts):
        if not inside[i] or not segs:
            exposure.append(0.0)
        else:
            exposure.append(min(isovist_area(p.X, p.Y, segs, directions) / AREA_MAX, 1.0))

    # ---- glare (distance to windows)
    wins = []
    for w in windows:
        mid = w.PointAtNormalizedLength(0.5)
        wins.append((mid.X, mid.Y, w.GetLength()))
    for i, p in enumerate(pts):
        if not inside[i]:
            glare.append(0.0)
        else:
            g = 0.0
            for mx, my, wl in wins:
                g += wl / (1.0 + (p.X - mx) ** 2 + (p.Y - my) ** 2)
            glare.append(min(g / GLARE_MAX, 1.0))

    info = "grid {} x {} = {} pts, {} inside, {} wall segments, {} windows.".format(
        nu, nv, len(pts), sum(1 for b in inside if b), len(segs), len(wins))

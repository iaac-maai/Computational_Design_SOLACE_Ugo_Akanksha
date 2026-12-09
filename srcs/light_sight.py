"""
SOLACE - Person A: Light & Sight
Paste this whole file into ONE Grasshopper Script component (Python 3, Rhino 8).

INPUTS (right-click each input and set Type hint / Item access as shown):
    rooms     Curve   List   closed curves from layer SOLACE_Rooms
    walls     Curve   List   curves from layer SOLACE_Walls
    windows   Curve   List   lines from layer SOLACE_Windows
    spacing   float   Item   1.0 while building, 0.5 for the final video
    rays      int     Item   24 (use 8 while testing)
    score     float   List   Person B's score (optional; leave empty until B is ready)
    warnings  bool    List   Person B's warnings (optional)

OUTPUTS (create these outputs on the component):
    pts, nu, nv, inside, exposure, glare, mesh, landscape, circles, info

DATA CONTRACT (do not change):
    index i = v * nu + u, row by row from the bottom-left
    points outside rooms stay in the list with value 0
    exposure = min(area/150, 1), glare = min(g/2, 1)   (fixed scaling)
    1 always means more sensory load
"""
import math
import Rhino.Geometry as rg
import System.Drawing as sd

# ---------------------------------------------------------------- settings
RAY_LENGTH = 30.0       # metres
AREA_MAX = 150.0        # fixed scaling for exposure
GLARE_MAX = 2.0         # fixed scaling for glare
LANDSCAPE_H = 3.0       # metres of height at score = 1
CIRCLE_R = 0.3

s = spacing if spacing else 1.0
n_rays = int(rays) if rays else 24

import System
import rhinoscriptsyntax as rs


def curves_from(x):
    if x is None:
        return []
    if not isinstance(x, (list, tuple, System.Collections.IList)):
        x = [x]
    out = []
    for c in x:
        if isinstance(c, System.Guid):
            c = rs.coercecurve(c)
        if c is not None:
            out.append(c)
    return out


rooms = curves_from(rooms)
walls = curves_from(walls)
windows = curves_from(windows)


# ---------------------------------------------------------------- helpers
def to_segments(curves):
    """Turn any list of curves into a list of straight segments ((x1,y1),(x2,y2))."""
    segs = []
    for c in curves or []:
        if c is None:
            continue
        ok, pl = c.TryGetPolyline()
        if ok:
            pts_ = [pl[k] for k in range(pl.Count)]
        else:
            # curved wall: approximate with 16 straight pieces
            params = c.DivideByCount(16, True)
            pts_ = [c.PointAt(t) for t in params] if params else []
        for k in range(len(pts_) - 1):
            a, b = pts_[k], pts_[k + 1]
            segs.append(((a.X, a.Y), (b.X, b.Y)))
    return segs


def ray_hit(px, py, dx, dy, segs):
    """Nearest distance t along the ray to any wall segment, or None."""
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


def gradient(v):
    """periwinkle (0) -> aqua -> peach -> pink -> magenta (1)"""
    stops = [(98, 104, 222), (120, 205, 215), (255, 196, 160), (244, 128, 196), (214, 40, 128)]
    v = max(0.0, min(1.0, v)) * 4
    k = min(int(v), 3)
    f = v - k
    a, b = stops[k], stops[k + 1]
    return sd.Color.FromArgb(*[int(a[c] + (b[c] - a[c]) * f) for c in range(3)])


# ---------------------------------------------------------------- A1: grid
pts, inside = [], []
nu = nv = 0
info = ""

if not rooms:
    info = "Connect SOLACE_Rooms curves to 'rooms'."
else:
    bbox = rg.BoundingBox.Empty
    for c in rooms:
        bbox.Union(c.GetBoundingBox(True))
    # start half a cell inside so no grid point sits exactly on a wall
    x0, y0 = bbox.Min.X + s / 2.0, bbox.Min.Y + s / 2.0
    nu = int(math.floor((bbox.Max.X - x0) / s)) + 1
    nv = int(math.floor((bbox.Max.Y - y0) / s)) + 1

    for v in range(nv):            # outer loop = rows
        for u in range(nu):        # inner loop = columns
            p = rg.Point3d(x0 + u * s, y0 + v * s, 0)
            pts.append(p)
            ins = False
            for c in rooms:
                r = c.Contains(p, rg.Plane.WorldXY, 0.01)
                if r == rg.PointContainment.Inside or r == rg.PointContainment.Coincident:
                    ins = True
                    break
            inside.append(ins)

    # ------------------------------------------------------------ A2: exposure
    segs = to_segments(walls)
    directions = [(math.cos(math.radians(k * 360.0 / n_rays)),
                   math.sin(math.radians(k * 360.0 / n_rays))) for k in range(n_rays)]
    exposure = []
    for i, p in enumerate(pts):
        if not inside[i] or not segs:
            exposure.append(0.0)
        else:
            a = isovist_area(p.X, p.Y, segs, directions)
            exposure.append(min(a / AREA_MAX, 1.0))

    # ------------------------------------------------------------ A3: glare
    wins = []
    for w in windows or []:
        if w is None:
            continue
        mid = w.PointAtNormalizedLength(0.5)
        wins.append((mid.X, mid.Y, w.GetLength()))
    glare = []
    for i, p in enumerate(pts):
        if not inside[i]:
            glare.append(0.0)
        else:
            g = 0.0
            for mx, my, wl in wins:
                d2 = (p.X - mx) ** 2 + (p.Y - my) ** 2
                g += wl / (1.0 + d2)
            glare.append(min(g / GLARE_MAX, 1.0))

    # ------------------------------------------------------------ A4: heatmap mesh
    # what colours the mesh: B's score if connected, otherwise a simple preview
    if score and len(score) == len(pts):
        sc = [float(x) for x in score]
    else:
        sc = [(exposure[i] + glare[i]) / 2.0 for i in range(len(pts))]
        info += "Preview colours (average of exposure and glare). Connect B's score to replace. "

    mesh = rg.Mesh()
    for i, p in enumerate(pts):
        mesh.Vertices.Add(p)
        mesh.VertexColors.Add(gradient(sc[i]) if inside[i] else sd.Color.FromArgb(230, 230, 230))
    for v in range(nv - 1):                 # stop before the last row
        for u in range(nu - 1):             # stop before the last column
            i = v * nu + u
            if inside[i] and inside[i + 1] and inside[i + nu + 1] and inside[i + nu]:
                mesh.Faces.AddFace(i, i + 1, i + nu + 1, i + nu)
    mesh.Normals.ComputeNormals()
    # (no mesh.Compact(): it would delete unused vertices and shift indices vs the grid)

    # ------------------------------------------------------------ A5: 3D landscape
    landscape = mesh.DuplicateMesh()
    for i in range(landscape.Vertices.Count):
        pt = landscape.Vertices[i]
        landscape.Vertices.SetVertex(i, pt.X, pt.Y, sc[i] * LANDSCAPE_H if inside[i] else 0.0)
    landscape.Normals.ComputeNormals()

    # ------------------------------------------------------------ A6: warning circles
    circles = []
    if warnings and len(warnings) == len(pts):
        for i, flag in enumerate(warnings):
            if flag:
                pl = rg.Plane(rg.Point3d(pts[i].X, pts[i].Y, 0.05), rg.Vector3d.ZAxis)
                circles.append(rg.Circle(pl, CIRCLE_R))

    info += "grid {} x {} = {} pts, {} inside, {} wall segments, {} windows.".format(
        nu, nv, len(pts), sum(1 for b in inside if b), len(segs), len(wins))

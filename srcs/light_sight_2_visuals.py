"""
SOLACE - Person A - COMPONENT 2: Visuals
Paste into a second Grasshopper Python 3 Script component.

INPUTS   pts         Point3d  List   from component 1
         nu          int      Item   from component 1
         nv          int      Item   from component 1
         inside      bool     List   from component 1
         exposure    float    List   from component 1
         glare       float    List   from component 1
         score       float    List   from Person B (leave empty for a preview)
         warnings    bool     List   from Person B (optional)
  optional - add these inputs only if you want them (the script works without them):
         walls       Curve    List   SOLACE_Walls - cells that cross a wall are left open,
                                     so walls read as clean gaps in the heatmap
         noise_load  float    List   from Person B, so 'show' can display it
         escape      float    List   from Person B, so 'show' can display it
         show        int      Item   Value List: 0 score, 1 exposure, 2 glare, 3 noise, 4 escape
         vmax        float    Item   value shown as full magenta (default 0.7). Keep it FIXED
                                     when comparing plans, so the colours mean the same thing
         height      float    Item   landscape height in metres at full magenta (default 4)
         contour     float    Item   contour line spacing in metres (default 0.25, 0 = none)
OUTPUTS  mesh, landscape, contours, circles, rings, beacons, walls3d,
         legend_colors, legend_tags, info
(keep the default 'out' output too)

PREVIEW TIPS
    mesh / landscape   show as they are (vertex colours)
    walls3d            Custom Preview, light grey, about 70% transparency
    rings, beacons     Custom Preview, white
    contours           Custom Preview, black or dark grey
    legend             Grasshopper 'Legend' component: legend_colors -> C, legend_tags -> T
"""
import System
import Rhino.Geometry as rg
import System.Drawing as sd
import rhinoscriptsyntax as rs

CIRCLE_R = 0.3
WALL_H = 3.0
BEACON_H = 1.2


def opt(name, default):
    """Value of an optional input; works even if the input was never created."""
    v = globals().get(name)
    if v is None or (isinstance(v, (list, tuple, System.Collections.IList)) and len(v) == 0):
        return default
    return v


# 5-stop iridescent scale: periwinkle (calm) -> aqua -> peach -> pink -> magenta (overload)
STOPS = [(0.00, (98, 104, 222)),
         (0.25, (120, 205, 215)),
         (0.50, (255, 196, 160)),
         (0.75, (244, 128, 196)),
         (1.00, (214, 40, 128))]


def gradient(v, top=1.0):
    v = max(0.0, min(1.0, v / top if top > 0 else v))
    for (t0, c0), (t1, c1) in zip(STOPS, STOPS[1:]):
        if v <= t1:
            k = (v - t0) / (t1 - t0)
            return sd.Color.FromArgb(*[int(c0[i] + (c1[i] - c0[i]) * k) for i in range(3)])
    return sd.Color.FromArgb(*STOPS[-1][1])


def wall_segments(x):
    segs = []
    if x is None:
        return segs
    if not isinstance(x, (list, tuple, System.Collections.IList)):
        x = [x]
    for c in x:
        if isinstance(c, System.Guid):
            c = rs.coercecurve(c)
        if c is None:
            continue
        ok, pl = c.TryGetPolyline()
        if ok:
            p_ = [(pl[k].X, pl[k].Y) for k in range(pl.Count)]
        else:
            params = c.DivideByCount(16, True)
            p_ = [(c.PointAt(t).X, c.PointAt(t).Y) for t in params] if params else []
        segs.extend((p_[k], p_[k + 1]) for k in range(len(p_) - 1))
    return segs


def crosses(p, q, seg, tol=1e-6):
    (ax, ay), (bx, by) = seg
    dx, dy = q[0] - p[0], q[1] - p[1]
    ex, ey = bx - ax, by - ay
    den = dx * ey - dy * ex
    if abs(den) < 1e-12:
        return False
    wx, wy = ax - p[0], ay - p[1]
    t = (wx * ey - wy * ex) / den
    u = (wx * dy - wy * dx) / den
    return -tol <= t <= 1 + tol and -tol <= u <= 1 + tol


def cell_blocked(corners, segs):
    """A cell is blocked if a wall crosses either of its diagonals."""
    a, b, c, d = corners
    return any(crosses(a, c, s) or crosses(b, d, s) for s in segs)


mesh = None
landscape = None
contours, circles, rings, beacons, walls3d = [], [], [], [], []
legend_colors, legend_tags = [], []
info = ""

def to_point(p):
    """Point3d from a point, a Grasshopper/Rhino object id or a Point object."""
    if isinstance(p, System.Guid):
        p = rs.coerce3dpoint(p)
    if hasattr(p, "Location"):
        p = p.Location
    return p


pts = [to_point(p) for p in (pts or [])]

if not pts or not nu or not nv:
    info = "Connect pts, nu, nv and inside from component 1."
else:
    n = len(pts)
    nu = int(nu)
    nv = int(nv)
    if not (len(inside) == n and nu * nv == n):
        info = "List lengths do not match the grid ({} pts, {} x {}).".format(n, nu, nv)
    else:
        top = float(opt("vmax", 0.7))
        H = float(opt("height", 4.0))
        step = float(opt("contour", 0.25))
        show = int(opt("show", 0))
        segs = wall_segments(opt("walls", None))

        # ---- which values to display
        layers = [("score", score), ("exposure", exposure), ("glare", glare),
                  ("noise", opt("noise_load", None)), ("escape", opt("escape", None))]
        name, vals = layers[show] if 0 <= show < len(layers) else layers[0]
        if vals and len(vals) == n:
            sc = [float(x) for x in vals]
            info = "Showing {}. ".format(name)
        else:
            if vals and len(vals) != n:
                info = "{} has {} values but the grid has {}. ".format(name, len(vals), n)
            elif show != 0:
                info = "'{}' is not connected. ".format(name)
            sc = [(exposure[i] + glare[i]) / 2.0 if exposure and glare else 0.0 for i in range(n)]
            info += "Preview colours (average of exposure and glare). "

        # ---- heatmap mesh and 3D landscape (same faces, same vertex order as the grid)
        mesh = rg.Mesh()
        landscape = rg.Mesh()
        for i, p in enumerate(pts):
            c = gradient(sc[i], top) if inside[i] else sd.Color.FromArgb(215, 214, 222)
            z = min(sc[i] / top, 1.0) * H if (inside[i] and top > 0) else 0.0
            mesh.Vertices.Add(p.X, p.Y, 0.0)
            landscape.Vertices.Add(p.X, p.Y, z)
            mesh.VertexColors.Add(c)
            landscape.VertexColors.Add(c)
        open_cells = 0
        for v in range(nv - 1):
            for u in range(nu - 1):
                i = v * nu + u
                idx = (i, i + 1, i + nu + 1, i + nu)
                if not all(inside[k] for k in idx):
                    continue
                if segs and cell_blocked([(pts[k].X, pts[k].Y) for k in idx], segs):
                    open_cells += 1
                    continue
                mesh.Faces.AddFace(*idx)
                landscape.Faces.AddFace(*idx)
        # NOTE: no mesh.Compact() - it would delete unused vertices and break i <-> grid point
        mesh.Normals.ComputeNormals()
        landscape.Normals.ComputeNormals()

        # ---- contour lines on the landscape
        if step > 0 and H > 0 and landscape.Faces.Count:
            try:
                contours = list(rg.Mesh.CreateContourCurves(
                    landscape, rg.Point3d(0, 0, step), rg.Point3d(0, 0, H), step, 0.001))
            except Exception:
                contours = list(rg.Mesh.CreateContourCurves(
                    landscape, rg.Point3d(0, 0, step), rg.Point3d(0, 0, H), step))

        # ---- warnings: flat circles (plan), rings + beacons (landscape)
        if warnings and len(warnings) == n:
            for i, flag in enumerate(warnings):
                if not flag:
                    continue
                x, y = pts[i].X, pts[i].Y
                z = landscape.Vertices[i].Z
                circles.append(rg.Circle(rg.Plane(rg.Point3d(x, y, 0.05), rg.Vector3d.ZAxis), CIRCLE_R))
                rings.append(rg.Circle(rg.Plane(rg.Point3d(x, y, z + 0.05), rg.Vector3d.ZAxis), CIRCLE_R))
                beacons.append(rg.Line(rg.Point3d(x, y, z), rg.Point3d(x, y, z + BEACON_H)))

        # ---- walls as thin 3D surfaces, for the landscape view
        for (a, b) in segs:
            ln = rg.LineCurve(rg.Point3d(a[0], a[1], 0), rg.Point3d(b[0], b[1], 0))
            srf = rg.Surface.CreateExtrusion(ln, rg.Vector3d(0, 0, WALL_H))
            if srf:
                walls3d.append(srf)

        # ---- legend for the Grasshopper 'Legend' component
        labels = ["calm", "", "moderate", "", "overload"]
        for k, lab in enumerate(labels):
            val = top * k / 4.0
            legend_colors.append(gradient(val, top))
            legend_tags.append("{:.2f}  {}".format(val, lab).strip())

        info += "{} points, {} faces, {} cells cut by walls, {} warnings.".format(
            n, mesh.Faces.Count, open_cells, len(circles))

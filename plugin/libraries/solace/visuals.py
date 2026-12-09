"""Visuals: the coloured map, 3D landscape, contours, warning marks and legend for a Result."""
import Rhino.Geometry as rg
import System.Drawing as sd

from .geometry import curves_from, segments

CIRCLE_R = 0.3        # warning circle radius, m
WALL_H = 3.0          # wall height in the landscape view, m
BEACON_H = 1.2        # warning beacon height, m
SHOWS = ["score", "exposure", "glare", "noise", "escape"]

# 5-stop iridescent scale: periwinkle (calm) -> aqua -> peach -> pink -> magenta (overload)
STOPS = [(0.00, (98, 104, 222)),
         (0.25, (120, 205, 215)),
         (0.50, (255, 196, 160)),
         (0.75, (244, 128, 196)),
         (1.00, (214, 40, 128))]
OUTSIDE = (215, 214, 222)


def gradient(v, top=1.0):
    v = max(0.0, min(1.0, v / top if top > 0 else v))
    for (t0, c0), (t1, c1) in zip(STOPS, STOPS[1:]):
        if v <= t1:
            k = (v - t0) / (t1 - t0)
            return sd.Color.FromArgb(*[int(c0[i] + (c1[i] - c0[i]) * k) for i in range(3)])
    return sd.Color.FromArgb(*STOPS[-1][1])


def _crosses(p, q, seg, tol=1e-6):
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
    return any(_crosses(a, c, s) or _crosses(b, d, s) for s in segs)


class Visuals(object):
    def __init__(self):
        self.mesh = self.landscape = None
        self.contours, self.circles, self.rings, self.beacons, self.walls3d = [], [], [], [], []
        self.legend_colors, self.legend_tags = [], []
        self.info = ""


def make_visuals(result, walls=None, show=0, vmax=0.7, height=4.0, contour=0.25):
    """show: 0 score, 1 exposure, 2 glare, 3 noise, 4 escape (or the name)."""
    out = Visuals()
    if result is None:
        out.info = "Connect a SOLACE result."
        return out
    g = result.grid
    pts, inside, nu, nv, n = g.pts, g.inside, g.nu, g.nv, len(g.pts)
    top = float(vmax) if vmax is not None else 0.7
    H = float(height) if height is not None else 4.0
    step = float(contour) if contour is not None else 0.25
    if isinstance(show, str):
        show = SHOWS.index(show.lower()) if show.lower() in SHOWS else 0
    show = int(show or 0)
    segs = segments(curves_from(walls))

    layers = [("score", result.score), ("exposure", g.exposure), ("glare", g.glare),
              ("noise", result.noise_load), ("escape", result.escape)]
    name, vals = layers[show] if 0 <= show < len(layers) else layers[0]
    sc = [float(x) for x in vals]
    out.info = "Showing {}. ".format(name)

    # ---- heatmap mesh and 3D landscape (same faces, same vertex order as the grid)
    mesh, land = rg.Mesh(), rg.Mesh()
    for i, p in enumerate(pts):
        c = gradient(sc[i], top) if inside[i] else sd.Color.FromArgb(*OUTSIDE)
        z = min(sc[i] / top, 1.0) * H if (inside[i] and top > 0) else 0.0
        mesh.Vertices.Add(p.X, p.Y, 0.0)
        land.Vertices.Add(p.X, p.Y, z)
        mesh.VertexColors.Add(c)
        land.VertexColors.Add(c)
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
            land.Faces.AddFace(*idx)
    # no mesh.Compact(): it would delete unused vertices and break vertex i <-> grid point i
    mesh.Normals.ComputeNormals()
    land.Normals.ComputeNormals()
    out.mesh, out.landscape = mesh, land

    # ---- contour lines on the landscape
    if step > 0 and H > 0 and land.Faces.Count:
        try:
            out.contours = list(rg.Mesh.CreateContourCurves(
                land, rg.Point3d(0, 0, step), rg.Point3d(0, 0, H), step, 0.001))
        except Exception:
            out.contours = list(rg.Mesh.CreateContourCurves(land, rg.Point3d(0, 0, step), rg.Point3d(0, 0, H), step))

    # ---- warnings: flat circles (plan), rings + beacons (landscape)
    for i, flag in enumerate(result.warnings):
        if not flag:
            continue
        x, y, z = pts[i].X, pts[i].Y, land.Vertices[i].Z
        out.circles.append(rg.Circle(rg.Plane(rg.Point3d(x, y, 0.05), rg.Vector3d.ZAxis), CIRCLE_R))
        out.rings.append(rg.Circle(rg.Plane(rg.Point3d(x, y, z + 0.05), rg.Vector3d.ZAxis), CIRCLE_R))
        out.beacons.append(rg.Line(rg.Point3d(x, y, z), rg.Point3d(x, y, z + BEACON_H)))

    # ---- walls as thin 3D surfaces, for the landscape view
    for (a, b) in segs:
        ln = rg.LineCurve(rg.Point3d(a[0], a[1], 0), rg.Point3d(b[0], b[1], 0))
        srf = rg.Surface.CreateExtrusion(ln, rg.Vector3d(0, 0, WALL_H))
        if srf:
            out.walls3d.append(srf)

    # ---- legend for the Grasshopper 'Legend' component
    for k, lab in enumerate(["calm", "", "moderate", "", "overload"]):
        val = top * k / 4.0
        out.legend_colors.append(gradient(val, top))
        out.legend_tags.append("{:.2f}  {}".format(val, lab).strip())

    out.info += "{} points, {} faces, {} cells cut by walls, {} warnings.".format(
        n, mesh.Faces.Count, open_cells, len(out.circles))
    return out

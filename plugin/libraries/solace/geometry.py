"""Small geometry helpers shared by the SOLACE steps."""
import Rhino
import Rhino.Geometry as rg
import System


def as_list(x):
    """Grasshopper may give one item, a list, or nothing."""
    if x is None:
        return []
    if isinstance(x, (list, tuple, System.Collections.IList)):
        return list(x)
    return [x]


def curves_from(x):
    """Curves from geometry, Rhino object ids or a mix."""
    out = []
    for c in as_list(x):
        if isinstance(c, System.Guid):
            obj = Rhino.RhinoDoc.ActiveDoc.Objects.FindId(c)
            c = obj.Geometry if obj is not None else None
        if c is not None and isinstance(c, rg.Curve):
            out.append(c)
    return out


def points_from(x):
    """Point3d from points, Point objects or Rhino object ids."""
    out = []
    for p in as_list(x):
        if isinstance(p, System.Guid):
            obj = Rhino.RhinoDoc.ActiveDoc.Objects.FindId(p)
            p = obj.Geometry if obj is not None else None
        if hasattr(p, "Location"):
            p = p.Location
        if p is not None:
            out.append(p)
    return out


def segments(curves):
    """Every curve as straight (x, y) -> (x, y) pieces. Curved lines are sampled at 16 points."""
    segs = []
    for c in curves:
        ok, pl = c.TryGetPolyline()
        if ok:
            pts = [(pl[k].X, pl[k].Y) for k in range(pl.Count)]
        else:
            params = c.DivideByCount(16, True)
            pts = [(c.PointAt(t).X, c.PointAt(t).Y) for t in params] if params else []
        segs.extend((pts[k], pts[k + 1]) for k in range(len(pts) - 1))
    return segs


def crosses(a, b, wall):
    """Does the straight line from a to b cross this wall (ends excluded)?"""
    (x1, y1), (x2, y2) = wall
    dx, dy = b[0] - a[0], b[1] - a[1]
    ex, ey = x2 - x1, y2 - y1
    den = dx * ey - dy * ex
    if abs(den) < 1e-12:                       # parallel: they never cross
        return False
    t = ((x1 - a[0]) * ey - (y1 - a[1]) * ex) / den   # where along our line
    s = ((x1 - a[0]) * dy - (y1 - a[1]) * dx) / den   # where along the wall
    return 1e-6 < t < 1 - 1e-6 and -1e-6 <= s <= 1 + 1e-6


def inside(curve, x, y, tol=0.001, on_edge=False):
    r = curve.Contains(rg.Point3d(x, y, 0), rg.Plane.WorldXY, tol)
    return r == rg.PointContainment.Inside or (on_edge and r == rg.PointContainment.Coincident)


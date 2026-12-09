"""Light & Sight (Ugo): the grid, visual exposure and glare.

    exposure   how much space you can see from a point: the area of a 24-ray isovist
               (Benedikt), 150 m2 or more = 1
    glare      how close bright windows are: sum of window length / (1 + distance2),
               2 or more = 1
Both are 0 to 1, where 1 means more sensory load.
"""
import math

import Rhino.Geometry as rg

from .geometry import curves_from, inside, segments

RAY_LENGTH = 30.0     # m: rays stop here if they hit nothing
AREA_MAX = 150.0      # m2 of visible area that counts as full exposure
GLARE_MAX = 2.0       # glare sum that counts as full glare


class Grid(object):
    """Points over the plan, row by row from the bottom-left: index i = v * nu + u.
    Points outside the rooms stay in the lists with value 0."""

    def __init__(self, pts, nu, nv, inside, spacing):
        self.pts, self.nu, self.nv, self.inside, self.spacing = pts, nu, nv, inside, spacing
        self.exposure, self.glare = [], []
        self.n_segments = self.n_windows = 0

    @property
    def info(self):
        return "grid {} x {} = {} pts, {} inside, {} wall segments, {} windows.".format(
            self.nu, self.nv, len(self.pts), sum(1 for b in self.inside if b), self.n_segments, self.n_windows)

    def __repr__(self):
        return "SOLACE grid {} x {} ({} points inside)".format(self.nu, self.nv, sum(1 for b in self.inside if b))

    ToString = __repr__


def make_grid(rooms, spacing):
    """A grid over the rooms, starting half a cell in so no point sits on a wall."""
    s = float(spacing) if spacing else 1.0
    bbox = rg.BoundingBox.Empty
    for c in rooms:
        bbox.Union(c.GetBoundingBox(True))
    x0, y0 = bbox.Min.X + s / 2.0, bbox.Min.Y + s / 2.0
    nu = int(math.floor((bbox.Max.X - x0) / s)) + 1
    nv = int(math.floor((bbox.Max.Y - y0) / s)) + 1
    pts, ins = [], []
    for v in range(nv):
        for u in range(nu):
            p = rg.Point3d(x0 + u * s, y0 + v * s, 0)
            pts.append(p)
            ins.append(any(inside(c, p.X, p.Y, 0.01, on_edge=True) for c in rooms))
    return Grid(pts, nu, nv, ins, s)


def ray_hit(px, py, dx, dy, segs):
    """Distance along a ray to the first wall, or None."""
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
    """Area of the polygon the rays reach from (px, py)."""
    hx, hy = [], []
    for dx, dy in directions:
        t = ray_hit(px, py, dx, dy, segs)
        if t is None or t > RAY_LENGTH:
            t = RAY_LENGTH
        hx.append(px + dx * t)
        hy.append(py + dy * t)
    area = 0.0
    for k in range(len(hx)):
        k2 = (k + 1) % len(hx)
        area += hx[k] * hy[k2] - hx[k2] * hy[k]
    return abs(area) * 0.5


def light_and_sight(rooms, walls, windows, spacing=None, rays=None):
    """Grid + exposure + glare. Returns a Grid (None if there are no rooms)."""
    rooms, walls, windows = curves_from(rooms), curves_from(walls), curves_from(windows)
    if not rooms:
        return None
    grid = make_grid(rooms, spacing)
    n_rays = int(rays) if rays else 24
    segs = segments(walls)
    directions = [(math.cos(math.radians(k * 360.0 / n_rays)), math.sin(math.radians(k * 360.0 / n_rays)))
                  for k in range(n_rays)]
    grid.exposure = [min(isovist_area(p.X, p.Y, segs, directions) / AREA_MAX, 1.0)
                     if (grid.inside[i] and segs) else 0.0 for i, p in enumerate(grid.pts)]

    wins = []
    for w in windows:
        mid = w.PointAtNormalizedLength(0.5)
        wins.append((mid.X, mid.Y, w.GetLength()))
    for i, p in enumerate(grid.pts):
        if not grid.inside[i]:
            grid.glare.append(0.0)
        else:
            g = sum(wl / (1.0 + (p.X - mx) ** 2 + (p.Y - my) ** 2) for mx, my, wl in wins)
            grid.glare.append(min(g / GLARE_MAX, 1.0))
    grid.n_segments, grid.n_windows = len(segs), len(wins)
    return grid

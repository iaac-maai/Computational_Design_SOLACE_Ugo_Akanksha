"""
SOLACE - Person B: Sound & Refuge
Paste this whole file into ONE Grasshopper Script component (Python 3, Rhino 8).
It sits between Person A's two components:

    light_sight_1_analysis  --pts, nu, nv, inside, exposure, glare-->  THIS
    THIS  --score, warnings-->  light_sight_2_visuals

INPUTS (right-click each input and set Type hint / Item access as shown):
    pts         Point3d  List   from component 1
    nu          int      Item   from component 1
    nv          int      Item   from component 1
    inside      bool     List   from component 1
    exposure    float    List   from component 1
    glare       float    List   from component 1
    rooms       Curve    List   closed curves from layer SOLACE_Rooms (for the room report)
    walls       Curve    List   curves from layer SOLACE_Walls (gaps = doors)
    noise       Point3d  List   points from layer SOLACE_Noise
    quiet       Curve    List   closed curves from layer SOLACE_Quiet
    preset      str      Item   balanced / noise_sensitive / light_sensitive / needs_refuge
                                (leave empty to use the 4 weight sliders)
    w_exposure  float    Item   weight 0-3 (default 1)
    w_glare     float    Item   weight 0-3 (default 1)
    w_noise     float    Item   weight 0-3 (default 1)
    w_escape    float    Item   weight 0-3 (default 1)
    warn_score  float    Item   warning if score >= this (default 0.50)
    warn_dist   float    Item   ... AND nearest quiet room is further than this, in m (default 6)
    csv_path    str      Item   optional, e.g. C:\\Users\\me\\Desktop\\solace.csv
    export      bool     Item   Button: writes the CSV

OUTPUTS (create these outputs on the component):
    noise_load, escape, escape_m, score, warnings, report, mean_score, info

DATA CONTRACT (same as Person A, do not change):
    index i = v * nu + u, row by row from the bottom-left
    points outside rooms stay in the list with value 0
    noise  = min(sum / 1.0, 1)        escape = min(walking metres / 20, 1)
    1 always means more sensory load
"""
import csv
import heapq
import math
import System
import Rhino.Geometry as rg
import rhinoscriptsyntax as rs

# ---------------------------------------------------------------- settings
NOISE_FALLOFF = 3.0     # metres: a source is half as loud at this distance
WALL_LOSS = 0.4         # fraction of sound that gets through each wall
NOISE_MAX = 1.0         # fixed scaling for noise
ESCAPE_MAX = 20.0       # fixed scaling for escape (metres of walking)

PRESETS = {
    #                   exposure glare noise escape
    "balanced":        (1.0, 1.0, 1.0, 1.0),
    "noise_sensitive": (0.5, 0.5, 3.0, 1.0),
    "light_sensitive": (1.5, 3.0, 0.5, 1.0),
    "needs_refuge":    (0.5, 0.5, 1.0, 3.0),
}


def num(x, default):
    return float(x) if x is not None else default


# ---------------------------------------------------------------- helpers
def as_list(x):
    if x is None:
        return []
    if not isinstance(x, (list, tuple, System.Collections.IList)):
        return [x]
    return list(x)


def curves_from(x):
    """Curves from GH geometry or Rhino object ids. Returns [(curve, name)]."""
    out_ = []
    for c in as_list(x):
        name = None
        if isinstance(c, System.Guid):
            name = rs.ObjectName(c)
            c = rs.coercecurve(c)
        if c is not None:
            out_.append((c, name))
    return out_


def points_from(x):
    out_ = []
    for p in as_list(x):
        if isinstance(p, System.Guid):
            p = rs.coerce3dpoint(p)
        if p is not None:
            out_.append((p.X, p.Y))
    return out_


def curve_pts(c):
    ok, pl = c.TryGetPolyline()
    if ok:
        return [(pl[k].X, pl[k].Y) for k in range(pl.Count)]
    params = c.DivideByCount(16, True)
    return [(c.PointAt(t).X, c.PointAt(t).Y) for t in params] if params else []


def to_segments(curves):
    segs = []
    for c, _ in curves:
        p_ = curve_pts(c)
        for k in range(len(p_) - 1):
            segs.append((p_[k], p_[k + 1]))
    return segs


def to_polygons(curves):
    polys = []
    for c, _ in curves:
        p_ = curve_pts(c)
        if len(p_) > 1 and p_[0] == p_[-1]:
            p_ = p_[:-1]
        if len(p_) >= 3:
            polys.append(p_)
    return polys


def in_polygon(x, y, poly):
    """Even-odd test: is (x, y) inside the polygon?"""
    inside_ = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            if x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside_ = not inside_
        j = i
    return inside_


def crosses(p, q, seg, tol=1e-6):
    """True if the line p->q crosses the wall segment (touching the ends does not count)."""
    (ax, ay), (bx, by) = seg
    dx, dy = q[0] - p[0], q[1] - p[1]
    ex, ey = bx - ax, by - ay
    den = dx * ey - dy * ex
    if abs(den) < 1e-12:
        return False
    wx, wy = ax - p[0], ay - p[1]
    t = (wx * ey - wy * ex) / den
    u = (wx * dy - wy * dx) / den
    return tol < t < 1 - tol and -tol <= u <= 1 + tol


def count_walls(p, q, segs):
    return sum(1 for sg in segs if crosses(p, q, sg))


# ---------------------------------------------------------------- B1: noise
def noise_map(P, ins, sources, segs):
    out_ = []
    for p, i_ in zip(P, ins):
        if not i_:
            out_.append(0.0)
            continue
        total = 0.0
        for s_ in sources:
            d = math.hypot(p[0] - s_[0], p[1] - s_[1])
            total += (WALL_LOSS ** count_walls(p, s_, segs)) / (1.0 + (d / NOISE_FALLOFF) ** 2)
        out_.append(min(total / NOISE_MAX, 1.0))
    return out_


# ---------------------------------------------------------------- B2: escape (walking)
def escape_map(P, ins, nu_, nv_, quiet_polys, segs):
    """Dijkstra over the grid: walking distance to the nearest quiet room, around walls."""
    n = len(P)
    INF = float("inf")
    dist = [INF] * n
    heap = []
    for i, (p, i_) in enumerate(zip(P, ins)):
        if i_ and any(in_polygon(p[0], p[1], q) for q in quiet_polys):
            dist[i] = 0.0
            heapq.heappush(heap, (0.0, i))
    steps = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    while heap:
        d, i = heapq.heappop(heap)
        if d > dist[i]:
            continue
        u, v = i % nu_, i // nu_
        for du, dv in steps:
            uu, vv = u + du, v + dv
            if not (0 <= uu < nu_ and 0 <= vv < nv_):
                continue
            j = vv * nu_ + uu
            if not ins[j] or count_walls(P[i], P[j], segs) > 0:
                continue
            nd = d + math.hypot(P[j][0] - P[i][0], P[j][1] - P[i][1])
            if nd < dist[j]:
                dist[j] = nd
                heapq.heappush(heap, (nd, j))
    load = []
    for m, i_ in zip(dist, ins):
        if not i_:
            load.append(0.0)
        elif m == INF:
            load.append(1.0)          # no route to a quiet room at all
        else:
            load.append(min(m / ESCAPE_MAX, 1.0))
    metres = [m if m != INF else -1.0 for m in dist]   # -1 = unreachable
    return load, metres


# ---------------------------------------------------------------- run
noise_load, escape, escape_m, score, warnings, report = [], [], [], [], [], []
mean_score = 0.0
info = ""

P = points_from(pts)        # accepts Point3d or Rhino object ids
ins = [bool(b) for b in as_list(inside)]
ex = [float(x) for x in as_list(exposure)]
gl = [float(x) for x in as_list(glare)]
n = len(P)
nu_ = int(nu) if nu else 0
nv_ = int(nv) if nv else 0

if not n or not nu_ or not nv_:
    info = "Connect pts, nu, nv, inside, exposure and glare from Person A's component 1."
elif not (len(ins) == len(ex) == len(gl) == n and nu_ * nv_ == n):
    info = "List lengths do not match the grid ({} pts, {} x {}, {} inside, {} exposure, {} glare).".format(
        n, nu_, nv_, len(ins), len(ex), len(gl))
else:
    wall_segs = to_segments(curves_from(walls))
    sources = points_from(noise)
    quiet_polys = to_polygons(curves_from(quiet))
    room_curves = curves_from(rooms)
    room_polys = to_polygons(room_curves)

    # ---- B1, B2
    noise_load = noise_map(P, ins, sources, wall_segs)
    escape, escape_m = escape_map(P, ins, nu_, nv_, quiet_polys, wall_segs)

    # ---- B3: combined score
    key = (preset or "").strip().lower()
    if key in PRESETS:
        we, wg, wn, ws = PRESETS[key]
        wlabel = key
    else:
        we, wg, wn, ws = (num(w_exposure, 1.0), num(w_glare, 1.0),
                          num(w_noise, 1.0), num(w_escape, 1.0))
        wlabel = "custom {}/{}/{}/{}".format(we, wg, wn, ws)
    wsum = (we + wg + wn + ws) or 1.0
    for i in range(n):
        if not ins[i]:
            score.append(0.0)
        else:
            sc = (we * ex[i] + wg * gl[i] + wn * noise_load[i] + ws * escape[i]) / wsum
            score.append(max(0.0, min(1.0, sc)))

    # ---- B4: warnings = high load AND far from a quiet room
    ws_ = num(warn_score, 0.50)
    wd_ = num(warn_dist, 6.0)
    warnings = [bool(ins[i] and score[i] >= ws_ and (escape_m[i] > wd_ or escape_m[i] < 0))
                for i in range(n)]

    # ---- B5: room report (worst first)
    rows = []
    for r, poly in enumerate(room_polys):
        name = room_curves[r][1] or "Room {}".format(r + 1)
        idx = [i for i in range(n) if ins[i] and in_polygon(P[i][0], P[i][1], poly)]
        if idx:
            vals = [score[i] for i in idx]
            wpct = 100.0 * sum(1 for i in idx if warnings[i]) / len(idx)
            rows.append((sum(vals) / len(vals), max(vals), wpct, name))
    rows.sort(reverse=True)
    report = ["{:<14} mean {:.2f}  max {:.2f}  warnings {:3.0f}%".format(nm[:14], mn, mx, wp)
              for mn, mx, wp, nm in rows]

    inside_scores = [score[i] for i in range(n) if ins[i]]
    mean_score = sum(inside_scores) / len(inside_scores) if inside_scores else 0.0

    # ---- B6: CSV export
    msg = ""
    if export and csv_path:
        with open(csv_path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["i", "x", "y", "inside", "exposure", "glare", "noise",
                        "escape", "escape_m", "score", "warning"])
            for i in range(n):
                w.writerow([i, round(P[i][0], 3), round(P[i][1], 3), ins[i],
                            round(ex[i], 4), round(gl[i], 4), round(noise_load[i], 4),
                            round(escape[i], 4), round(escape_m[i], 2), round(score[i], 4),
                            warnings[i]])
        msg = " CSV saved to {}.".format(csv_path)

    problems = []
    if not wall_segs:
        problems.append("no walls connected")
    if not sources:
        problems.append("no noise points connected")
    if not quiet_polys:
        problems.append("no quiet rooms connected (escape = 1 everywhere)")
    info = "Sound & Refuge ({}): mean load {:.2f}, {} warning points, {} noise sources, {} quiet rooms.{}{}".format(
        wlabel, mean_score, sum(warnings), len(sources), len(quiet_polys), msg,
        (" PROBLEM: " + "; ".join(problems)) if problems else "")

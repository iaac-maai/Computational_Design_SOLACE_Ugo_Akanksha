#! python3
"""SOLACE  B: Sound & Refuge  (Person B, Akanksha)

Takes the grid from component 1 (Light & Sight), works out two more things at
every grid point, then mixes all four into one score:

    noise    how loud is it here?
    escape   how far do I have to walk to a quiet room?
    score    exposure + glare + noise + escape, weighted
    warning  score is high AND the quiet room is far away

Inputs
    pts, nu, nv, inside,      from component 1: the grid points, the grid size,
    exposure, glare           which points are inside a room, and A's two measures
    walls        Curve  List  SOLACE_Walls (leave gaps for doors)
    noise        Point  List  SOLACE_Noise: one point at each noisy thing
    quiet        Curve  List  SOLACE_Quiet: outline of each quiet room
    rooms        Curve  List  SOLACE_Rooms: only used for the room report
    preset       str    Item  balanced / noise_sensitive / light_sensitive /
                              needs_refuge, or "sliders" to use the four weights.
                              A number works too: 0 sliders, 1 balanced,
                              2 noise_sensitive, 3 light_sensitive, 4 needs_refuge
    w_exposure, w_glare,      how much each measure counts in the score (0 to 3)
    w_noise, w_escape
    half_dist    float  Item  noise is half as loud at this distance, in m   (3)
    wall_pass    float  Item  share of noise that gets through one wall     (0.4)
    far_walk     float  Item  this many metres of walking counts as "too far" (20)
    warn_score   float  Item  warning when the score is at least this       (0.5)
    warn_dist    float  Item  ...and the quiet room is further than this, m  (6)

Outputs
    noise_load   0 to 1 per point
    escape       0 to 1 per point
    escape_m     walking metres to the nearest quiet room (-1 = no way out)
    score        0 to 1 per point
    warnings     True / False per point
    report       one line per room, worst room first
    mean_score   one number for the whole plan
    info         a short summary

Every list has one value per grid point, in component 1's order (i = v * nu + u).
Points outside the rooms keep the value 0. 1 always means more load.
"""
import heapq
import math

import Rhino.Geometry as rg
import rhinoscriptsyntax as rs

PRESETS = {
    #                    exposure  glare  noise  escape
    "balanced":         (1.0,      1.0,   1.0,   1.0),
    "noise_sensitive":  (0.5,      0.5,   3.0,   1.0),
    "light_sensitive":  (1.5,      3.0,   0.5,   1.0),
    "needs_refuge":     (0.5,      0.5,   1.0,   3.0),
}
# the same choices as numbers, for a 0-4 "who it is for" slider
PROFILES = ["sliders", "balanced", "noise_sensitive", "light_sensitive", "needs_refuge"]


def setting(value, default):
    """Use the slider if it is connected, otherwise the default."""
    return default if value is None else float(value)


HALF_DIST = setting(half_dist, 3.0)
WALL_PASS = setting(wall_pass, 0.4)
FAR_WALK = setting(far_walk, 20.0)
WARN_SCORE = setting(warn_score, 0.5)
WARN_DIST = setting(warn_dist, 6.0)


# ------------------------------------------------------------------ helpers
def corners(curve):
    """The corner points of a line or polyline, as (x, y) pairs."""
    ok, polyline = curve.TryGetPolyline()
    if not ok:  # a curved line: sample 16 points along it
        polyline = [curve.PointAt(t) for t in curve.DivideByCount(16, True)]
    return [(p.X, p.Y) for p in polyline]


def crosses(a, b, wall):
    """Does the straight line from a to b cross this wall?"""
    (x1, y1), (x2, y2) = wall
    dx, dy = b[0] - a[0], b[1] - a[1]          # direction of our line
    ex, ey = x2 - x1, y2 - y1                  # direction of the wall
    den = dx * ey - dy * ex
    if abs(den) < 1e-12:                       # parallel: they never cross
        return False
    t = ((x1 - a[0]) * ey - (y1 - a[1]) * ex) / den   # where along our line
    s = ((x1 - a[0]) * dy - (y1 - a[1]) * dx) / den   # where along the wall
    return 1e-6 < t < 1 - 1e-6 and -1e-6 <= s <= 1 + 1e-6


def walls_between(a, b):
    return sum(1 for w in wall_lines if crosses(a, b, w))


def is_in(curve, x, y):
    return curve.Contains(rg.Point3d(x, y, 0), rg.Plane.WorldXY, 0.001) == rg.PointContainment.Inside


# ------------------------------------------------------------------ 0. read the inputs
# Grasshopper sometimes hands over Rhino object ids instead of geometry.
# rs.coerce3dpoint / rs.coercecurve accept either and give back the geometry.
def xy(p):
    pt = rs.coerce3dpoint(p)
    return (pt.X, pt.Y)


points = [xy(p) for p in (pts or [])]
inside = list(inside or [])
exposure = list(exposure or [])
glare = list(glare or [])
n = len(points)

wall_lines = []
for c in walls or []:
    cs = corners(rs.coercecurve(c))
    for k in range(len(cs) - 1):
        wall_lines.append((cs[k], cs[k + 1]))
sources = [xy(p) for p in (noise or [])]
quiet_rooms = [rs.coercecurve(c) for c in (quiet or [])]
room_list = [rs.coercecurve(c) for c in (rooms or [])]

noise_load, escape, escape_m, score, warnings, report = [], [], [], [], [], []
mean_score = 0.0

if n == 0 or not nu or not nv:
    info = "Connect pts, nu, nv, inside, exposure and glare from component 1."
else:
    nu, nv = int(nu), int(nv)

    # -------------------------------------------------------------- 1. noise
    # Every source is equally loud. Loudness drops with distance (half as loud
    # at HALF_DIST), and each wall in between lets only WALL_PASS of it through.
    for i in range(n):
        if not inside[i]:
            noise_load.append(0.0)
            continue
        total = 0.0
        for s in sources:
            d = math.dist(points[i], s)
            loud = 1.0 / (1.0 + (d / HALF_DIST) ** 2)
            loud *= WALL_PASS ** walls_between(points[i], s)
            total += loud
        noise_load.append(min(total, 1.0))

    # -------------------------------------------------------------- 2. escape
    # Start at every grid point inside a quiet room (distance 0) and spread out
    # step by step to the 8 neighbouring points, never through a wall. Always
    # take the closest point next (Dijkstra), so each point gets its shortest walk.
    walk = [math.inf] * n
    queue = []
    for i in range(n):
        if inside[i] and any(is_in(q, *points[i]) for q in quiet_rooms):
            walk[i] = 0.0
            heapq.heappush(queue, (0.0, i))

    neighbours = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    while queue:
        d, i = heapq.heappop(queue)
        if d > walk[i]:
            continue                            # already reached by a shorter way
        u, v = i % nu, i // nu
        for du, dv in neighbours:
            uu, vv = u + du, v + dv
            if not (0 <= uu < nu and 0 <= vv < nv):
                continue
            j = vv * nu + uu
            if not inside[j] or walls_between(points[i], points[j]):
                continue
            step = d + math.dist(points[i], points[j])
            if step < walk[j]:
                walk[j] = step
                heapq.heappush(queue, (step, j))

    for i in range(n):
        if not inside[i]:
            escape.append(0.0)
        elif walk[i] == math.inf:
            escape.append(1.0)                  # no way out at all
        else:
            escape.append(min(walk[i] / FAR_WALK, 1.0))
        escape_m.append(-1.0 if walk[i] == math.inf else walk[i])

    # -------------------------------------------------------------- 3. score
    if isinstance(preset, (int, float)) and not isinstance(preset, bool):
        # a 0-4 slider (the Remote Control Panel can't show a dropdown)
        k = int(round(preset))
        key = PROFILES[k] if 0 <= k < len(PROFILES) else "sliders"
    else:
        key = str(preset or "sliders").strip().lower()
    if key in PRESETS:
        we, wg, wn, ws = PRESETS[key]
    else:
        we, wg, wn, ws = (setting(w_exposure, 1), setting(w_glare, 1),
                          setting(w_noise, 1), setting(w_escape, 1))
        key = "sliders"
    total_weight = (we + wg + wn + ws) or 1.0

    for i in range(n):
        if not inside[i]:
            score.append(0.0)
        else:
            mix = we * exposure[i] + wg * glare[i] + wn * noise_load[i] + ws * escape[i]
            score.append(mix / total_weight)

    # -------------------------------------------------------------- 4. warnings
    # Overloaded AND no quiet room within reach.
    for i in range(n):
        far = escape_m[i] > WARN_DIST or escape_m[i] < 0
        warnings.append(bool(inside[i] and score[i] >= WARN_SCORE and far))

    # -------------------------------------------------------------- 5. report
    rows = []
    for r, room in enumerate(room_list):
        here = [i for i in range(n) if inside[i] and is_in(room, *points[i])]
        if here:
            mean = sum(score[i] for i in here) / len(here)
            worst = max(score[i] for i in here)
            warn = 100.0 * sum(warnings[i] for i in here) / len(here)
            rows.append((mean, worst, warn, "Room {}".format(r + 1)))
    rows.sort(reverse=True)
    report = ["{}: mean {:.2f}, max {:.2f}, warnings {:.0f}%".format(name, m, w, p)
              for m, w, p, name in rows]

    in_rooms = [score[i] for i in range(n) if inside[i]]
    mean_score = sum(in_rooms) / len(in_rooms) if in_rooms else 0.0

    info = "{}: mean load {:.2f}, {} warning points, {} noise sources, {} quiet rooms.".format(
        key, mean_score, sum(warnings), len(sources), len(quiet_rooms))
    if not quiet_rooms:
        info += " No quiet rooms: escape is 1 everywhere."

print(info)

"""Sound & Refuge (Akanksha): noise, the walk to a quiet room, the score and warnings.

    noise     every source is equally loud; half as loud at half_dist m,
              and each wall in between lets only wall_pass of it through
    escape    the shortest walk to a quiet room, around walls; far_walk m or more = 1
    score     exposure, glare, noise and escape, weighted by who the space is for
    warning   the score is at least warn_score AND the quiet room is further than warn_dist m
All values are 0 to 1, where 1 means more sensory load.
"""
import heapq
import math

from .geometry import crosses, curves_from, inside, points_from, segments

PRESETS = {
    #                    exposure  glare  noise  escape
    "balanced":         (1.0,      1.0,   1.0,   1.0),
    "noise_sensitive":  (0.5,      0.5,   3.0,   1.0),
    "light_sensitive":  (1.5,      3.0,   0.5,   1.0),
    "needs_refuge":     (0.5,      0.5,   1.0,   3.0),
}
# the same choices as numbers, for a 0-4 "who it is for" slider
PROFILES = ["sliders", "balanced", "noise_sensitive", "light_sensitive", "needs_refuge"]

DEFAULTS = {"half_dist": 3.0, "wall_pass": 0.4, "far_walk": 20.0, "warn_score": 0.5, "warn_dist": 6.0,
            "w_exposure": 1.0, "w_glare": 1.0, "w_noise": 1.0, "w_escape": 1.0}


class Result(object):
    """Everything SOLACE knows about one plan: the grid and one value per grid point."""

    def __init__(self, grid):
        self.grid = grid
        self.noise_load, self.escape, self.escape_m = [], [], []
        self.score, self.warnings, self.report = [], [], []
        self.room_means = {}                    # room index -> mean score
        self.mean_score = 0.0
        self.profile = "balanced"
        self.n_sources = self.n_quiet = 0

    @property
    def n_warnings(self):
        return sum(1 for w in self.warnings if w)

    @property
    def info(self):
        s = "{}: mean load {:.2f}, {} warning points, {} noise sources, {} quiet rooms.".format(
            self.profile, self.mean_score, self.n_warnings, self.n_sources, self.n_quiet)
        if not self.n_quiet:
            s += " No quiet rooms: escape is 1 everywhere."
        return s

    def __repr__(self):
        return "SOLACE result ({}: mean {:.2f}, {} warnings)".format(self.profile, self.mean_score, self.n_warnings)

    ToString = __repr__


def profile_weights(who, settings):
    """who: a preset name, or a number 0-4 (0 = use the four weight settings)."""
    if isinstance(who, (int, float)) and not isinstance(who, bool):
        k = int(round(who))
        key = PROFILES[k] if 0 <= k < len(PROFILES) else "sliders"
    else:
        key = str(who or "sliders").strip().lower().replace(" ", "_")
    if key in PRESETS:
        return key, PRESETS[key]
    return "sliders", tuple(settings[k] for k in ("w_exposure", "w_glare", "w_noise", "w_escape"))


def sound_and_refuge(grid, walls, noise, quiet, rooms=None, who="balanced", **settings):
    """Noise, escape, score, warnings and the room report for a Grid. Returns a Result."""
    if grid is None:
        return None
    cfg = dict(DEFAULTS)
    cfg.update({k: float(v) for k, v in settings.items() if v is not None and k in DEFAULTS})

    points = [(p.X, p.Y) for p in grid.pts]
    ins, exposure, glare = grid.inside, grid.exposure, grid.glare
    nu, nv, n = grid.nu, grid.nv, len(points)
    wall_lines = segments(curves_from(walls))
    sources = [(p.X, p.Y) for p in points_from(noise)]
    quiet_rooms = curves_from(quiet)
    room_list = curves_from(rooms)

    def walls_between(a, b):
        return sum(1 for w in wall_lines if crosses(a, b, w))

    res = Result(grid)
    res.n_sources, res.n_quiet = len(sources), len(quiet_rooms)

    # ---- 1. noise
    for i in range(n):
        if not ins[i]:
            res.noise_load.append(0.0)
            continue
        total = 0.0
        for s in sources:
            loud = 1.0 / (1.0 + (math.dist(points[i], s) / cfg["half_dist"]) ** 2)
            total += loud * cfg["wall_pass"] ** walls_between(points[i], s)
        res.noise_load.append(min(total, 1.0))

    # ---- 2. escape: Dijkstra from every point inside a quiet room, 8 neighbours, never through a wall
    walk = [math.inf] * n
    queue = []
    for i in range(n):
        if ins[i] and any(inside(q, *points[i]) for q in quiet_rooms):
            walk[i] = 0.0
            heapq.heappush(queue, (0.0, i))
    neighbours = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    while queue:
        d, i = heapq.heappop(queue)
        if d > walk[i]:
            continue
        u, v = i % nu, i // nu
        for du, dv in neighbours:
            uu, vv = u + du, v + dv
            if not (0 <= uu < nu and 0 <= vv < nv):
                continue
            j = vv * nu + uu
            if not ins[j] or walls_between(points[i], points[j]):
                continue
            step = d + math.dist(points[i], points[j])
            if step < walk[j]:
                walk[j] = step
                heapq.heappush(queue, (step, j))
    for i in range(n):
        if not ins[i]:
            res.escape.append(0.0)
        elif walk[i] == math.inf:
            res.escape.append(1.0)                  # no way out at all
        else:
            res.escape.append(min(walk[i] / cfg["far_walk"], 1.0))
        res.escape_m.append(-1.0 if walk[i] == math.inf else walk[i])

    # ---- 3. score
    res.profile, (we, wg, wn, ws) = profile_weights(who, cfg)
    total_weight = (we + wg + wn + ws) or 1.0
    for i in range(n):
        if not ins[i]:
            res.score.append(0.0)
        else:
            mix = we * exposure[i] + wg * glare[i] + wn * res.noise_load[i] + ws * res.escape[i]
            res.score.append(mix / total_weight)

    # ---- 4. warnings: overloaded AND no quiet room within reach
    for i in range(n):
        far = res.escape_m[i] > cfg["warn_dist"] or res.escape_m[i] < 0
        res.warnings.append(bool(ins[i] and res.score[i] >= cfg["warn_score"] and far))

    # ---- 5. room report, worst room first
    rows = []
    for r, room in enumerate(room_list):
        here = [i for i in range(n) if ins[i] and inside(room, *points[i])]
        if here:
            mean = sum(res.score[i] for i in here) / len(here)
            worst = max(res.score[i] for i in here)
            warn = 100.0 * sum(res.warnings[i] for i in here) / len(here)
            rows.append((mean, worst, warn, "Room {}".format(r + 1), r))
    rows.sort(reverse=True)
    res.report = ["{}: mean {:.2f}, max {:.2f}, warnings {:.0f}%".format(name, m, w, p) for m, w, p, name, _ in rows]
    res.room_means = {r: m for m, _, _, _, r in rows}

    in_rooms = [res.score[i] for i in range(n) if ins[i]]
    res.mean_score = sum(in_rooms) / len(in_rooms) if in_rooms else 0.0
    return res

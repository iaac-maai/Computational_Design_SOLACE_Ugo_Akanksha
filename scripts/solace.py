#! python3
"""SOLACE button: one click from a drawn plan to a sensory map, no Grasshopper needed.

Run it with the SOLACE alias (set up by install_solace.py), a toolbar button, or
    _-RunPythonScript "path\\to\\SOLACE_repo\\scripts\\solace.py"

It opens the SOLACE window and makes the five SOLACE layers if they are missing.
1. Draw your plan on the SOLACE_ layers (the window says what it found).
2. Pick who the space is for, what to show, flat map or 3D landscape, and press Run.
   It runs the same three scripts as SOLACE.gh and draws on the "SOLACE results" layer:
       Map           the coloured sensory map on the floor
       Warnings      violet circles where it is busy and far from quiet
       Room scores   a dot in each room with its mean load
       3D landscape  the same map raised as a landscape, with walls
   The window shows the mean load, the warning count and every room, worst first.
3. Change the plan and press Run again; the old result is replaced. After the first run,
   changing a dropdown redraws straight away. "Live sliders..." opens SolacePanel.
"""
import os
import sys

import Rhino
import scriptcontext as sc
import System.Drawing as SD

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
SRCS = os.path.normpath(os.path.join(HERE, "..", "srcs"))

PLAN_LAYERS = [("SOLACE_Rooms", (150, 150, 150)), ("SOLACE_Walls", (0, 0, 0)),
               ("SOLACE_Windows", (55, 138, 221)), ("SOLACE_Noise", (216, 90, 48)),
               ("SOLACE_Quiet", (29, 158, 117))]
RESULTS = "SOLACE results"
SUB = {"map": ("Map", (200, 200, 210), True), "warn": ("Warnings", (81, 87, 214), True),
       "rooms": ("Room scores", (52, 55, 72), True), "land": ("3D landscape", (180, 180, 190), False)}
PROFILES = [("Balanced", "balanced"), ("NoiseSensitive", "noise_sensitive"),
            ("LightSensitive", "light_sensitive"), ("NeedsRefuge", "needs_refuge")]
SHOWS = ["Score", "Exposure", "Glare", "Noise", "Escape"]
VIEWS = ["Map", "Landscape"]


# ------------------------------------------------------------------ layers
def layer_index(doc, path, rgb, parent=None, visible=True):
    idx = doc.Layers.FindByFullPath(path, -1)
    if idx >= 0:
        return idx
    lay = Rhino.DocObjects.Layer()
    lay.Name = path.split("::")[-1]
    lay.Color = SD.Color.FromArgb(*rgb)
    lay.IsVisible = visible
    if parent is not None:
        lay.ParentLayerId = doc.Layers[parent].Id
    return doc.Layers.Add(lay)


def objects_on(doc, name):
    idx = doc.Layers.FindByFullPath(name, -1)
    if idx < 0:
        return []
    return [o for o in doc.Objects.FindByLayer(doc.Layers[idx]) or [] if not o.IsDeleted]


def read_plan(doc):
    def crv(n):
        return [o.Geometry for o in objects_on(doc, n) if isinstance(o.Geometry, Rhino.Geometry.Curve)]
    noise = [o.Geometry.Location for o in objects_on(doc, "SOLACE_Noise")
             if isinstance(o.Geometry, Rhino.Geometry.Point)]
    return crv("SOLACE_Rooms"), crv("SOLACE_Walls"), crv("SOLACE_Windows"), noise, crv("SOLACE_Quiet")


# ------------------------------------------------------------------ run the three SOLACE scripts
def run(script, inputs):
    """Run one of the SOLACE component scripts with these inputs; return its variables."""
    path = os.path.join(SRCS, script)
    with open(path, encoding="utf-8") as f:
        code = compile(f.read(), path, "exec")
    ns = {"__name__": "solace_" + script.split(".")[0], "__file__": path}
    ns.update(inputs)
    exec(code, ns)
    return ns


def analyse(rooms, walls, windows, noise, quiet, profile, show):
    a = run("light_sight_1_analysis.py", {"rooms": rooms, "walls": walls, "windows": windows,
                                          "spacing": 0.5, "rays": 24})
    grid = {k: a[k] for k in ("pts", "nu", "nv", "inside", "exposure", "glare")}
    b_in = dict(grid, walls=walls, noise=noise, quiet=quiet, rooms=rooms, preset=profile)
    for k in ("w_exposure", "w_glare", "w_noise", "w_escape", "half_dist", "wall_pass", "far_walk",
              "warn_score", "warn_dist"):
        b_in[k] = None                                 # None = the script's default
    b = run("sound_refuge.py", b_in)
    v = run("light_sight_2_visuals.py", dict(grid, score=b["score"], warnings=b["warnings"], walls=walls,
                                             noise_load=b["noise_load"], escape=b["escape"], show=show,
                                             vmax=0.7, height=4.0, contour=0.25))
    return a, b, v


# ------------------------------------------------------------------ draw the result
def clear(doc, idx):
    for o in doc.Objects.FindByLayer(doc.Layers[idx]) or []:
        doc.Objects.Delete(o, True)


def attrs(idx, rgb=None):
    at = Rhino.DocObjects.ObjectAttributes()
    at.LayerIndex = idx
    if rgb:
        at.ColorSource = Rhino.DocObjects.ObjectColorSource.ColorFromObject
        at.ObjectColor = SD.Color.FromArgb(*rgb)
    return at


def room_dots(doc, idx, rooms, report):
    """A text dot in each room: 'Room 3 · 0.41'. report lines look like 'Room 3: mean 0.41, ...'."""
    means = {}
    for line in report:
        try:
            name, rest = line.split(":", 1)
            means[int(name.split()[-1]) - 1] = float(rest.split("mean")[1].split(",")[0])
        except Exception:
            pass
    for r, c in enumerate(rooms):
        if r not in means:
            continue
        amp = Rhino.Geometry.AreaMassProperties.Compute(c)
        if amp is None:
            continue
        dot = Rhino.Geometry.TextDot("Room {}  {:.2f}".format(r + 1, means[r]), amp.Centroid)
        doc.Objects.AddTextDot(dot, attrs(idx))


def draw(doc, rooms, b, v, view):
    top = layer_index(doc, RESULTS, (98, 104, 222))
    L = {k: layer_index(doc, RESULTS + "::" + n, rgb, top, vis) for k, (n, rgb, vis) in SUB.items()}
    for idx in L.values():
        clear(doc, idx)
    if v.get("mesh") is not None:
        doc.Objects.AddMesh(v["mesh"], attrs(L["map"]))
    for c in v.get("circles", []):
        doc.Objects.AddCircle(c, attrs(L["warn"], (81, 87, 214)))
    room_dots(doc, L["rooms"], rooms, b.get("report", []))
    if v.get("landscape") is not None:
        doc.Objects.AddMesh(v["landscape"], attrs(L["land"]))
    for c in v.get("rings", []):
        doc.Objects.AddCircle(c, attrs(L["land"], (81, 87, 214)))
    for ln in v.get("beacons", []):
        doc.Objects.AddLine(ln, attrs(L["land"], (81, 87, 214)))
    for c in v.get("contours", []):
        doc.Objects.AddCurve(c, attrs(L["land"], (255, 255, 255)))
    for s in v.get("walls3d", []):
        doc.Objects.AddSurface(s, attrs(L["land"], (235, 235, 240)))
    # Map view: the flat map and circles. Landscape view: the 3D landscape instead.
    flat = view == "Map"
    for k, on in (("map", flat), ("warn", flat), ("rooms", True), ("land", not flat)):
        lay = doc.Layers[L[k]]
        lay.IsVisible = on
        lay.SetPersistentVisibility(on)
        doc.Layers.Modify(lay, L[k], True)


def shade(doc):
    """The map's colours only show in a shaded view: switch wireframe views to Shaded."""
    shaded = Rhino.Display.DisplayModeDescription.FindByName("Shaded")
    for view in doc.Views:
        vp = view.ActiveViewport
        if shaded and vp.DisplayMode and vp.DisplayMode.EnglishName == "Wireframe":
            vp.DisplayMode = shaded


# ------------------------------------------------------------------ one run
WHO_LABELS = ["Balanced", "Noise sensitive", "Light sensitive", "Needs refuge"]
SHOW_LABELS = ["Sensory load", "Visual exposure", "Glare", "Noise", "Walk to a quiet room"]
VIEW_LABELS = ["Flat map", "3D landscape"]


def ensure_plan_layers(doc):
    made = [n for n, rgb in PLAN_LAYERS if doc.Layers.FindByFullPath(n, -1) < 0]
    for n, rgb in PLAN_LAYERS:
        layer_index(doc, n, rgb)
    return made


def plan_text(doc):
    rooms, walls, windows, noise, quiet = read_plan(doc)
    if not rooms or not walls:
        return "No plan yet. Draw on the SOLACE_ layers: room outlines on SOLACE_Rooms, " \
               "wall lines on SOLACE_Walls, then windows, noise points and quiet rooms."
    return "Plan: {} rooms, {} walls, {} windows, {} noise sources, {} quiet rooms".format(
        len(rooms), len(walls), len(windows), len(noise), len(quiet))


def solace_run(state):
    """Analyse the plan on the SOLACE layers and draw the result. Returns (results or None, summary, room lines)."""
    doc = Rhino.RhinoDoc.ActiveDoc
    made = ensure_plan_layers(doc)
    rooms, walls, windows, noise, quiet = read_plan(doc)
    if not rooms or not walls:
        msg = ("SOLACE: I made the five SOLACE layers. " if made else "SOLACE: ") + \
              "Draw your plan on them (closed room outlines on SOLACE_Rooms, wall lines on SOLACE_Walls, " \
              "windows, noise points and quiet rooms), then run SOLACE again."
        return None, msg, []

    a, b, v = analyse(rooms, walls, windows, noise, quiet, PROFILES[state["who"]][1], state["show"])
    rec = doc.BeginUndoRecord("SOLACE")
    try:
        draw(doc, rooms, b, v, VIEWS[state["view"]])
    finally:
        doc.EndUndoRecord(rec)
    shade(doc)
    doc.Views.Redraw()

    warn = sum(1 for w in b["warnings"] if w)
    worst = b["report"][0].split(",")[0] if b.get("report") else ""
    msg = "SOLACE ({}): mean load {:.2f}, {} warning spots{}. {} noise sources, {} quiet rooms. " \
          "Results are on the '{}' layer.".format(
              WHO_LABELS[state["who"]], b["mean_score"], warn,
              (", worst: " + worst.replace(": mean", " (mean") + ")") if worst else "",
              len(noise), len(quiet), RESULTS)
    if not quiet:
        msg += " No quiet rooms drawn: every point counts as far from quiet."
    return b, msg, list(b.get("report", []))


# ------------------------------------------------------------------ the window
def make_window():
    """The SOLACE window. Returns (form, run_now) so tests can press Run without showing it."""
    import Eto.Drawing as ed
    import Eto.Forms as ef

    state = sc.sticky.setdefault("solace_button", {"who": 0, "show": 0, "view": 0})
    doc = Rhino.RhinoDoc.ActiveDoc
    ensure_plan_layers(doc)

    def label(text, bold=False, width=None):
        lb = ef.Label()
        lb.Text = text
        lb.Wrap = ef.WrapMode.Word
        if bold:
            lb.Font = ed.Font(ed.SystemFont.Bold, 11)
        if width:
            lb.Width = width
        return lb

    def dropdown(items, idx):
        d = ef.DropDown()
        for s in items:
            d.Items.Add(s)
        d.SelectedIndex = idx if 0 <= idx < len(items) else 0
        return d

    who = dropdown(WHO_LABELS, state["who"])
    show = dropdown(SHOW_LABELS, state["show"])
    view = dropdown(VIEW_LABELS, state["view"])
    plan = label(plan_text(doc), width=330)
    result = label("Press Run to draw the sensory map on your plan.", width=330)
    run_btn = ef.Button()
    run_btn.Text = "Run"
    live_btn = ef.Button()
    live_btn.Text = "Live sliders..."
    ran = {"yes": False}

    def run_now(sender=None, e=None):
        state.update(who=who.SelectedIndex, show=show.SelectedIndex, view=view.SelectedIndex)
        result.Text = "Working..."
        b, msg, rows = solace_run(state)
        print(msg)
        plan.Text = plan_text(Rhino.RhinoDoc.ActiveDoc)
        if b is None:
            result.Text = msg.replace("SOLACE: ", "")
            return None
        ran["yes"] = True
        warn = sum(1 for w in b["warnings"] if w)
        lines = ["Mean load {:.2f}   ·   {} warning spots".format(b["mean_score"], warn), ""]
        lines += ["Worst rooms first:"] + ["  " + r for r in rows]
        lines += ["", "Violet circles: busy and far from a quiet room.",
                  "Change the plan and press Run again to compare."]
        result.Text = "\n".join(lines)
        return b

    def changed(sender, e):
        if ran["yes"]:                    # once there is a map, changing a dropdown redraws it
            run_now()

    def live(sender, e):
        Rhino.RhinoApp.RunScript('_-RunPythonScript "{}"'.format(os.path.join(HERE, "solace_panel.py")), False)

    run_btn.Click += run_now
    live_btn.Click += live
    for d in (who, show, view):
        d.SelectedIndexChanged += changed

    layout = ef.DynamicLayout()
    layout.Spacing = ed.Size(8, 8)
    layout.AddRow(label("SOLACE  ·  sensory map of a floor plan", bold=True))
    layout.AddRow(plan)
    for text, ctl in (("Who is it for?", who), ("Show", show), ("View", view)):
        layout.AddRow(label(text, width=110), ctl)
    layout.AddRow(live_btn, run_btn)
    layout.AddRow(result)

    f = ef.Form()
    f.Title = "SOLACE"
    f.Padding = ed.Padding(14)
    f.Resizable = True
    f.Content = layout
    f.DefaultButton = run_btn
    return f, run_now


def open_window():
    old = sc.sticky.get("solace_window")
    if old is not None:
        try:
            if old.Visible:
                old.BringToFront()
                return old
        except Exception:
            pass
    f, _ = make_window()
    f.Owner = Rhino.UI.RhinoEtoApp.MainWindow
    f.Show()
    sc.sticky["solace_window"] = f
    return f


# ------------------------------------------------------------------ the command
def main(interactive=True, who=None, show=0, view=0):
    """interactive: open the SOLACE window. Otherwise run once with these settings (used by tests)."""
    if interactive:
        open_window()
        return None
    state = sc.sticky.setdefault("solace_button", {"who": 0, "show": 0, "view": 0})
    if who is not None:
        state.update(who=who, show=show, view=view)
    b, msg, _ = solace_run(state)
    print(msg)
    return b


if not globals().get("SOLACE_NO_AUTORUN"):     # tests import this file without running it
    main()

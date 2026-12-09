"""The SOLACE command: a small window that analyses the plan on the SOLACE_ layers
and draws the result in Rhino, on the "SOLACE results" layer:
    Map           the coloured sensory map on the floor
    Warnings      violet circles where it is busy and far from a quiet room
    Room scores   a dot in each room with its mean load
    3D landscape  the same map raised as a landscape, with walls
"""
import Rhino
import scriptcontext as sc
import System.Drawing as SD

from . import light, sound, visuals
from .plan import read_plan

RESULTS = "SOLACE results"
SUB = {"map": ("Map", (200, 200, 210), True), "warn": ("Warnings", (81, 87, 214), True),
       "rooms": ("Room scores", (52, 55, 72), True), "land": ("3D landscape", (180, 180, 190), False)}
WHO = [("Balanced", "balanced"), ("Noise sensitive", "noise_sensitive"),
       ("Light sensitive", "light_sensitive"), ("Needs refuge", "needs_refuge")]
SHOW_LABELS = ["Sensory load", "Visual exposure", "Glare", "Noise", "Walk to a quiet room"]
VIEW_LABELS = ["Flat map", "3D landscape"]
SPACING, RAYS = 0.5, 24


# ------------------------------------------------------------------ drawing
def _layer(doc, path, rgb, parent=None, visible=True):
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


def _attrs(idx, rgb=None):
    at = Rhino.DocObjects.ObjectAttributes()
    at.LayerIndex = idx
    if rgb:
        at.ColorSource = Rhino.DocObjects.ObjectColorSource.ColorFromObject
        at.ObjectColor = SD.Color.FromArgb(*rgb)
    return at


def draw(doc, plan, result, vis, flat=True):
    """Replace whatever is on the SOLACE results layers with this result."""
    top = _layer(doc, RESULTS, (98, 104, 222))
    L = {k: _layer(doc, RESULTS + "::" + n, rgb, top, v) for k, (n, rgb, v) in SUB.items()}
    for idx in L.values():
        for o in doc.Objects.FindByLayer(doc.Layers[idx]) or []:
            doc.Objects.Delete(o, True)
    if vis.mesh is not None:
        doc.Objects.AddMesh(vis.mesh, _attrs(L["map"]))
    for c in vis.circles:
        doc.Objects.AddCircle(c, _attrs(L["warn"], (81, 87, 214)))
    for r, c in enumerate(plan.rooms):
        amp = Rhino.Geometry.AreaMassProperties.Compute(c) if r in result.room_means else None
        if amp is not None:
            dot = Rhino.Geometry.TextDot("Room {}  {:.2f}".format(r + 1, result.room_means[r]), amp.Centroid)
            doc.Objects.AddTextDot(dot, _attrs(L["rooms"]))
    if vis.landscape is not None:
        doc.Objects.AddMesh(vis.landscape, _attrs(L["land"]))
    for c in vis.rings:
        doc.Objects.AddCircle(c, _attrs(L["land"], (81, 87, 214)))
    for ln in vis.beacons:
        doc.Objects.AddLine(ln, _attrs(L["land"], (81, 87, 214)))
    for c in vis.contours:
        doc.Objects.AddCurve(c, _attrs(L["land"], (255, 255, 255)))
    for s in vis.walls3d:
        doc.Objects.AddSurface(s, _attrs(L["land"], (235, 235, 240)))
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
def run(who=0, show=0, flat=True, doc=None):
    """Analyse the plan on the SOLACE layers and draw it. who: index into WHO.
    Returns (Result or None, one-line summary)."""
    doc = doc or Rhino.RhinoDoc.ActiveDoc
    plan = read_plan(doc)
    if not plan.ready:
        msg = ("SOLACE: I made the five SOLACE layers. " if plan.made else "SOLACE: ") + \
              "Draw your plan on them (closed room outlines on SOLACE_Rooms, wall lines on SOLACE_Walls, " \
              "windows, noise points and quiet rooms), then run SOLACE again."
        return None, msg
    grid = light.light_and_sight(plan.rooms, plan.walls, plan.windows, SPACING, RAYS)
    result = sound.sound_and_refuge(grid, plan.walls, plan.noise, plan.quiet, plan.rooms, WHO[who][1])
    vis = visuals.make_visuals(result, plan.walls, show)
    rec = doc.BeginUndoRecord("SOLACE")
    try:
        draw(doc, plan, result, vis, flat)
    finally:
        doc.EndUndoRecord(rec)
    shade(doc)
    doc.Views.Redraw()
    worst = result.report[0].split(",")[0] if result.report else ""
    msg = "SOLACE ({}): mean load {:.2f}, {} warning spots{}. {} noise sources, {} quiet rooms. " \
          "Results are on the '{}' layer.".format(
              WHO[who][0], result.mean_score, result.n_warnings,
              (", worst: " + worst.replace(": mean", " (mean") + ")") if worst else "",
              len(plan.noise), len(plan.quiet), RESULTS)
    if not plan.quiet:
        msg += " No quiet rooms drawn: every point counts as far from quiet."
    return result, msg


# ------------------------------------------------------------------ the window
def make_window():
    """The SOLACE window. Returns (form, run_now) so tests can press Run without showing it."""
    import Eto.Drawing as ed
    import Eto.Forms as ef

    state = sc.sticky.setdefault("solace_window_state", {"who": 0, "show": 0, "view": 0})
    plan = read_plan()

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

    who = dropdown([w[0] for w in WHO], state["who"])
    show = dropdown(SHOW_LABELS, state["show"])
    view = dropdown(VIEW_LABELS, state["view"])
    plan_lb = label("Plan: " + plan.info if plan.ready else plan.info, width=330)
    result_lb = label("Press Run to draw the sensory map on your plan.", width=330)
    run_btn = ef.Button()
    run_btn.Text = "Run"
    live_btn = ef.Button()
    live_btn.Text = "Live sliders..."
    ran = {"yes": False}

    def run_now(sender=None, e=None):
        state.update(who=who.SelectedIndex, show=show.SelectedIndex, view=view.SelectedIndex)
        result_lb.Text = "Working..."
        result, msg = run(state["who"], state["show"], state["view"] == 0)
        print(msg)
        p = read_plan()
        plan_lb.Text = "Plan: " + p.info if p.ready else p.info
        if result is None:
            result_lb.Text = msg.replace("SOLACE: ", "")
            return None
        ran["yes"] = True
        lines = ["Mean load {:.2f}   \u00b7   {} warning spots".format(result.mean_score, result.n_warnings), "",
                 "Worst rooms first:"] + ["  " + r for r in result.report]
        lines += ["", "Violet circles: busy and far from a quiet room.",
                  "Change the plan and press Run again to compare."]
        result_lb.Text = "\n".join(lines)
        return result

    def changed(sender, e):
        if ran["yes"]:                    # once there is a map, changing a dropdown redraws it
            run_now()

    def live(sender, e):
        Rhino.RhinoApp.RunScript("_SolacePanel", False)

    run_btn.Click += run_now
    live_btn.Click += live
    for d in (who, show, view):
        d.SelectedIndexChanged += changed

    layout = ef.DynamicLayout()
    layout.Spacing = ed.Size(8, 8)
    layout.AddRow(label("SOLACE  \u00b7  sensory map of a floor plan", bold=True))
    layout.AddRow(plan_lb)
    for text, ctl in (("Who is it for?", who), ("Show", show), ("View", view)):
        layout.AddRow(label(text, width=110), ctl)
    layout.AddRow(live_btn, run_btn)
    layout.AddRow(result_lb)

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


# ------------------------------------------------------------------ live sliders (Grasshopper)
def open_panel():
    """Open SOLACE.gh hidden, with its sliders in the Remote Control Panel."""
    import os
    import System
    gh = Rhino.RhinoApp.GetPlugInObject("Grasshopper")
    if gh is None:
        print("SOLACE: Grasshopper isn't available.")
        return False
    gh.LoadEditor()
    import Grasshopper as G
    path = _example_gh()
    if path is None:
        print("SOLACE: couldn't find SOLACE.gh next to the plugin.")
        return False
    already = None
    for d in G.Instances.DocumentServer:
        if d.FilePath and os.path.normcase(os.path.normpath(d.FilePath)) == os.path.normcase(path):
            already = d
    if already is None:
        if not gh.OpenDocument(path):
            print("SOLACE: couldn't open " + path)
            return False
    elif G.Instances.ActiveCanvas is not None:
        G.Instances.ActiveCanvas.Document = already
    gh.HideEditor()
    t = System.Type.GetType("Grasshopper.GUI.RemotePanel.RemoteControlPanel, Grasshopper")
    if t is not None:
        Rhino.UI.Panels.OpenPanel(t.GUID)
    print("SOLACE: settings are in the Remote Control Panel. Edit the plan on the SOLACE layers "
          "and the map updates. Type Grasshopper to see the canvas.")
    return True


def _example_gh():
    """SOLACE.gh: shipped in the plugin's shared folder."""
    import os
    for pid_name in ("SOLACE",):
        try:
            pid = Rhino.PlugIns.PlugIn.IdFromName(pid_name)
            base = Rhino.PlugIns.PlugIn.PathFromId(pid)
            if base:
                p = os.path.join(os.path.dirname(base), "shared", "SOLACE.gh")
                if os.path.exists(p):
                    return p
        except Exception:
            pass
    return None

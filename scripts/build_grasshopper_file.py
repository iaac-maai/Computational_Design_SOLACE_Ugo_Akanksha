#! python3
"""
SOLACE - builds the complete Grasshopper definition automatically.

Run in Rhino 8 on an EMPTY file:  type ScriptEditor, open this file, press Run.
(or from a terminal:  Rhino.exe /runscript="_-RunPythonScript path\\to\\build_grasshopper_file.py")

It will
  1. draw the original and the improved test plans (scripts/build_test_plan.py, build_improved_plan.py)
  2. lay out ONE simple definition, left to right, the way you would by hand:
        5 geometry params (set to the original plan's curves and points)
        -> 1 Light & Sight -> B Sound & Refuge -> 2 Visuals -> previews
     each script with its own sliders next to it
  3. run the definition and write a check report to gh/build_report.txt
  4. save gh/SOLACE.gh and gh/SOLACE_test_plans.3dm

The plan is read from the SOLACE_ layers by name: draw on them and the file updates.

The script components contain the code from srcs/ at build time. After changing a
file in srcs/, either run this builder again or paste the file into the component.
"""
import os
import traceback

import System
import System.Drawing as SD
import Rhino
import scriptcontext as sc

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRCS = os.path.join(REPO, "srcs")
OUT_GH = os.path.join(REPO, "gh", "SOLACE.gh")
OUT_3DM = os.path.join(REPO, "gh", "SOLACE_test_plans.3dm")
REPORT = os.path.join(REPO, "gh", "build_report.txt")

log = []
DIAG = False   # True: extra diagnostics in the report


def note(msg):
    log.append(msg)
    print(msg)


# --------------------------------------------------------------------------- Rhino plans
def build_plans():
    if Rhino.RhinoDoc.ActiveDoc.Objects.Count > 0:
        note("Rhino file is not empty: test plans NOT redrawn (using what is there).")
        return
    for name in ("build_test_plan.py", "build_improved_plan.py"):
        path = os.path.join(REPO, "scripts", name)
        with open(path, encoding="utf-8") as f:
            exec(compile(f.read(), path, "exec"), {"__name__": "__main__"})
        note("ran " + name)


# --------------------------------------------------------------------------- Grasshopper helpers
gh_plugin = Rhino.RhinoApp.GetPlugInObject("Grasshopper")
gh_plugin.LoadEditor()

import Grasshopper as G                                   # noqa: E402
from Grasshopper.Kernel import GH_ParameterSide, GH_ParamAccess, GH_RuntimeMessageLevel  # noqa: E402
from Grasshopper.Kernel.Special import (GH_NumberSlider, GH_ValueList, GH_ValueListItem,  # noqa: E402
                                        GH_Panel, GH_ColourSwatch, GH_Group)
import RhinoCodePluginGH.Components as RC                 # noqa: E402

doc = G.Kernel.GH_Document()
SERVER = G.Instances.ComponentServer


def add(obj, x, y, nick=None):
    if nick:
        obj.NickName = nick
    obj.CreateAttributes()
    obj.Attributes.Pivot = SD.PointF(float(x), float(y))
    doc.AddObject(obj, False)
    obj.Attributes.ExpireLayout()
    obj.Attributes.PerformLayout()
    return obj


def from_server(name):
    return SERVER.FindObjectByName(name, True, True).CreateInstance()


SINGLE_OUTPUTS = {"nu", "nv", "info", "mean_score", "mesh", "landscape"}


def script(title, src_file, inputs, outputs, x, y):
    """inputs: list of (name, 'list'|'item'); outputs: list of names."""
    with open(os.path.join(SRCS, src_file), encoding="utf-8") as f:
        src = f.read()
    comp = RC.Python3Component.Create(title, src, None, True)
    comp.NickName = title
    comp.UsingStandardOutputParam = True          # the 'out' output (errors, prints)
    comp.MarshInputs = True                       # Grasshopper <-> Python list conversion:
    comp.MarshOutputs = True                      # Python lists <-> Grasshopper lists
    comp.MarshGuids = False                       # pass geometry itself, not Rhino object ids
    for i, (name, acc) in enumerate(inputs):
        p = comp.CreateParameter(GH_ParameterSide.Input, i)
        p.NickName = name
        p.Name = name
        try:
            p.VariableName = name
        except Exception:
            pass
        p.Access = GH_ParamAccess.list if acc == "list" else GH_ParamAccess.item
        p.Optional = True
        comp.Params.RegisterInputParam(p, i)
    first_out = comp.Params.Output.Count           # after 'out'
    for k, name in enumerate(outputs):
        idx = first_out + k
        p = comp.CreateParameter(GH_ParameterSide.Output, idx)
        p.NickName = name
        p.Name = name
        try:
            p.VariableName = name
        except Exception:
            pass
        p.Access = GH_ParamAccess.item if name in SINGLE_OUTPUTS else GH_ParamAccess.list
        comp.Params.RegisterOutputParam(p, idx)
    comp.Params.OnParametersChanged()
    comp.VariableParameterMaintenance()
    return add(comp, x, y)


def inp(comp, name):
    for p in comp.Params.Input:
        if p.NickName == name:
            return p
    raise KeyError("%s has no input %s" % (comp.NickName, name))


def outp(comp, name):
    for p in comp.Params.Output:
        if p.NickName == name:
            return p
    raise KeyError("%s has no output %s" % (comp.NickName, name))


def wire(src, dst):
    """src: a param or a special object (slider, pipeline...), dst: an input param."""
    dst.AddSource(src)


def slider(nick, lo, hi, val, decimals, x, y, integer=False):
    s = GH_NumberSlider()
    s.Slider.Minimum = System.Decimal.Parse(str(lo))
    s.Slider.Maximum = System.Decimal.Parse(str(hi))
    s.Slider.DecimalPlaces = decimals
    s.Slider.Type = (G.GUI.Base.GH_SliderAccuracy.Integer if integer
                     else G.GUI.Base.GH_SliderAccuracy.Float)
    add(s, x, y, nick)
    s.SetSliderValue(System.Decimal.Parse(str(val)))
    return s


def value_list(nick, items, x, y):
    v = GH_ValueList()
    v.ListItems.Clear()
    for name, expr in items:
        v.ListItems.Add(GH_ValueListItem(name, expr))
    add(v, x, y, nick)
    v.SelectItem(0)
    return v


def panel(nick, x, y, w=260, h=120, text=None):
    p = GH_Panel()
    if text is not None:
        p.UserText = text
    add(p, x, y, nick)
    p.Attributes.Bounds = SD.RectangleF(float(x), float(y), float(w), float(h))
    return p


def swatch(nick, argb, x, y):
    s = GH_ColourSwatch()
    s.SwatchColour = SD.Color.FromArgb(*argb)
    return add(s, x, y, nick)


def group(name, argb, objs):
    g = GH_Group()
    g.NickName = name
    g.Colour = SD.Color.FromArgb(*argb)
    for o in objs:
        g.AddObject(o.InstanceGuid)
    doc.AddObject(g, False)
    return g


# --------------------------------------------------------------------------- definition
L_OUT = ["rooms", "walls", "windows", "noise", "quiet", "info"]
A1_IN = [("rooms", "list"), ("walls", "list"), ("windows", "list"), ("spacing", "item"), ("rays", "item")]
A1_OUT = ["pts", "nu", "nv", "inside", "exposure", "glare", "info"]
B_IN = [("pts", "list"), ("nu", "item"), ("nv", "item"), ("inside", "list"), ("exposure", "list"),
        ("glare", "list"), ("walls", "list"), ("noise", "list"), ("quiet", "list"), ("rooms", "list"),
        ("preset", "item"), ("w_exposure", "item"), ("w_glare", "item"), ("w_noise", "item"),
        ("w_escape", "item"), ("half_dist", "item"), ("wall_pass", "item"), ("far_walk", "item"),
        ("warn_score", "item"), ("warn_dist", "item")]
B_SETTINGS = ("preset", "w_exposure", "w_glare", "w_noise", "w_escape", "half_dist", "wall_pass",
              "far_walk", "warn_score", "warn_dist")
B_OUT = ["noise_load", "escape", "escape_m", "score", "warnings", "report", "mean_score", "info"]
V_IN = [("pts", "list"), ("nu", "item"), ("nv", "item"), ("inside", "list"), ("exposure", "list"),
        ("glare", "list"), ("score", "list"), ("warnings", "list"), ("walls", "list"),
        ("noise_load", "list"), ("escape", "list"), ("show", "item"), ("vmax", "item"),
        ("height", "item"), ("contour", "item")]
V_OUT = ["mesh", "landscape", "contours", "circles", "rings", "beacons", "walls3d",
         "legend_colors", "legend_tags", "info"]

from Grasshopper.Kernel.Types import GH_Curve, GH_Point          # noqa: E402
from Grasshopper.Kernel.Parameters import Param_Curve, Param_Point  # noqa: E402

PINK, PEACH, AQUA, GREY, CREAM = ((150, 244, 128, 196), (150, 255, 196, 160), (150, 120, 205, 215),
                                  (150, 200, 200, 205), (150, 225, 222, 235))


def referenced(param, layer, make):
    """Fill a geometry param with the Rhino objects on a layer (like 'Set Multiple Curves')."""
    ids = [o.Id for o in Rhino.RhinoDoc.ActiveDoc.Objects.FindByLayer(layer)]
    for i in ids:
        param.PersistentData.Append(make(i))
    return len(ids)


def note_panel(text, x, y, w=300, h=70):
    p = panel("note", x, y, w, h, text)
    p.Properties.Colour = SD.Color.FromArgb(255, 255, 255, 255)
    return p


def note_above(text, objs, w=300, h=90):
    """A white note panel placed just above a set of components, so it never covers them."""
    left = min(o.Attributes.Bounds.Left for o in objs)
    top = min(o.Attributes.Bounds.Top for o in objs)
    return note_panel(text, left, top - h - 25, w, h)


def build():
    objs = {}

    # ---- 0 INPUT: the plan, read from the five SOLACE layers by name (updates when you draw)
    lay = script("0 The plan", "solace_layers.py", [], L_OUT, 0, 140)
    geo = {"Rooms": outp(lay, "rooms"), "Walls": outp(lay, "walls"), "Windows": outp(lay, "windows"),
           "Noise": outp(lay, "noise"), "Quiet": outp(lay, "quiet")}
    pl = panel("plan found", 0, 330, 220, 60)
    wire(outp(lay, "info"), pl)
    group("0 THE PLAN", CREAM, [lay, pl, note_above(
        "0 THE PLAN\nReads everything on the SOLACE_ layers (Rooms, Walls, Windows, Noise, Quiet). "
        "Draw or edit there and SOLACE updates.", [lay, pl], 220, 110)])

    # ---- 1 LIGHT & SIGHT (Person A)
    sp = slider("spacing", 0.25, 2.0, 0.5, 2, 180, 400)
    ry = slider("rays", 8, 72, 24, 0, 180, 430, integer=True)
    a1 = script("1 Light & Sight", "light_sight_1_analysis.py", A1_IN, A1_OUT, 420, 120)
    a1.Hidden = True
    for nm, src in (("rooms", geo["Rooms"]), ("walls", geo["Walls"]), ("windows", geo["Windows"]),
                    ("spacing", sp), ("rays", ry)):
        wire(src, inp(a1, nm))
    pa = panel("info A", 420, 330, 240, 60)
    wire(outp(a1, "info"), pa)
    group("1 LIGHT & SIGHT (Person A)", PEACH, [sp, ry, a1, pa, note_above(
        "1 LIGHT & SIGHT (Ugo)\nLays a grid over the rooms. Per point: how much space you can see (exposure) "
        "and how close bright windows are (glare).", [sp, ry, a1, pa], 300, 90)])

    # ---- B SOUND & REFUGE (Person B)
    bx = 800
    ctl = {}
    ctl["preset"] = slider("who it is for", 0, 4, 1, 0, bx, 130, integer=True)
    rows = [("w_exposure", 0, 3, 1, 1), ("w_glare", 0, 3, 1, 1), ("w_noise", 0, 3, 1, 1), ("w_escape", 0, 3, 1, 1),
            ("half_dist", 0.5, 10, 3, 1), ("wall_pass", 0, 1, 0.4, 2), ("far_walk", 5, 50, 20, 0),
            ("warn_score", 0, 1, 0.5, 2), ("warn_dist", 0, 20, 6, 1)]
    yy = 175
    for k, (nm, lo, hi, val, dec) in enumerate(rows):
        if nm in ("half_dist", "warn_score"):
            yy += 14                                  # small gap between the three slider families
        ctl[nm] = slider(nm, lo, hi, val, dec, bx, yy)
        yy += 28
    b = script("B Sound & Refuge", "sound_refuge.py", B_IN, B_OUT, bx + 300, 120)
    b.Hidden = True
    for nm in ("pts", "nu", "nv", "inside", "exposure", "glare"):
        wire(outp(a1, nm), inp(b, nm))
    for nm, key in (("walls", "Walls"), ("noise", "Noise"), ("quiet", "Quiet"), ("rooms", "Rooms")):
        wire(geo[key], inp(b, nm))
    for nm in B_SETTINGS:
        wire(ctl[nm], inp(b, nm))
    pb = panel("info B", bx + 300, 560, 300, 70)
    wire(outp(b, "info"), pb)
    prr = panel("room report", bx + 300, 640, 300, 110)
    wire(outp(b, "report"), prr)
    group("B SOUND & REFUGE (Person B)", AQUA, list(ctl.values()) + [b, pb, prr, note_above(
        "B SOUND & REFUGE (Akanksha)\nPer point: noise (walls block it) and the walk to the nearest quiet room. "
        "Mixes all four into a score and marks warnings.\nwho it is for: 0 own weights, 1 balanced, "
        "2 noise sensitive, 3 light sensitive, 4 needs refuge.\nWeights: used when who = 0. half_dist / wall_pass / far_walk: "
        "how sound and walking count. warn_*: when a point is a warning.", list(ctl.values()) + [b, pb, prr], 300, 150)])

    # ---- 2 VISUALS
    vx = 1500
    show = slider("show", 0, 4, 0, 0, vx, 130, integer=True)
    vm = slider("vmax", 0.3, 1.0, 0.7, 2, vx, 175)
    hg = slider("height", 0, 8, 4, 1, vx, 203)
    ct = slider("contour", 0, 1, 0.25, 2, vx, 231)
    v = script("2 Visuals", "light_sight_2_visuals.py", V_IN, V_OUT, vx + 280, 120)
    for nm in ("pts", "nu", "nv", "inside", "exposure", "glare"):
        wire(outp(a1, nm), inp(v, nm))
    for nm in ("score", "warnings", "noise_load", "escape"):
        wire(outp(b, nm), inp(v, nm))
    wire(geo["Walls"], inp(v, "walls"))
    for nm, src in (("show", show), ("vmax", vm), ("height", hg), ("contour", ct)):
        wire(src, inp(v, nm))
    for nm in ("mesh", "circles", "contours", "rings", "beacons", "walls3d"):
        outp(v, nm).Hidden = True
    pv = panel("info visuals", vx + 280, 440, 260, 60)
    wire(outp(v, "info"), pv)
    vis = [show, vm, hg, ct, v, pv]
    for k, (names, argb) in enumerate([(("walls3d",), (60, 40, 40, 60)),
                                       (("rings", "beacons"), (255, 81, 87, 214)),
                                       (("contours",), (200, 255, 255, 255))]):
        cp = from_server("Custom Preview")
        add(cp, vx + 600, 140 + 70 * k, "preview " + names[0])
        for nm in names:
            wire(outp(v, nm), cp.Params.Input[0])
        sw = swatch("colour " + names[0], argb, vx + 520, 165 + 70 * k)
        wire(sw, cp.Params.Input[1])
        vis += [cp, sw]
    lg = from_server("Legend")
    add(lg, vx + 600, 360, "legend")
    wire(outp(v, "legend_colors"), lg.Params.Input[0])
    wire(outp(v, "legend_tags"), lg.Params.Input[1])
    vis.append(lg)
    group("2 VISUALS", PINK, vis + [note_above(
        "2 VISUALS\nTurns the numbers into the coloured map, 3D landscape, contours and warning beacons. "
        "show: 0 load, 1 exposure, 2 glare, 3 noise, 4 walk to quiet. vmax: score at full colour.", vis, 300, 90)])
    publish_panel(ctl, show)
    return {"a1": a1, "b": b, "v": v, "lay": lay}


def publish_panel(ctl, show):
    """Put the everyday settings in Grasshopper's Remote Control Panel (a Rhino side panel)."""
    from Grasshopper.GUI.RemotePanel import RcpGroup, RcpLabelItem
    g = RcpGroup()
    g.Name = "SOLACE"
    g.Colour = SD.Color.FromArgb(255, 98, 104, 222)
    for label, obj in (("Who it is for: 0 own weights, 1 balanced, 2 noise sensitive, 3 light sensitive, "
                        "4 needs refuge", ctl["preset"]),
                       ("Noise weight (used when who = 0)", ctl["w_noise"]),
                       ("A quiet room is too far beyond (m)", ctl["warn_dist"]),
                       ("Show: 0 load, 1 exposure, 2 glare, 3 noise, 4 walk to quiet", show)):
        g.AddItem(RcpLabelItem(label))
        g.AddItem(obj.PublishRcpItem())
    doc.RemotePanelLayout.Add(g)
    doc.RemotePanelLayout.OnLayoutChanged()


def values(param):
    return [g.ToString() if g is not None else "None" for g in param.VolatileData.AllData(True)]


def check(name, comp):
    for lvl in (GH_RuntimeMessageLevel.Error, GH_RuntimeMessageLevel.Warning):
        for m in comp.RuntimeMessages(lvl):
            note("   %s %s: %s" % (name, lvl, m))


# --------------------------------------------------------------------------- run
try:
    build_plans()
    ch = build()
    G.Instances.DocumentServer.AddDocument(doc)
    doc.Enabled = True
    doc.NewSolution(True)

    note("\n=== solution check (inside Rhino %s)" % Rhino.RhinoApp.Version)
    for key in ("a1", "b", "v"):
        comp = ch[key]
        check(comp.NickName, comp)
        note("   %s info: %s" % (comp.NickName, " | ".join(values(outp(comp, "info")))))
    note("   plan: %s" % " | ".join(values(outp(ch["lay"], "info"))))
    note("   remote panel groups: %d" % doc.RemotePanelLayout.Count)
    note("   mean load: %s" % values(outp(ch["b"], "mean_score")))
    note("   warnings: %d" % sum(1 for x in values(outp(ch["b"], "warnings")) if x == "True"))
    note("   report:\n      " + "\n      ".join(values(outp(ch["b"], "report"))))
    note("   objects on canvas: %d" % doc.ObjectCount)

    io = G.Kernel.GH_DocumentIO(doc)
    note("\nsaved %s: %s" % (OUT_GH, io.SaveQuiet(OUT_GH)))
    opts = Rhino.FileIO.FileWriteOptions()
    note("saved %s: %s" % (OUT_3DM, Rhino.RhinoDoc.ActiveDoc.WriteFile(OUT_3DM, opts)))
except Exception:
    note("BUILD FAILED\n" + traceback.format_exc())

with open(REPORT, "w", encoding="utf-8") as f:
    f.write("\n".join(log))

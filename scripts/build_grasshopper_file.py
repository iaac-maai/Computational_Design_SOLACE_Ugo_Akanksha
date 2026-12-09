#! python3
"""
SOLACE - builds gh/SOLACE.gh from the SOLACE plugin components.

Run in Rhino 8 on an EMPTY file:  _-RunPythonScript path\\to\\build_grasshopper_file.py
(the SOLACE plugin must be installed, or built in plugin/build/rh8)

It will
  1. draw the original and the improved test plans (scripts/build_test_plan.py, build_improved_plan.py)
  2. lay out one definition, left to right, with the four SOLACE components:
        SOLACE Plan -> SOLACE Light & Sight -> SOLACE Sound & Refuge -> SOLACE Visuals -> previews
     each with its own sliders next to it. The components hold no analysis code:
     it lives in the solace library inside the plugin (plugin/libraries/solace).
  3. run the definition and write a check report to gh/build_report.txt
  4. save gh/SOLACE.gh (also copied to plugin/Shared/ for the SolacePanel command)
     and gh/SOLACE_test_plans.3dm
"""
import os
import traceback

import System
import System.Drawing as SD
import Rhino
import scriptcontext as sc

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(REPO, "plugin", "build", "rh8")
SHARED_GH = os.path.join(REPO, "plugin", "Shared", "SOLACE.gh")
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



_TYPES = {}


def solace(name, x, y):
    """A SOLACE plugin component: from Grasshopper if the plugin is installed, else from plugin/build."""
    proxy = SERVER.FindObjectByName(name, True, True)
    if proxy is not None:
        comp = proxy.CreateInstance()
    else:
        if not _TYPES:
            import clr
            Rhino.PlugIns.PlugIn.LoadPlugIn(os.path.join(BUILD, "SOLACE.rhp"))   # brings the solace library
            asm = System.Reflection.Assembly.LoadFrom(os.path.join(BUILD, "SOLACE.Components.gha"))
            ido = clr.GetClrType(G.Kernel.IGH_DocumentObject)
            for t in asm.GetTypes():
                if not t.IsAbstract and ido.IsAssignableFrom(t):
                    c = System.Activator.CreateInstance(t)
                    _TYPES[c.Name] = t
        comp = System.Activator.CreateInstance(_TYPES[name])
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



def note_panel(text, x, y, w=300, h=70):
    p = panel("note", x, y, w, h, text)
    p.Properties.Colour = SD.Color.FromArgb(255, 255, 255, 255)
    return p


def note_above(text, objs, w=300, h=90):
    """A white note panel placed just above a set of components, so it never covers them."""
    left = min(o.Attributes.Bounds.Left for o in objs)
    top = min(o.Attributes.Bounds.Top for o in objs)
    return note_panel(text, left, top - h - 25, w, h)



PINK, PEACH, AQUA, CREAM = ((150, 244, 128, 196), (150, 255, 196, 160), (150, 120, 205, 215),
                            (150, 225, 222, 235))


def build():
    # ---- 0 THE PLAN: read from the five SOLACE_ layers by name (updates when you draw)
    lay = solace("SOLACE Plan", 0, 140)
    for nm in ("rooms", "walls", "windows", "noise", "quiet"):
        outp(lay, nm).Hidden = True
    pl = panel("plan found", 0, 330, 220, 60)
    wire(outp(lay, "info"), pl)
    group("0 THE PLAN", CREAM, [lay, pl, note_above(
        "0 THE PLAN\nReads everything on the SOLACE_ layers (Rooms, Walls, Windows, Noise, Quiet). "
        "Draw or edit there and SOLACE updates.", [lay, pl], 220, 110)])

    # ---- 1 LIGHT & SIGHT (Ugo)
    sp = slider("spacing", 0.25, 2.0, 0.5, 2, 180, 400)
    ry = slider("rays", 8, 72, 24, 0, 180, 430, integer=True)
    a1 = solace("SOLACE Light & Sight", 420, 140)
    for nm in ("rooms", "walls", "windows"):
        wire(outp(lay, nm), inp(a1, nm))
    wire(sp, inp(a1, "spacing"))
    wire(ry, inp(a1, "rays"))
    pa = panel("info A", 420, 330, 240, 60)
    wire(outp(a1, "info"), pa)
    group("1 LIGHT & SIGHT (Ugo)", PEACH, [sp, ry, a1, pa, note_above(
        "1 LIGHT & SIGHT (Ugo)\nLays a grid over the rooms. Per point: how much space you can see (exposure) "
        "and how close bright windows are (glare).", [sp, ry, a1, pa], 300, 90)])

    # ---- B SOUND & REFUGE (Akanksha)
    bx = 800
    ctl = {"who": slider("who it is for", 0, 4, 1, 0, bx, 130, integer=True)}
    rows = [("w_exposure", 0, 3, 1, 1), ("w_glare", 0, 3, 1, 1), ("w_noise", 0, 3, 1, 1), ("w_escape", 0, 3, 1, 1),
            ("half_dist", 0.5, 10, 3, 1), ("wall_pass", 0, 1, 0.4, 2), ("far_walk", 5, 50, 20, 0),
            ("warn_score", 0, 1, 0.5, 2), ("warn_dist", 0, 20, 6, 1)]
    yy = 175
    for nm, lo, hi, val, dec in rows:
        if nm in ("half_dist", "warn_score"):
            yy += 14                                  # small gap between the three slider families
        ctl[nm] = slider(nm, lo, hi, val, dec, bx, yy)
        yy += 28
    b = solace("SOLACE Sound & Refuge", bx + 300, 140)
    wire(outp(a1, "grid"), inp(b, "grid"))
    for nm in ("walls", "noise", "quiet", "rooms"):
        wire(outp(lay, nm), inp(b, nm))
    for nm, s in ctl.items():
        wire(s, inp(b, nm))
    pb = panel("info B", bx + 300, 560, 300, 70)
    wire(outp(b, "info"), pb)
    prr = panel("room report", bx + 300, 640, 300, 110)
    wire(outp(b, "report"), prr)
    group("B SOUND & REFUGE (Akanksha)", AQUA, list(ctl.values()) + [b, pb, prr, note_above(
        "B SOUND & REFUGE (Akanksha)\nPer point: noise (walls block it) and the walk to the nearest quiet room. "
        "Mixes all four into a score and marks warnings.\nwho it is for: 0 own weights, 1 balanced, "
        "2 noise sensitive, 3 light sensitive, 4 needs refuge.\nWeights: used when who = 0.",
        list(ctl.values()) + [b, pb, prr], 300, 150)])

    # ---- 2 VISUALS
    vx = 1500
    show = slider("show", 0, 4, 0, 0, vx, 130, integer=True)
    vm = slider("vmax", 0.3, 1.0, 0.7, 2, vx, 175)
    hg = slider("height", 0, 8, 4, 1, vx, 203)
    ct = slider("contour", 0, 1, 0.25, 2, vx, 231)
    v = solace("SOLACE Visuals", vx + 280, 140)
    wire(outp(b, "result"), inp(v, "result"))
    wire(outp(lay, "walls"), inp(v, "walls"))
    for nm, src in (("show", show), ("vmax", vm), ("height", hg), ("contour", ct)):
        wire(src, inp(v, nm))
    for nm in ("circles", "contours", "rings", "beacons", "walls3d", "landscape"):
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
        "2 VISUALS\nTurns the result into the coloured map, 3D landscape, contours and warning beacons. "
        "show: 0 load, 1 exposure, 2 glare, 3 noise, 4 walk to quiet. vmax: score at full colour.", vis, 300, 90)])
    publish_panel(ctl, show)
    return {"lay": lay, "a1": a1, "b": b, "v": v}


def publish_panel(ctl, show):
    """Put the everyday settings in Grasshopper's Remote Control Panel (a Rhino side panel)."""
    from Grasshopper.GUI.RemotePanel import RcpGroup, RcpLabelItem
    g = RcpGroup()
    g.Name = "SOLACE"
    g.Colour = SD.Color.FromArgb(255, 98, 104, 222)
    for label, obj in (("Who it is for: 0 own weights, 1 balanced, 2 noise sensitive, 3 light sensitive, "
                        "4 needs refuge", ctl["who"]),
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
    for key in ("lay", "a1", "b", "v"):
        comp = ch[key]
        check(comp.NickName, comp)
        note("   %s info: %s" % (comp.NickName, " | ".join(values(outp(comp, "info")))))
    note("   remote panel groups: %d" % doc.RemotePanelLayout.Count)
    note("   mean load: %s" % values(outp(ch["b"], "mean_score")))
    note("   warnings: %d" % sum(1 for x in values(outp(ch["b"], "warnings")) if x == "True"))
    note("   report:\n      " + "\n      ".join(values(outp(ch["b"], "report"))))
    note("   objects on canvas: %d" % doc.ObjectCount)

    io = G.Kernel.GH_DocumentIO(doc)
    note("\nsaved %s: %s" % (OUT_GH, io.SaveQuiet(OUT_GH)))
    import shutil
    shutil.copyfile(OUT_GH, SHARED_GH)
    note("copied to %s" % SHARED_GH)
    opts = Rhino.FileIO.FileWriteOptions()
    note("saved %s: %s" % (OUT_3DM, Rhino.RhinoDoc.ActiveDoc.WriteFile(OUT_3DM, opts)))
except Exception:
    note("BUILD FAILED\n" + traceback.format_exc())

with open(REPORT, "w", encoding="utf-8") as f:
    f.write("\n".join(log))

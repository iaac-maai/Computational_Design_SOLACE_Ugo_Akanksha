#! python3
"""
SOLACE - builds the complete Grasshopper definition automatically.

Run in Rhino 8 on an EMPTY file:  type ScriptEditor, open this file, press Run.
(or from a terminal:  Rhino.exe /runscript="_-RunPythonScript path\\to\\build_grasshopper_file.py")

It will
  1. draw the original and the improved test plans (scripts/build_test_plan.py, build_improved_plan.py)
  2. build the full chain twice (original plan, and improved plan on the *_v2 layers):
        Geometry Pipelines -> 1 Light & Sight -> B Sound & Refuge -> 2 Visuals
     with ONE shared set of sliders, so both plans always use the same settings
  3. run the definition and write a check report to gh/build_report.txt
  4. save gh/SOLACE.gh and gh/SOLACE_test_plans.3dm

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
                                        GH_Panel, GH_ButtonObject, GH_ColourSwatch, GH_Group,
                                        GH_GeometryPipeline)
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


def pipeline(layer, otype, x, y):
    p = GH_GeometryPipeline()
    p.LayerFilter = layer
    p.TypeFilter = otype
    p.Hidden = True
    return add(p, x, y, layer.replace("SOLACE_", ""))


def group(name, argb, objs):
    g = GH_Group()
    g.NickName = name
    g.Colour = SD.Color.FromArgb(*argb)
    for o in objs:
        g.AddObject(o.InstanceGuid)
    doc.AddObject(g, False)
    return g


# --------------------------------------------------------------------------- definition
A1_IN = [("rooms", "list"), ("walls", "list"), ("windows", "list"), ("spacing", "item"), ("rays", "item")]
A1_OUT = ["pts", "nu", "nv", "inside", "exposure", "glare", "info"]
B_IN = [("pts", "list"), ("nu", "item"), ("nv", "item"), ("inside", "list"), ("exposure", "list"),
        ("glare", "list"), ("rooms", "list"), ("walls", "list"), ("noise", "list"), ("quiet", "list"),
        ("preset", "item"), ("w_exposure", "item"), ("w_glare", "item"), ("w_noise", "item"),
        ("w_escape", "item"), ("warn_score", "item"), ("warn_dist", "item"), ("csv_path", "item"),
        ("export", "item")]
B_OUT = ["noise_load", "escape", "escape_m", "score", "warnings", "report", "mean_score", "info"]
V_IN = [("pts", "list"), ("nu", "item"), ("nv", "item"), ("inside", "list"), ("exposure", "list"),
        ("glare", "list"), ("score", "list"), ("warnings", "list"), ("walls", "list"),
        ("noise_load", "list"), ("escape", "list"), ("show", "item"), ("vmax", "item"),
        ("height", "item"), ("contour", "item")]
V_OUT = ["mesh", "landscape", "contours", "circles", "rings", "beacons", "walls3d",
         "legend_colors", "legend_tags", "info"]

CURVE = Rhino.DocObjects.ObjectType.Curve
POINT = Rhino.DocObjects.ObjectType.Point


def build_controls(x, y):
    c = {}
    c["spacing"] = slider("spacing", 0.25, 2.0, 0.5, 2, x, y)
    c["rays"] = slider("rays", 8, 72, 24, 0, x, y + 30, integer=True)
    c["preset"] = value_list("preset", [("Sliders", '"sliders"'), ("Balanced", '"balanced"'),
                                        ("Noise sensitive", '"noise_sensitive"'),
                                        ("Light sensitive", '"light_sensitive"'),
                                        ("Needs refuge", '"needs_refuge"')], x, y + 90)
    c["w_exposure"] = slider("w_exposure", 0, 3, 1, 1, x, y + 130)
    c["w_glare"] = slider("w_glare", 0, 3, 1, 1, x, y + 160)
    c["w_noise"] = slider("w_noise", 0, 3, 1, 1, x, y + 190)
    c["w_escape"] = slider("w_escape", 0, 3, 1, 1, x, y + 220)
    c["warn_score"] = slider("warn_score", 0, 1, 0.5, 2, x, y + 250)
    c["warn_dist"] = slider("warn_dist", 0, 20, 6, 1, x, y + 280)
    c["show"] = value_list("show", [("Sensory load", "0"), ("Visual exposure", "1"), ("Glare", "2"),
                                    ("Noise", "3"), ("Escape distance", "4")], x, y + 340)
    c["vmax"] = slider("vmax", 0.3, 1.0, 0.7, 2, x, y + 380)
    c["height"] = slider("height", 0, 8, 4, 1, x, y + 410)
    c["contour"] = slider("contour", 0, 1, 0.25, 2, x, y + 440)
    c["csv_path"] = panel("csv_path", x, y + 490, 220, 40,
                          os.path.join(os.path.expanduser("~"), "Desktop", "solace.csv"))
    c["export"] = add(GH_ButtonObject(), x, y + 545, "export")
    return c


def build_chain(label, sfx, ctl, x0, y0):
    objs = {"input": [], "a": [], "b": [], "v": []}
    pr = {k: pipeline("SOLACE_%s%s" % (k, sfx), t, x0, y0 + 40 * i)
          for i, (k, t) in enumerate([("Rooms", CURVE), ("Walls", CURVE), ("Windows", CURVE),
                                      ("Noise", POINT), ("Quiet", CURVE)])}
    objs["input"] += list(pr.values())

    a1 = script("1 Light & Sight " + label, "light_sight_1_analysis.py", A1_IN, A1_OUT, x0 + 300, y0)
    a1.Hidden = True
    wire(pr["Rooms"], inp(a1, "rooms"))
    wire(pr["Walls"], inp(a1, "walls"))
    wire(pr["Windows"], inp(a1, "windows"))
    wire(ctl["spacing"], inp(a1, "spacing"))
    wire(ctl["rays"], inp(a1, "rays"))
    objs["a"].append(a1)

    b = script("B Sound & Refuge " + label, "sound_refuge.py", B_IN, B_OUT, x0 + 680, y0)
    b.Hidden = True
    for n in ("pts", "nu", "nv", "inside", "exposure", "glare"):
        wire(outp(a1, n), inp(b, n))
    wire(pr["Rooms"], inp(b, "rooms"))
    wire(pr["Walls"], inp(b, "walls"))
    wire(pr["Noise"], inp(b, "noise"))
    wire(pr["Quiet"], inp(b, "quiet"))
    for n in ("preset", "w_exposure", "w_glare", "w_noise", "w_escape", "warn_score", "warn_dist",
              "csv_path", "export"):
        wire(ctl[n], inp(b, n))
    objs["b"].append(b)

    v = script("2 Visuals " + label, "light_sight_2_visuals.py", V_IN, V_OUT, x0 + 1120, y0)
    for n in ("pts", "nu", "nv", "inside", "exposure", "glare"):
        wire(outp(a1, n), inp(v, n))
    for n in ("score", "warnings", "noise_load", "escape"):
        wire(outp(b, n), inp(v, n))
    wire(pr["Walls"], inp(v, "walls"))
    for n in ("show", "vmax", "height", "contour"):
        wire(ctl[n], inp(v, n))
    for n in ("mesh", "circles", "contours", "rings", "beacons", "walls3d"):
        outp(v, n).Hidden = True           # landscape shows itself; the rest via Custom Preview
    objs["v"].append(v)

    # display
    cps = []
    for k, (names, argb) in enumerate([(("walls3d",), (70, 225, 225, 230)),
                                       (("rings", "beacons"), (255, 255, 255, 255)),
                                       (("contours",), (255, 40, 40, 45))]):
        cp = from_server("Custom Preview")
        add(cp, x0 + 1560, y0 + 80 * k, "preview " + names[0])
        for n in names:
            wire(outp(v, n), cp.Params.Input[0])
        sw = swatch("colour " + names[0], argb, x0 + 1440, y0 + 80 * k + 25)
        wire(sw, cp.Params.Input[1])
        cps += [cp, sw]
    lg = from_server("Legend")
    add(lg, x0 + 1560, y0 + 260, "legend")
    wire(outp(v, "legend_colors"), lg.Params.Input[0])
    wire(outp(v, "legend_tags"), lg.Params.Input[1])
    objs["v"] += cps + [lg]

    # read-outs
    pa = panel("info A " + label, x0 + 300, y0 + 230, 260, 60)
    wire(outp(a1, "info"), pa)
    pb = panel("info B " + label, x0 + 680, y0 + 460, 320, 70)
    wire(outp(b, "info"), pb)
    pr_ = panel("report " + label, x0 + 680, y0 + 540, 320, 110)
    wire(outp(b, "report"), pr_)
    pm = panel("mean load " + label, x0 + 680, y0 + 660, 140, 30)
    wire(outp(b, "mean_score"), pm)
    pv = panel("info visuals " + label, x0 + 1120, y0 + 360, 280, 60)
    wire(outp(v, "info"), pv)
    objs["a"].append(pa)
    objs["b"] += [pb, pr_, pm]
    objs["v"].append(pv)

    group("INPUT %s: SOLACE%s layers" % (label, sfx), (150, 200, 200, 200), objs["input"])
    group("A: LIGHT & SIGHT (%s)" % label, (150, 250, 222, 80), objs["a"])
    group("B: SOUND & REFUGE (%s)" % label, (150, 38, 166, 176), objs["b"])
    group("VISUALS (%s)" % label, (150, 90, 120, 220), objs["v"])
    return {"a1": a1, "b": b, "v": v}


def values(param):
    return [g.ToString() if g is not None else "None" for g in param.VolatileData.AllData(True)]


def check(name, comp):
    for lvl in (GH_RuntimeMessageLevel.Error, GH_RuntimeMessageLevel.Warning):
        for m in comp.RuntimeMessages(lvl):
            note("   %s %s: %s" % (name, lvl, m))


# --------------------------------------------------------------------------- run
try:
    build_plans()
    ctl = build_controls(-340, 0)
    sett = group("SETTINGS (shared by both plans)", (150, 120, 120, 120), list(ctl.values()))
    chains = {"ORIGINAL": build_chain("ORIGINAL", "", ctl, 0, 0),
              "IMPROVED": build_chain("IMPROVED", "_v2", ctl, 0, 1000)}

    G.Instances.DocumentServer.AddDocument(doc)
    doc.Enabled = True
    doc.NewSolution(True)

    note("\n=== solution check (inside Rhino %s)" % Rhino.RhinoApp.Version)
    for label, ch in chains.items():
        note("-- " + label)
        for key in ("a1", "b", "v"):
            comp = ch[key]
            check(comp.NickName, comp)
            outs = [p.NickName for p in comp.Params.Output]
            note("   %s outputs: %s" % (comp.NickName, ", ".join(outs)))
            if "info" in outs:
                note("   %s info: %s" % (comp.NickName, " | ".join(values(outp(comp, "info")))))
        if DIAG:
            a1, bb = ch["a1"], ch["b"]
            for p in a1.Params.Output:
                d = list(p.VolatileData.AllData(True))
                note("   DIAG a1.%s access=%s items=%d first=%s" % (
                    p.NickName, p.Access, len(d), (d[0].GetType().Name + ":" + d[0].ToString()[:60]) if d else None))
            for p in bb.Params.Input:
                note("   DIAG b.%s access=%s sources=%d" % (p.NickName, p.Access, p.SourceCount))
            th = bb.Params.Input[0].TypeHints
            note("   DIAG typehints members: " + ", ".join(m for m in dir(th) if not m.startswith("_")))
            try:
                note("   DIAG typehints items: " + ", ".join(str(h) for h in th)[:600])
            except Exception as e:
                note("   DIAG typehints not iterable: %s" % e)
        note("   mean load: %s" % values(outp(ch["b"], "mean_score")))
        note("   warnings: %d" % sum(1 for x in values(outp(ch["b"], "warnings")) if x == "True"))
        note("   report:\n      " + "\n      ".join(values(outp(ch["b"], "report"))))
        note("   landscape: %s" % values(outp(ch["v"], "landscape"))[:1])
        note("   contours: %d, rings: %d, walls3d: %d" % (
            len(values(outp(ch["v"], "contours"))), len(values(outp(ch["v"], "rings"))),
            len(values(outp(ch["v"], "walls3d")))))

    io = G.Kernel.GH_DocumentIO(doc)
    ok = io.SaveQuiet(OUT_GH)
    note("\nsaved %s: %s" % (OUT_GH, ok))
    opts = Rhino.FileIO.FileWriteOptions()
    ok3 = Rhino.RhinoDoc.ActiveDoc.WriteFile(OUT_3DM, opts)
    note("saved %s: %s" % (OUT_3DM, ok3))
except Exception:
    note("BUILD FAILED\n" + traceback.format_exc())

with open(REPORT, "w", encoding="utf-8") as f:
    f.write("\n".join(log))

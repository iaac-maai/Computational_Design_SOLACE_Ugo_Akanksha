#! python3
"""Builds the SOLACE plugin project: run in Rhino 8 with _-RunPythonScript.

Writes
    components/SOLACE_components.gh   the four SOLACE components (short scripts that call the solace library)
    SOLACE.rhproj                     the Script Editor project
Then build the plugin from a terminal:
    "C:\\Program Files\\Rhino 8\\System\\RhinoCode.exe" project build plugin\\SOLACE.rhproj
The component ids are kept between runs (read back from SOLACE_components.gh), so files that
use the components keep working after a rebuild.
"""
import json
import os
import traceback
import uuid

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
GH = os.path.join(HERE, "components", "SOLACE_components.gh")
PROJ = os.path.join(HERE, "SOLACE.rhproj")
REPORT = os.path.join(HERE, "make_project_report.txt")

# name, nickname, description, inputs [(name, access, hint)], outputs, code
COMPONENTS = [
    ("SOLACE Plan", "Plan",
     "Reads the plan from the five SOLACE_ layers (Rooms, Walls, Windows, Noise, Quiet) and updates when you draw.",
     [],
     ["rooms", "walls", "windows", "noise", "quiet", "info"],
     "import solace.plan\n"
     "plan = solace.plan.read_plan()\n"
     "solace.plan.watch(ghenv.Component)\n"
     "rooms, walls, windows, noise, quiet = plan.rooms, plan.walls, plan.windows, plan.noise, plan.quiet\n"
     "info = plan.info\n"),
    ("SOLACE Light & Sight", "Light",
     "Lays a grid over the rooms. Per point: visual exposure (isovist area) and glare (closeness of windows).",
     [("rooms", "list"), ("walls", "list"), ("windows", "list"), ("spacing", "item"), ("rays", "item")],
     ["grid", "points", "exposure", "glare", "info"],
     "import solace\n"
     "grid = solace.light_and_sight(rooms, walls, windows, spacing, rays)\n"
     "points = [p for p, i in zip(grid.pts, grid.inside) if i] if grid else []\n"
     "exposure = grid.exposure if grid else []\n"
     "glare = grid.glare if grid else []\n"
     "info = grid.info if grid else \"Connect room outlines to 'rooms'.\"\n"),
    ("SOLACE Sound & Refuge", "Sound",
     "Per point: noise (walls block it) and the walk to the nearest quiet room. Mixes all four into a score "
     "and marks warnings. who: 0 own weights, 1 balanced, 2 noise sensitive, 3 light sensitive, 4 needs refuge.",
     [("grid", "item"), ("walls", "list"), ("noise", "list"), ("quiet", "list"), ("rooms", "list"),
      ("who", "item"), ("w_exposure", "item"), ("w_glare", "item"), ("w_noise", "item"), ("w_escape", "item"),
      ("half_dist", "item"), ("wall_pass", "item"), ("far_walk", "item"), ("warn_score", "item"),
      ("warn_dist", "item")],
     ["result", "score", "warnings", "noise_load", "escape", "escape_m", "report", "mean_score", "info"],
     "import solace\n"
     "result = solace.sound_and_refuge(\n"
     "    grid, walls, noise, quiet, rooms, who if who is not None else 'balanced',\n"
     "    w_exposure=w_exposure, w_glare=w_glare, w_noise=w_noise, w_escape=w_escape, half_dist=half_dist,\n"
     "    wall_pass=wall_pass, far_walk=far_walk, warn_score=warn_score, warn_dist=warn_dist)\n"
     "if result is None:\n"
     "    score = warnings = noise_load = escape = escape_m = report = []\n"
     "    mean_score, info = None, 'Connect the grid from SOLACE Light & Sight.'\n"
     "else:\n"
     "    score, warnings, report = result.score, result.warnings, result.report\n"
     "    noise_load, escape, escape_m = result.noise_load, result.escape, result.escape_m\n"
     "    mean_score, info = result.mean_score, result.info\n"),
    ("SOLACE Visuals", "Visuals",
     "Turns a SOLACE result into the coloured map, 3D landscape, contours, warning marks and legend. "
     "show: 0 load, 1 exposure, 2 glare, 3 noise, 4 walk to quiet. vmax: score at full colour.",
     [("result", "item"), ("walls", "list"), ("show", "item"), ("vmax", "item"), ("height", "item"),
      ("contour", "item")],
     ["mesh", "landscape", "contours", "circles", "rings", "beacons", "walls3d", "legend_colors", "legend_tags",
      "info"],
     "import solace\n"
     "v = solace.make_visuals(result, walls, show, vmax, height, contour)\n"
     "mesh, landscape, contours, circles, rings = v.mesh, v.landscape, v.contours, v.circles, v.rings\n"
     "beacons, walls3d, legend_colors, legend_tags, info = v.beacons, v.walls3d, v.legend_colors, v.legend_tags, v.info\n"),
]
SINGLE = {"grid", "result", "mean_score", "info", "mesh", "landscape"}

log = []
try:
    gh = Rhino.RhinoApp.GetPlugInObject("Grasshopper")
    gh.LoadEditor()
    import Grasshopper as G
    import System.Drawing as SD
    from Grasshopper.Kernel import GH_ParameterSide, GH_ParamAccess
    import RhinoCodePluginGH.Components as RC

    # keep the ids of an earlier build
    old_ids = {}
    if os.path.exists(GH):
        io0 = G.Kernel.GH_DocumentIO()
        if io0.Open(GH):
            for o in io0.Document.Objects:
                old_ids[o.Name] = o.InstanceGuid
    doc = G.Kernel.GH_Document()
    comps = []
    for k, (name, nick, desc, ins, outs, code) in enumerate(COMPONENTS):
        c = RC.Python3Component.Create(name, code, None, True)
        c.Name, c.NickName, c.Description = name, nick, desc
        c.UsingStandardOutputParam = False
        c.MarshInputs = True
        c.MarshOutputs = True
        c.MarshGuids = False
        while c.Params.Input.Count:
            c.Params.UnregisterInputParameter(c.Params.Input[0])
        while c.Params.Output.Count:
            c.Params.UnregisterOutputParameter(c.Params.Output[0])
        for i, (pn, acc) in enumerate(ins):
            p = c.CreateParameter(GH_ParameterSide.Input, i)
            p.Name = p.NickName = pn
            p.VariableName = pn
            p.Access = GH_ParamAccess.list if acc == "list" else GH_ParamAccess.item
            p.Optional = True
            c.Params.RegisterInputParam(p, i)
        for i, pn in enumerate(outs):
            p = c.CreateParameter(GH_ParameterSide.Output, i)
            p.Name = p.NickName = pn
            p.VariableName = pn
            p.Access = GH_ParamAccess.item if pn in SINGLE else GH_ParamAccess.list
            c.Params.RegisterOutputParam(p, i)
        c.Params.OnParametersChanged()
        c.VariableParameterMaintenance()
        if name in old_ids:
            c.NewInstanceGuid(old_ids[name])
        c.CreateAttributes()
        c.Attributes.Pivot = SD.PointF(250.0 * k, 0.0)
        doc.AddObject(c, False)
        comps.append((name, nick, desc, c))
    io = G.Kernel.GH_DocumentIO(doc)
    log.append("saved %s: %s" % (GH, io.SaveQuiet(GH)))

    old = json.load(open(PROJ)) if os.path.exists(PROJ) else {}
    old_codes = {c.get("uri"): c.get("id") for c in old.get("codes", [])}
    shared = [f for f in sorted(os.listdir(os.path.join(HERE, "Shared")))] if os.path.isdir(os.path.join(HERE, "Shared")) else []
    proj = {
        "host": {"name": "Rhino3D", "version": str(Rhino.RhinoApp.Version), "os": "windows", "arch": "x64"},
        "id": old.get("id") or str(uuid.uuid4()),
        "identity": {
            "name": "SOLACE",
            "version": "0.2",
            "publisher": {"name": "Akanksha & Ugo (IAAC MaAI)"},
            "description": "Sensory map of a floor plan: visual exposure, glare, noise and the walk to a quiet "
                           "room, combined into one sensory load score for the person the space is for.",
            "copyright": "Copyright 2026 Akanksha and Ugo",
            "license": "MIT",
            "url": "https://github.com/iaac-maai/Computational_Design_SOLACE_Ugo_Akanksha",
        },
        "settings": {
            "buildPath": "build/",
            "buildTarget": {"host": {"name": "Rhino3D", "version": "8"}, "title": "Rhino3D (8.*)", "slug": "rh8"},
            "publishTarget": {"title": "McNeel Yak Server"},
        },
        "codes": [
            {"id": old_codes.get("commands/SOLACE.py") or str(uuid.uuid4()),
             "language": {"id": "*.*.python", "version": "3.*.*"}, "title": "SOLACE", "uri": "commands/SOLACE.py"},
            {"id": old_codes.get("commands/SolacePanel.py") or str(uuid.uuid4()),
             "language": {"id": "*.*.python", "version": "3.*.*"}, "title": "SolacePanel",
             "uri": "commands/SolacePanel.py"},
            {"type": "components",
             "id": old_codes.get("components/SOLACE_components.gh") or str(uuid.uuid4()),
             "language": {"id": "*.gh1.grasshopper", "version": "1.*.*"},
             "title": "SOLACE_components.gh", "uri": "components/SOLACE_components.gh",
             "scripts": [{"id": str(c.InstanceGuid), "name": name, "nickname": nick, "description": desc,
                          "subcat": "SOLACE"} for name, nick, desc, c in comps]},
        ],
        "libraries": [{"type": "uri", "library": {"base": "libraries/solace/",
                                                  "language": {"id": "*.*.python", "version": "3.*.*"}}}],
        "resources": [{"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "solace/" + f)), "uri": "Shared/" + f} for f in shared],
    }
    with open(PROJ, "w", encoding="utf-8") as f:
        json.dump(proj, f, indent=2)
    log.append("wrote %s with %d components, shared: %s" % (PROJ, len(comps), shared))
    for name, nick, desc, c in comps:
        log.append("  %s  %s" % (c.InstanceGuid, name))
except Exception:
    log.append(traceback.format_exc())
with open(REPORT, "w", encoding="utf-8") as f:
    f.write("\n".join(log))

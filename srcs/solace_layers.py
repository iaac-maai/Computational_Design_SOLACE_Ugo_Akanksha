#! python3
"""SOLACE  0: The plan, read straight from the Rhino layers.

No picking: this component finds everything on the five SOLACE layers by name,
and runs again by itself whenever you draw, move or delete something in Rhino.
If the layers don't exist yet, it creates them, so you can start drawing.

Inputs   (none needed)
Outputs
    rooms     Curve  List  SOLACE_Rooms    closed outline of each room
    walls     Curve  List  SOLACE_Walls    wall lines, with gaps for doors
    windows   Curve  List  SOLACE_Windows  a line on each window
    noise     Point  List  SOLACE_Noise    a point at each noisy thing
    quiet     Curve  List  SOLACE_Quiet    outline of each quiet room
    info      a one-line count of what was found
"""
import Rhino
import scriptcontext as sc
import System.Drawing as SD

LAYERS = [("SOLACE_Rooms", (150, 150, 150)), ("SOLACE_Walls", (0, 0, 0)),
          ("SOLACE_Windows", (55, 138, 221)), ("SOLACE_Noise", (216, 90, 48)),
          ("SOLACE_Quiet", (29, 158, 117))]


def ensure_layers(doc):
    """Create any missing SOLACE layer, with its colour."""
    made = []
    for name, rgb in LAYERS:
        if doc.Layers.FindByFullPath(name, -1) < 0:
            lay = Rhino.DocObjects.Layer()
            lay.Name = name
            lay.Color = SD.Color.FromArgb(*rgb)
            doc.Layers.Add(lay)
            made.append(name)
    return made


def on_layer(doc, name):
    idx = doc.Layers.FindByFullPath(name, -1)
    if idx < 0:
        return []
    return [o for o in doc.Objects.FindByLayer(doc.Layers[idx]) or [] if not o.IsDeleted]


def curves(doc, name):
    return [o.Geometry for o in on_layer(doc, name) if isinstance(o.Geometry, Rhino.Geometry.Curve)]


def points(doc, name):
    return [o.Geometry.Location for o in on_layer(doc, name) if isinstance(o.Geometry, Rhino.Geometry.Point)]


# ---------------------------------------------------------------- live update
# When anything changes in the Rhino document, mark this component to run again
# the next time Rhino is idle (never in the middle of a Grasshopper solution).
KEY = "solace_layers_watch_%s" % ghenv.Component.InstanceGuid


def unwatch():
    old = sc.sticky.pop(KEY, None)
    if old:
        for ev, h in old[1]:
            ev -= h


def watch():
    old = sc.sticky.get(KEY)
    if old and old[0] is ghenv.Component:
        return                                      # already watching for this component
    unwatch()                                       # a stale watcher from an earlier copy of the file
    state = {"dirty": False}
    comp = ghenv.Component

    names = set(n for n, _ in LAYERS)

    def changed(sender, e):
        # only react to the five plan layers, so baking results elsewhere doesn't rerun SOLACE
        try:
            idx = []
            for k in ("TheObject", "NewRhinoObject", "OldRhinoObject", "RhinoObject"):
                o = getattr(e, k, None)
                if o is not None:
                    idx.append(o.Attributes.LayerIndex)
            for k in ("OldAttributes", "NewAttributes"):
                a = getattr(e, k, None)
                if a is not None:
                    idx.append(a.LayerIndex)
            d = Rhino.RhinoDoc.ActiveDoc
            if any(0 <= i < d.Layers.Count and d.Layers[i].FullPath in names for i in idx):
                state["dirty"] = True
        except Exception:
            state["dirty"] = True

    def idle(sender, e):
        if comp.OnPingDocument() is None:            # component deleted or file closed: stop watching
            if sc.sticky.get(KEY, (None,))[0] is comp:
                unwatch()
            return
        if state["dirty"]:
            state["dirty"] = False
            comp.ExpireSolution(True)

    handlers = [(Rhino.RhinoDoc.AddRhinoObject, changed), (Rhino.RhinoDoc.DeleteRhinoObject, changed),
                (Rhino.RhinoDoc.ReplaceRhinoObject, changed), (Rhino.RhinoDoc.UndeleteRhinoObject, changed),
                (Rhino.RhinoDoc.ModifyObjectAttributes, changed), (Rhino.RhinoApp.Idle, idle)]
    for ev, h in handlers:
        ev += h
    sc.sticky[KEY] = (comp, handlers)


doc = Rhino.RhinoDoc.ActiveDoc
made = ensure_layers(doc)
rooms = curves(doc, "SOLACE_Rooms")
walls = curves(doc, "SOLACE_Walls")
windows = curves(doc, "SOLACE_Windows")
noise = points(doc, "SOLACE_Noise")
quiet = curves(doc, "SOLACE_Quiet")
watch()

info = "{} rooms, {} walls, {} windows, {} noise sources, {} quiet rooms".format(
    len(rooms), len(walls), len(windows), len(noise), len(quiet))
if made:
    info = "Made the SOLACE layers. Draw your plan on them. " + info
elif not rooms or not walls:
    info = "Draw rooms and walls on the SOLACE layers to start. " + info

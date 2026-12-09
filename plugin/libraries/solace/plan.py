"""The plan, read from the five SOLACE_ layers by name.

    SOLACE_Rooms    closed outline of each room
    SOLACE_Walls    wall lines, with gaps for doors
    SOLACE_Windows  a line on each window
    SOLACE_Noise    a point at each noisy thing
    SOLACE_Quiet    outline of each quiet room
"""
import Rhino
import scriptcontext as sc
import System.Drawing as SD

LAYERS = [("SOLACE_Rooms", (150, 150, 150)), ("SOLACE_Walls", (0, 0, 0)),
          ("SOLACE_Windows", (55, 138, 221)), ("SOLACE_Noise", (216, 90, 48)),
          ("SOLACE_Quiet", (29, 158, 117))]


class Plan(object):
    def __init__(self, rooms, walls, windows, noise, quiet, made=None):
        self.rooms, self.walls, self.windows, self.noise, self.quiet = rooms, walls, windows, noise, quiet
        self.made = made or []

    @property
    def ready(self):
        return bool(self.rooms and self.walls)

    @property
    def info(self):
        s = "{} rooms, {} walls, {} windows, {} noise sources, {} quiet rooms".format(
            len(self.rooms), len(self.walls), len(self.windows), len(self.noise), len(self.quiet))
        if self.made:
            return "Made the SOLACE layers. Draw your plan on them. " + s
        if not self.ready:
            return "Draw rooms and walls on the SOLACE layers to start. " + s
        return s


def ensure_layers(doc=None):
    """Create any missing SOLACE layer, with its colour. Returns the names it made."""
    doc = doc or Rhino.RhinoDoc.ActiveDoc
    made = []
    for name, rgb in LAYERS:
        if doc.Layers.FindByFullPath(name, -1) < 0:
            lay = Rhino.DocObjects.Layer()
            lay.Name = name
            lay.Color = SD.Color.FromArgb(*rgb)
            doc.Layers.Add(lay)
            made.append(name)
    return made


def _on_layer(doc, name):
    idx = doc.Layers.FindByFullPath(name, -1)
    if idx < 0:
        return []
    return [o for o in doc.Objects.FindByLayer(doc.Layers[idx]) or [] if not o.IsDeleted]


def read_plan(doc=None):
    """Everything on the five layers (creating them if needed)."""
    doc = doc or Rhino.RhinoDoc.ActiveDoc
    made = ensure_layers(doc)

    def crv(n):
        return [o.Geometry for o in _on_layer(doc, n) if isinstance(o.Geometry, Rhino.Geometry.Curve)]
    noise = [o.Geometry.Location for o in _on_layer(doc, "SOLACE_Noise")
             if isinstance(o.Geometry, Rhino.Geometry.Point)]
    return Plan(crv("SOLACE_Rooms"), crv("SOLACE_Walls"), crv("SOLACE_Windows"), noise, crv("SOLACE_Quiet"), made)


# ---------------------------------------------------------------- live update for Grasshopper
def watch(component):
    """Re-run this Grasshopper component when anything on the five layers changes.
    It runs at the next idle moment, never in the middle of a Grasshopper solution."""
    key = "solace_layers_watch_%s" % component.InstanceGuid

    def unwatch():
        old = sc.sticky.pop(key, None)
        if old:
            for ev, h in old[1]:
                ev -= h

    old = sc.sticky.get(key)
    if old and old[0] is component:
        return                                      # already watching for this component
    unwatch()                                       # a stale watcher from an earlier copy of the file
    state = {"dirty": False}
    names = set(n for n, _ in LAYERS)

    def changed(sender, e):
        # only the five plan layers, so drawing the results elsewhere doesn't rerun SOLACE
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
        if component.OnPingDocument() is None:       # component deleted or file closed: stop watching
            if sc.sticky.get(key, (None,))[0] is component:
                unwatch()
            return
        if state["dirty"]:
            state["dirty"] = False
            component.ExpireSolution(True)

    handlers = [(Rhino.RhinoDoc.AddRhinoObject, changed), (Rhino.RhinoDoc.DeleteRhinoObject, changed),
                (Rhino.RhinoDoc.ReplaceRhinoObject, changed), (Rhino.RhinoDoc.UndeleteRhinoObject, changed),
                (Rhino.RhinoDoc.ModifyObjectAttributes, changed), (Rhino.RhinoApp.Idle, idle)]
    for ev, h in handlers:
        ev += h
    sc.sticky[key] = (component, handlers)

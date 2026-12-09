#! python3
"""Install SOLACE in Rhino 8: run this once.

In Rhino type   _-RunPythonScript   and pick this file
(or drag the file onto the Rhino window and choose "Run").

It adds a small SOLACE toolbar with two buttons, and two commands you can type:
    SOLACE        one click: makes the layers, or analyses the plan you drew on them
    SolacePanel   the live version: SOLACE.gh with its sliders in Rhino's Remote Control Panel
They point at this folder, so keep the SOLACE_repo folder where it is (or run this again after moving it).
"""
import os
import shutil

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
COMMANDS = {
    "SOLACE": os.path.join(HERE, "solace.py"),
    "SolacePanel": os.path.join(HERE, "solace_panel.py"),
}

aliases = Rhino.ApplicationSettings.CommandAliasList
for name, path in COMMANDS.items():
    macro = '! _-RunPythonScript "{}"'.format(path)
    if aliases.IsAlias(name):
        aliases.SetMacro(name, macro)
    else:
        aliases.Add(name, macro)
    print("SOLACE: added the command {}  ->  {}".format(name, path))

# ---- the toolbar: a copy of rhino/SOLACE.rui in Rhino's own UI folder (Rhino saves toolbar
# positions into the file, so the copy keeps the repository clean)
src = os.path.normpath(os.path.join(HERE, "..", "rhino", "SOLACE.rui"))
dst_dir = os.path.join(os.environ.get("APPDATA", HERE), "McNeel", "Rhinoceros", "8.0", "UI")
dst = os.path.join(dst_dir, "SOLACE.rui")
files = Rhino.RhinoApp.ToolbarFiles
old = files.FindByName("SOLACE", True)
if old is not None:
    old.Close(False)
try:
    os.makedirs(dst_dir, exist_ok=True)
    shutil.copyfile(src, dst)
    tb = files.Open(dst)
except Exception as ex:
    tb = None
    print("SOLACE: couldn't copy the toolbar ({}); opening it from the repository instead.".format(ex))
if tb is None:
    tb = files.Open(src)
if tb is not None:
    # Rhino 8 shows a toolbar through Options > Toolbars (the library is named after the file)
    lib = os.path.splitext(os.path.basename(tb.Path or dst))[0]
    Rhino.RhinoApp.RunScript('_-Options _Toolbars _Toolbar "{0}" _Show "SOLACE" _Yes _Enter _Enter _Enter'
                             .format(lib), False)
    print("SOLACE: added the SOLACE toolbar (left click SOLACE: analyse; right click: live sliders).")
else:
    print("SOLACE: couldn't open the toolbar; the typed commands still work.")

print("SOLACE is installed. Click SOLACE (or type it) to start: it makes the five SOLACE layers; draw your plan on them "
      "and type SOLACE again. Type SolacePanel for live sliders.")

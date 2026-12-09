#! python3
"""SOLACE panel: the live version, with sliders inside Rhino and no Grasshopper canvas.

Run it with the SolacePanel alias (set up by install_solace.py), or
    _-RunPythonScript "path\\to\\SOLACE_repo\\scripts\\solace_panel.py"

It opens gh/SOLACE.gh in Grasshopper (once), hides the canvas and opens the
Remote Control Panel, where the SOLACE settings are laid out. The map updates
live as you drag a slider or move anything on the SOLACE layers.
To see the canvas again: type Grasshopper.
"""
import os

import Rhino
import System

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
GH_FILE = os.path.normpath(os.path.join(HERE, "..", "gh", "SOLACE.gh"))


def open_solace():
    gh = Rhino.RhinoApp.GetPlugInObject("Grasshopper")
    if gh is None:
        print("SOLACE: Grasshopper isn't available. Type Grasshopper once, then run SolacePanel again.")
        return False
    gh.LoadEditor()
    import Grasshopper as G
    already = None
    for d in G.Instances.DocumentServer:
        if d.FilePath and os.path.normcase(os.path.normpath(d.FilePath)) == os.path.normcase(GH_FILE):
            already = d
    if already is None:
        if not gh.OpenDocument(GH_FILE):
            print("SOLACE: couldn't open " + GH_FILE)
            return False
    elif G.Instances.ActiveCanvas is not None:
        G.Instances.ActiveCanvas.Document = already
    gh.HideEditor()
    return True


def show_remote_panel():
    t = System.Type.GetType("Grasshopper.GUI.RemotePanel.RemoteControlPanel, Grasshopper")
    if t is None:
        return False
    Rhino.UI.Panels.OpenPanel(t.GUID)
    return True


if open_solace():
    if show_remote_panel():
        print("SOLACE: settings are in the Remote Control Panel. Draw or edit on the SOLACE layers "
              "and the map updates. Type Grasshopper to see the full canvas.")
    else:
        print("SOLACE: open the Remote Control Panel from Grasshopper's View menu.")

# SOLACE: Grasshopper setup, step by step

> **Note:** this guide describes the first version of SOLACE, where the code was pasted into
> Grasshopper Script components. SOLACE is now a Rhino plugin with its own components (see the
> README). The code this guide refers to now lives in the `solace` library:
> `srcs/light_sight_1_analysis.py` → `plugin/libraries/solace/light.py`,
> `srcs/sound_refuge.py` → `sound.py`, `srcs/light_sight_2_visuals.py` → `visuals.py`.
> The old files are in the git history.


## Quick start (2 minutes): open the ready-made file
1. In Rhino 8, open **`gh/SOLACE_test_plans.3dm`**. It holds the original plan and the improved plan.
2. Type `Grasshopper`, then *File → Open* **`gh/SOLACE.gh`**.

It contains the full chain for **both** plans: Geometry Pipelines → 1 Light & Sight → B Sound & Refuge → 2 Visuals. It also has one shared set of sliders, the presets, the legend, the previews and colour-coded groups. The improved plan appears 20 m to the right of the original.

> **Rebuild from scratch:** open an empty Rhino file, type `ScriptEditor`, open `scripts/build_grasshopper_file.py` and press Run. The builder draws both plans, builds the definition, runs it and saves `gh/SOLACE.gh`. Its check results go to `gh/build_report.txt`. Re-run it after changing any file in `srcs/`, because the script components hold a copy of the code.

The rest of this guide explains how to build the same thing by hand.

---

About **45 minutes** to build by hand. When you're done, your canvas will have this chain:

```
 Geometry Pipelines          COMPONENT 1               PERSON B                 COMPONENT 2
 (SOLACE_ layers)  ───────►  Light & Sight   ───────►  Sound & Refuge  ───────► Visuals ───► Rhino viewport
                             analysis                                            heatmap, landscape,
                             pts, nu, nv, inside,      score, warnings,          contours, warnings,
                             exposure, glare           noise_load, escape        walls3d, legend
```

| Component | Code file | Owner |
|---|---|---|
| 1 Light & Sight analysis | `srcs/light_sight_1_analysis.py` | Person A |
| B Sound & Refuge | `srcs/sound_refuge.py` | Person B |
| 2 Visuals | `srcs/light_sight_2_visuals.py` | Person A |

---

## Part 0: Prepare the Rhino file (5 min)
1. Open **Rhino 8** with a new, empty file in **metres**.
2. Type `ScriptEditor`, open `scripts/build_test_plan.py`, and press **Run** (▶). **Run it only once.**
3. Do the same with `scripts/build_improved_plan.py`. The improved plan appears **20 m to the right**, on the `SOLACE_*_v2` layers.
4. *(Recommended)* Give each room a name: select a room curve on `SOLACE_Rooms`, then *Properties → Name* (for example *Hall*, *Room A*). For those names to reach the room report, set the `rooms` input of component B to the **Guid** type hint (Part 3). Otherwise the report shows "Room 1…5".
5. Open Grasshopper (`Grasshopper`). Use `gh/SOLACE_GH File.gh` if it already contains components 1 and 2; otherwise start a new file. Save it in the `gh` folder.

### How to make a script component (you'll do this 3 times)
1. Double-click an empty spot on the canvas, type **`Python 3 Script`**, and press Enter.
2. **Add or remove inputs and outputs:** zoom in on the component until the **⊕ / ⊖** icons appear, then click them.
3. **Rename:** right-click an input or output, click its name at the top of the menu, and type. **Use exactly the names in the tables below.**
4. **Type hint and access:** right-click an input → **Type hint** → choose the type; then choose **List Access** or **Item Access** in the same menu.
5. **Paste the code:** double-click the component to open the editor, replace everything with the `.py` file, then close the editor and keep the changes.
6. Keep the default **`out`** output on every component. It shows errors.

> If a script ever looks out of date, open its editor, paste the latest file from the repo and press F5. Script components don't update from the repo automatically.

---

## Part 1: Read the layers (5 min)
Make **5 Geometry Pipeline** components (*Params → Geometry → Geometry Pipeline*). Double-click each one to set its filters:

| Name the pipeline | Layer filter | Type filter |
|---|---|---|
| `Rooms` | `SOLACE_Rooms` | Curves |
| `Walls` | `SOLACE_Walls` | Curves |
| `Windows` | `SOLACE_Windows` | Curves |
| `Noise` | `SOLACE_Noise` | Points |
| `Quiet` | `SOLACE_Quiet` | Curves |

Pipelines update by themselves when you edit the drawing in Rhino.

---

## Part 2: Component 1, Light & Sight analysis (8 min)
**Code:** `srcs/light_sight_1_analysis.py`

| Input | Type hint | Access | Connect to |
|---|---|---|---|
| `rooms` | Curve | **List** | Rooms pipeline |
| `walls` | Curve | **List** | Walls pipeline |
| `windows` | Curve | **List** | Windows pipeline |
| `spacing` | float | Item | **Number Slider** 0.25–2, set to **1.0** (0.5 for the final renders) |
| `rays` | int | Item | **Number Slider** (integer) 8–72, set to **24** |

**Outputs:** `pts`, `nu`, `nv`, `inside`, `exposure`, `glare`, `info`

**Check:** a **Panel** on `info` shows `grid 15 x 10 = 150 pts, 150 inside, 13 wall segments, 4 windows.`

---

## Part 3: Component B, Sound & Refuge (12 min)
**Code:** `srcs/sound_refuge.py`

| Input | Type hint | Access | Connect to |
|---|---|---|---|
| `pts` | Point3d | **List** | component 1 → `pts` |
| `nu` | int | Item | component 1 → `nu` |
| `nv` | int | Item | component 1 → `nv` |
| `inside` | bool | **List** | component 1 → `inside` |
| `exposure` | float | **List** | component 1 → `exposure` |
| `glare` | float | **List** | component 1 → `glare` |
| `rooms` | Curve (or **Guid** to get room names; switch back to Curve if it errors) | **List** | Rooms pipeline |
| `walls` | Curve | **List** | Walls pipeline |
| `noise` | Point3d | **List** | Noise pipeline |
| `quiet` | Curve | **List** | Quiet pipeline |
| `preset` | str | Item | **Value List** (see below) |
| `w_exposure` | float | Item | **Number Slider** 0–3, set to **1** |
| `w_glare` | float | Item | **Number Slider** 0–3, set to **1** |
| `w_noise` | float | Item | **Number Slider** 0–3, set to **1** |
| `w_escape` | float | Item | **Number Slider** 0–3, set to **1** |
| `half_dist` | float | Item | **Number Slider** 0.5–10, set to **3** (noise is half as loud at this distance) |
| `wall_pass` | float | Item | **Number Slider** 0–1, set to **0.40** (share of noise through one wall) |
| `far_walk` | float | Item | **Number Slider** 5–50, set to **20** (this walk counts as escape = 1) |
| `warn_score` | float | Item | **Number Slider** 0–1, set to **0.50** |
| `warn_dist` | float | Item | **Number Slider** 0–20, set to **6** |

**Outputs:** `noise_load`, `escape`, `escape_m`, `score`, `warnings`, `report`, `mean_score`, `info`

**Value List for `preset`:** double-click the Value List and replace its contents with:
```
"Sliders" = ""
"Balanced" = "balanced"
"Noise sensitive" = "noise_sensitive"
"Light sensitive" = "light_sensitive"
"Needs refuge" = "needs_refuge"
```
"Sliders" means the 4 weight sliders are used.

**Check:**
- A Panel on `info` shows `Sound & Refuge (custom 1.0/1.0/1.0/1.0): mean load 0.31, … warning points, 2 noise sources, 1 quiet rooms.`
- A Panel on `report` lists the rooms, worst first.
- If `info` ends with **PROBLEM: …**, a pipeline isn't connected.

---

## Part 4: Component 2, Visuals (10 min)
**Code:** `srcs/light_sight_2_visuals.py`

**Required inputs:**

| Input | Type hint | Access | Connect to |
|---|---|---|---|
| `pts` | Point3d | **List** | component 1 → `pts` |
| `nu` | int | Item | component 1 → `nu` |
| `nv` | int | Item | component 1 → `nv` |
| `inside` | bool | **List** | component 1 → `inside` |
| `exposure` | float | **List** | component 1 → `exposure` |
| `glare` | float | **List** | component 1 → `glare` |
| `score` | float | **List** | component B → `score` |
| `warnings` | bool | **List** | component B → `warnings` |

**Optional inputs.** Add them for the full look; the script works without them.

| Input | Type hint | Access | Connect to |
|---|---|---|---|
| `walls` | Curve | **List** | Walls pipeline (walls become clean gaps in the heatmap) |
| `noise_load` | float | **List** | component B → `noise_load` |
| `escape` | float | **List** | component B → `escape` |
| `show` | int | Item | **Value List** (see below) |
| `vmax` | float | Item | **Number Slider** 0.3–1, set to **0.70** (**keep it the same for before and after**) |
| `height` | float | Item | **Number Slider** 0–8, set to **4** |
| `contour` | float | Item | **Number Slider** 0–1, set to **0.25** (0 = no contour lines) |

**Outputs:** `mesh`, `landscape`, `contours`, `circles`, `rings`, `beacons`, `walls3d`, `legend_colors`, `legend_tags`, `info`

**Value List for `show`:**
```
"Sensory load" = 0
"Visual exposure" = 1
"Glare" = 2
"Noise" = 3
"Escape distance" = 4
```

---

## Part 5: Make it look good (5 min)
1. **Turn off the preview** of the pipelines, component 1 and component B: select them and press `Ctrl+Q`. Only the visuals should show.
2. **Show either the flat plan or the 3D landscape:** turn off the preview of whichever one you're not using.
   - Flat plan: `mesh` + `circles`
   - 3D landscape: `landscape` + `rings` + `beacons` + `contours` + `walls3d`

   On component 2, right-click the outputs you want hidden and untick **Preview**.
3. **Custom Preview** (*Display → Preview → Custom Preview*): use one for each of the following, with a **Colour Swatch** connected to its `M` input:

| Geometry | Colour |
|---|---|
| `walls3d` | dark grey, alpha about 60 (see-through) |
| `rings` + `beacons` | deep violet |
| `contours` | white, slightly transparent |

4. **Legend:** *Display → Legend*. Connect `legend_colors` → **C** and `legend_tags` → **T**.
5. **Rhino viewport:** use the **Arctic** or **Rendered** display mode with a white background. Grasshopper's mesh colours show in both.
6. **Grid:** set `spacing` to **0.5** for the final screenshots and video (smoother, and still under a second).

---

## Part 6: Before and after, side by side (5 min)
1. Drag a window around everything except the Rhino-side settings, then press `Ctrl+C` and `Ctrl+V` to copy the whole chain.
2. In the copy, double-click each pipeline and change its layer to the `_v2` version (`SOLACE_Rooms_v2`, `SOLACE_Walls_v2`, and so on).
3. Both plans now show next to each other in Rhino: the original at x = 0–15 and the improved one at x = 20–35.
4. Put a Panel on `mean_score` of each component B for the slide numbers. At 0.5 m spacing, expect about **0.31 → 0.25**.

> Use the same slider values in both copies. The quickest way is to connect both component Bs (and both visuals components) to **one** shared set of sliders.

---

## Part 7: Tidy the canvas for the presentation (3 min)
Select each set of components, press `Ctrl+G` to group it, then right-click the group to name and colour it:

| Group | Colour |
|---|---|
| **INPUT** (pipelines) | lavender grey |
| **A: LIGHT & SIGHT** (component 1) | peach |
| **B: SOUND & REFUGE** (component B and its sliders) | aqua |
| **VISUALS** (component 2, previews, legend) | pink |

This canvas then doubles as your **system architecture** slide.

---

## Shots for the video
1. Top view of the **original plan heatmap**. Change `show` from 1 to 4 to show each measure, then back to 0 for the combined score.
2. Move **`w_noise`** from 0 to 3, then set the **preset** to *Noise sensitive*: the hall and Room B turn pink and magenta.
3. Switch to the **3D landscape** and orbit slowly. The warning beacons rise from the peaks.
4. **Before and after** side by side: the peaks shrink and the warnings drop from about 29 to 13.
5. **Live edit:** in Rhino, drag a noise point or a wall on `SOLACE_Walls`. The heatmap updates straight away.

---

## If something goes wrong
| What you see | Fix |
|---|---|
| `name 'xyz' is not defined` | An input is missing or misspelled. Compare it with the tables above. |
| Only one value or one point comes through | That input is on **Item Access**. Set it to **List Access**. |
| Component B: `List lengths do not match the grid` | `pts`, `inside`, `exposure` or `glare` isn't connected from the **same** component 1. |
| Visuals: `Preview colours (average of exposure and glare)` | `score` from component B isn't connected. |
| `'noise' is not connected` | `show` is set to 3 or 4, but the `noise_load` or `escape` input is missing. |
| Escape is 1 everywhere | The Quiet pipeline isn't connected, or a room has no door gap in its walls. |
| Very slow | Use `spacing` 1.0 and `rays` 16 while working. |
| Everything is drawn twice | `build_test_plan.py` was run twice. Undo, or delete the duplicates. |

# SOLACE

**Sensory Overload Layout Analysis for Calm Environments**

SOLACE is a Rhino 8 / Grasshopper tool that maps **sensory load** across a floor plan,
seen from the point of view of a neurodivergent user (autistic people, people with ADHD,
sensory processing differences). You draw a plan, and SOLACE tells you where it is too
open, too bright, too loud, or too far from a place to retreat to. You can see it as a
heatmap, as a 3D "sensory landscape", and as a room-by-room report.

Then you change the plan and see whether it got calmer.

| Original plan | Improved plan |
|---|---|
| ![original](docs/img/plan_original.svg) | ![improved](docs/img/plan_improved.svg) |
| mean load **0.31**, **29** warning points | mean load **0.25**, **13** warning points |

![legend](docs/img/legend.svg)

---

## Why

Guidance like **PAS 6463:2022** (*Design for the mind: neurodiversity and the built
environment*) and the **ASPECTSS** design index describe what makes a space
overwhelming: large exposed areas, glare, noise, and no way to escape to somewhere
quiet. That guidance is written down as checklists, and checklists are applied once,
at the end, by someone reading drawings.

SOLACE turns that guidance into something you can **see while you design**. It doesn't
diagnose anyone, and it doesn't replace talking to the people who will use the
building. It's a sketching aid that makes an invisible quality of a plan visible early
enough to change it.

## Objectives and goals

1. **Measure** four sensory factors from plain plan geometry: rooms, walls, windows,
   noise sources and quiet rooms.
2. **Combine** them into one 0 to 1 score, with weights that can reflect different
   sensory profiles (noise-sensitive, light-sensitive, needs refuge).
3. **Flag** the places that matter most: high load *and* far from a quiet room.
4. **Show** the result in a way a designer reads at a glance: heatmap, 3D landscape,
   warning beacons, and a ranked room report.
5. **Compare** design options with the same fixed scale, so "calmer" is a real number.

## How it works

SOLACE puts a grid of points over the plan and scores every point on four measures.
1 always means *more* load.

| Measure | Question it answers | How it is computed | Scale |
|---|---|---|---|
| **Visual exposure** | How much space can I see from here? | 24 rays cast to the walls, area of the visible polygon (isovist) | area / 150 m², max 1 |
| **Glare** | How close am I to bright windows? | each window adds its length ÷ (1 + distance²) | g / 2, max 1 |
| **Noise** | How loud is it here? | each source fades with distance (half at 3 m); each wall in between lets 40 % through | sum, max 1 |
| **Escape** | How far is the nearest quiet room? | real walking distance around walls (Dijkstra on the grid, 8 neighbours) | metres / 20, max 1 |

**Score** = weighted mean of the four:

| Preset | exposure | glare | noise | escape |
|---|---|---|---|---|
| `balanced` | 1 | 1 | 1 | 1 |
| `noise_sensitive` | 0.5 | 0.5 | 3 | 1 |
| `light_sensitive` | 1.5 | 3 | 0.5 | 1 |
| `needs_refuge` | 0.5 | 0.5 | 1 | 3 |

Or set **who it is for** to 0 and use the four weight sliders.

**Warning** = a point where score ≥ 0.50 **and** the nearest quiet room is more than
6 m away. These are the places where someone who is overloaded has nowhere close to go.

| Visual exposure | Glare | Noise | Escape |
|---|---|---|---|
| ![](docs/img/layer_visual_exposure.svg) | ![](docs/img/layer_glare.svg) | ![](docs/img/layer_noise.svg) | ![](docs/img/layer_escape_distance.svg) |

## System architecture

SOLACE is a **Rhino 8 plugin**. All the analysis lives in one Python library, `solace`
([plugin/libraries/solace](plugin/libraries/solace)). The Grasshopper components and the SOLACE
command are thin front ends that call it, so they always give the same numbers.

```
Rhino layers            solace library                                       front ends
------------            --------------                                       ----------
SOLACE_Rooms   ─┐                                                           SOLACE command (window)
SOLACE_Walls   ─┤  plan.py ──► light.py ──grid──► sound.py ──result──► visuals.py   Grasshopper components:
SOLACE_Windows ─┤  read the    grid, exposure,    noise, walk to a     map, 3D,      SOLACE Plan, Light & Sight,
SOLACE_Noise   ─┤  five layers glare (Ugo)        quiet room, score,   contours,     Sound & Refuge, Visuals
SOLACE_Quiet   ─┘                                 warnings (Akanksha)  warnings     SolacePanel (live sliders)
```

| Module | What it does | Main function |
|---|---|---|
| `plan.py` | reads the five `SOLACE_` layers by name; reruns Grasshopper when they change | `read_plan()`, `watch(component)` |
| `light.py` | grid over the rooms, visual exposure (24-ray isovist), glare | `light_and_sight(rooms, walls, windows, spacing, rays)` → `Grid` |
| `sound.py` | noise through walls, shortest walk to a quiet room, weighted score, warnings, room report | `sound_and_refuge(grid, walls, noise, quiet, rooms, who, ...)` → `Result` |
| `visuals.py` | coloured mesh, 3D landscape, contours, warning circles/beacons, legend | `make_visuals(result, walls, show, ...)` |
| `app.py` | the SOLACE window and drawing the result in Rhino | `open_window()`, `run()` |

In Grasshopper two wires carry everything: **grid** (Light & Sight → Sound & Refuge) and
**result** (Sound & Refuge → Visuals), instead of the earlier six-list bundle.

**Data contract** (shared by all three components, so they can be developed separately):

- grid index `i = v * nu + u`, row by row from the bottom-left
- every list has one value per grid point; points outside rooms stay in the list with value 0
- fixed 0 to 1 scaling, 1 = more load, so two plans can be compared directly
- the visuals use a fixed colour scale (full colour = 0.70) and a 5-stop palette:
  periwinkle → aqua → peach → pink → magenta

![3D sensory landscape](docs/img/landscape_original.svg)

*3D sensory landscape of the original plan: height and colour = load, walls 3 m, violet
beacons = warnings.*

## Quick start

You need **Rhino 8** (Windows).

### Install (once)

1. Download [`dist/solace-0.2.9839+21263-rh8-any.yak`](dist/).
2. Install it: **drag the `.yak` file onto the Rhino window**, then restart Rhino.
3. Rhino now has a **SOLACE toolbar** (commands `SOLACE` and `SolacePanel`) and Grasshopper
   has a **SOLACE** tab with four components. The plugin also brings `SOLACE.gh` and the test plan.

To remove it: Rhino's **Package Manager** (`_PackageManager`) → Installed → SOLACE → Uninstall.

### How to use it

**1. Draw your plan.** Click **SOLACE** in an empty file: it creates the five layers below.
Draw on them, in metres.

| Layer | What to draw |
|---|---|
| `SOLACE_Rooms` | one closed polyline per room |
| `SOLACE_Walls` | wall centre lines; leave gaps for doors |
| `SOLACE_Windows` | a line along each window |
| `SOLACE_Noise` | a point at each noise source (plant room, street, café…) |
| `SOLACE_Quiet` | one closed polyline per quiet room |

**2. Click SOLACE again.** The **SOLACE window** opens. It says what it found on the layers,
and has three dropdowns: **Who is it for?** (Balanced, Noise sensitive, Light sensitive, Needs
refuge), **Show** (sensory load, exposure, glare, noise, walk to a quiet room) and **View**
(flat map or 3D landscape). Press **Run**. SOLACE draws on the **SOLACE results** layer:

- **Map**: the coloured sensory map
- **Warnings**: violet circles where it is busy *and* far from a quiet room
- **Room scores**: each room's mean load
- **3D landscape**: the same map raised in 3D

and the window shows the mean load, the number of warning spots and every room, worst first.
After the first run, changing a dropdown redraws straight away.

**3. Change the plan and press Run again.** The old result is replaced, so you can try
a design move and compare. `Ctrl+Z` undoes a run.

### Live sliders (optional)

Click **SolacePanel**, or **Live sliders...** in the window. It opens `SOLACE.gh` in the background and shows the
**Remote Control Panel** with four settings: who it is for, noise weight, how far is too far
from a quiet room, and what to show. The map updates as you drag a slider *or* edit the
drawing; there is nothing to connect. Type `Grasshopper` to see the full canvas.

### Try it on the test plan

Open `gh/SOLACE_test_plans.3dm` and click **SOLACE**, then **Run**. The original plan is on the `SOLACE_`
layers; an improved version is on the `SOLACE_*_v2` layers. To analyse the improved one,
delete the objects on the `SOLACE_` layers and move the `_v2` objects onto them
(or rename the layers).

### The Grasshopper file

Drag the four components from the **SOLACE** tab, or open `gh/SOLACE.gh`, which reads left to
right: **SOLACE Plan** (reads the five layers by name, and updates when you draw) →
**SOLACE Light & Sight** → **SOLACE Sound & Refuge** → **SOLACE Visuals**. Each has its own
sliders next to it. There is no code on the canvas. What every wire and slider does, and why:
**[docs/WHAT_LINKS_TO_WHAT.md](docs/WHAT_LINKS_TO_WHAT.md)**.

### Building the plugin (developers)

1. Edit the library in `plugin/libraries/solace/`.
2. If the components changed, run `plugin/make_project.py` in Rhino (`_-RunPythonScript`): it
   writes `plugin/components/SOLACE_components.gh` and `plugin/SOLACE.rhproj`, keeping the
   component ids.
3. Build: `"C:\Program Files\Rhino 8\System\RhinoCode.exe" project build plugin\SOLACE.rhproj`
   → `plugin/build/rh8/` (`.rhp`, `.gha`, `.rui`, `.yak`). Copy the `.yak` to `dist/`.
4. `scripts/build_grasshopper_file.py` rebuilds `gh/SOLACE.gh` (and its copy in
   `plugin/Shared/`) from the plugin components.

## Results on the test plans

A 15 × 10 m plan (`scripts/build_test_plan.py`) with five rooms, a corridor and a hall,
two noise sources and one quiet room. The improved version (`scripts/build_improved_plan.py`)
widens a door, moves one noise source away, adds a second quiet room, and shortens the
hall window.

Tested inside Rhino 8.35, balanced weights, 1 m grid:

| | Original | Improved |
|---|---|---|
| mean load | 0.31 | **0.25** (−18 %) |
| warning points | 29 | **13** (−55 %) |
| worst room | Hall, mean 0.40 | Room B, mean 0.35 |

The improved plan doesn't remove the load everywhere: it puts a quiet room within reach
of the places that are still busy. That's exactly what the warnings measure.

## Repository

```
plugin/                      the SOLACE Rhino 8 plugin (Script Editor project)
  SOLACE.rhproj              project: commands, components, library, shared files
  make_project.py            writes the components file and SOLACE.rhproj
  libraries/solace/          the analysis library (plan, light, sound, visuals, app)
  commands/                  SOLACE.py (window), SolacePanel.py (live sliders)
  components/                SOLACE_components.gh: the four Grasshopper components
  Shared/                    SOLACE.gh and the test plan, installed with the plugin
dist/
  solace-0.2.*.yak           the plugin, ready to install (drag onto Rhino)
gh/
  SOLACE.gh                  ready-made Grasshopper file using the SOLACE components
  SOLACE_test_plans.3dm      the two test plans on SOLACE_* layers
  SOLACE_GH File.gh          first version (hand-referenced curves)
srcs/
  light_sight.py             early version of Light & Sight (one script)
scripts/
  build_test_plan.py         draws the original test plan
  build_improved_plan.py     draws the improved plan (+20 m in x, *_v2 layers)
  build_grasshopper_file.py  builds SOLACE.gh from the plugin components
docs/
  GRASSHOPPER_SETUP.md       the original paste-in setup (before the plugin)
  WHAT_LINKS_TO_WHAT.md      every wire and slider, and why it is there
  img/                       images in this README
```

## Limits

SOLACE is a design-stage indicator, not a simulation or a diagnosis.

- **2D only.** It works on a plan. Ceiling height, double-height spaces and stairs are ignored.
- **Simple physics.** Noise is a distance falloff with a fixed loss per wall, not acoustics:
  no reverberation, materials, or frequency. Glare is window size and distance only; it ignores
  walls in between, orientation, sun, time of day, and artificial light.
- **No other senses yet.** Smell, temperature, vibration, crowding and movement of people are
  not measured.
- **The thresholds are ours.** The scales (150 m², 20 m, 0.50, 6 m) and the presets are
  reasonable starting values, not values validated with neurodivergent users.
  Sensory profiles differ a lot from person to person.
- **Grid resolution.** Results depend on grid spacing; 0.5 to 1 m works for room-scale plans.
  Very large plans at a fine grid get slow (escape distance is the costliest part).
- **Rooms are numbered, not named,** in the report unless the room curves carry a Rhino object name.

## Next steps

- Test the scores against how neurodivergent people actually rate real spaces.
- Add crowding (from occupancy) and artificial light.
- Suggest fixes automatically: where a quiet room or a wall would lower the load most.
- Multi-floor plans and sections.

## Team

IAAC MaAI, Computational Design.

| | Part | Built |
|---|---|---|
| **Ugo** ([@ugomegwa](https://github.com/ugomegwa)) | Person A: Light & Sight | grid and isovist analysis (exposure, glare), first visuals component, test plans |
| **Akanksha** ([@Akonkshi](https://github.com/Akonkshi)) | Person B: Sound & Refuge | noise and escape analysis, combined score and presets, warnings, room report, improved visuals (3D landscape, contours, beacons, wall gaps), the complete Grasshopper file and setup guide |

## References

- BSI (2022). *PAS 6463:2022 Design for the mind: Neurodiversity and the built environment.*
- Mostafa, M. (2014). Architecture for autism: autism ASPECTSS™ in school design.
  *International Journal of Architectural Research*, 8(1).
- Appleton, J. (1975). *The Experience of Landscape* (prospect–refuge theory).
- Benedikt, M. (1979). To take hold of space: isovists and isovist fields.
  *Environment and Planning B*, 6(1).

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

Or leave the preset empty and use the four weight sliders.

**Warning** = a point where score ≥ 0.50 **and** the nearest quiet room is more than
6 m away. These are the places where someone who is overloaded has nowhere close to go.

| Visual exposure | Glare | Noise | Escape |
|---|---|---|---|
| ![](docs/img/layer_visual_exposure.svg) | ![](docs/img/layer_glare.svg) | ![](docs/img/layer_noise.svg) | ![](docs/img/layer_escape_distance.svg) |

## System architecture

Three Python 3 Script components in a chain, fed from Rhino layers:

```
Rhino layers                      Grasshopper
------------                      -----------
SOLACE_Rooms   ─┐
SOLACE_Walls   ─┼─► [1] Light & Sight ──pts, nu, nv, inside,──► [B] Sound & Refuge ──score, warnings,──► [2] Visuals ──► heatmap mesh
SOLACE_Windows ─┘     analysis           exposure, glare            noise, escape,       noise, escape          3D landscape
SOLACE_Noise   ───────────────────────────────────────────►         report                                     contours
SOLACE_Quiet   ───────────────────────────────────────────►                                                    warning rings + beacons
                                                                                                                3D walls, legend
```

| Component | File | Inputs | Outputs |
|---|---|---|---|
| **1 Light & Sight** | `srcs/light_sight_1_analysis.py` | rooms, walls, windows, spacing, rays | pts, nu, nv, inside, exposure, glare, info |
| **B Sound & Refuge** | `srcs/sound_refuge.py` | the 6 above + rooms, walls, noise, quiet, preset, 4 weights, half_dist, wall_pass, far_walk, warn_score, warn_dist | noise_load, escape, escape_m, score, warnings, report, mean_score, info |
| **2 Visuals** | `srcs/light_sight_2_visuals.py` | pts, nu, nv, inside, exposure, glare, score, warnings (+ optional walls, noise_load, escape, show, vmax, height, contour) | mesh, landscape, contours, circles, rings, beacons, walls3d, legend_colors, legend_tags, info |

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

You need **Rhino 8** (Grasshopper's Python 3 Script component).

1. Open `gh/SOLACE_test_plans.3dm` in Rhino.
2. Type `Grasshopper` and open `gh/SOLACE.gh`.
3. The canvas reads left to right: **0 The plan** (five geometry params) → **1 Light & Sight**
   → **B Sound & Refuge** → **2 Visuals**. Each part has its own sliders next to it.
4. To analyse the improved plan (or your own), right-click each geometry param >
   **Set Multiple Curves / Points** and pick the new objects.

What every wire and slider does, and why: **[docs/WHAT_LINKS_TO_WHAT.md](docs/WHAT_LINKS_TO_WHAT.md)**.

To rebuild everything from scratch (both plans and the whole Grasshopper file), run
`scripts/build_grasshopper_file.py` in Rhino with `_-RunPythonScript`.

To build it by hand, component by component, follow
**[docs/GRASSHOPPER_SETUP.md](docs/GRASSHOPPER_SETUP.md)**.

### Using your own floor plan

Draw on these layers (names must match, closed polylines where it says so):

| Layer | What to draw |
|---|---|
| `SOLACE_Rooms` | one closed polyline per room |
| `SOLACE_Walls` | wall centre lines; leave gaps for doors |
| `SOLACE_Windows` | a line along each window |
| `SOLACE_Noise` | a point at each noise source (plant room, street, café…) |
| `SOLACE_Quiet` | one closed polyline per quiet / refuge room |

Then set the five geometry params in the Grasshopper file to your objects. The units are
metres.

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
gh/
  SOLACE.gh                  ready-made Grasshopper file (one plan, full chain, left to right)
  SOLACE_test_plans.3dm      the two test plans on SOLACE_* layers
  SOLACE_GH File.gh          first version (hand-referenced curves)
srcs/
  light_sight_1_analysis.py  component 1: grid, exposure, glare
  sound_refuge.py            component B: noise, escape, score, warnings, report
  light_sight_2_visuals.py   component 2: heatmap, 3D landscape, contours, warnings, legend
  light_sight.py             components 1 + 2 in one script (early version)
scripts/
  build_test_plan.py         draws the original test plan
  build_improved_plan.py     draws the improved plan (+20 m in x, *_v2 layers)
  build_grasshopper_file.py  builds SOLACE.gh and SOLACE_test_plans.3dm from scratch
docs/
  GRASSHOPPER_SETUP.md       step-by-step setup, video shot list, troubleshooting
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

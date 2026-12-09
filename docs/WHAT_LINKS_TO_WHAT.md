# SOLACE: what links to what, and why

`gh/SOLACE.gh` reads left to right in four groups, one SOLACE plugin component each (no code on the canvas). Every wire is listed below with the reason it exists.

```
 0 THE PLAN          1 LIGHT & SIGHT         B SOUND & REFUGE          2 VISUALS
 (reads 5 layers)    (Ugo)                   (Akanksha)                (both)

 Rooms   ──┬──────►  rooms                    rooms  (room report)
 Walls   ──┼──────►  walls  ───────────────►  walls  ───────────────►  walls
 Windows ──┼──────►  windows
 Noise   ──┼─────────────────────────────►    noise
 Quiet   ──┴─────────────────────────────►    quiet
                     spacing, rays (sliders)
                          │
                          ▼
                     grid ──────────────────► grid
                     (points, exposure,
                      glare in one wire)      result ──────────────────► result
                                              (score, warnings, noise,   ──► coloured map, 3D,
                                               walk, report in one wire)     contours, beacons, legend
```

## 0 THE PLAN: read from the five layers

The **SOLACE Plan** component (from the SOLACE tab) has no inputs. It collects everything on the five `SOLACE_` layers by name, creates the layers if they are missing, and runs again by itself whenever something on those layers is drawn, moved or deleted. Its `info` panel says what it found.

| Output | What is in it | Goes to | Why |
|---|---|---|---|
| Rooms | closed outline of each room | 1 rooms, B rooms | 1 puts grid points only inside rooms. B uses them for the per-room report. |
| Walls | wall lines, with gaps for doors | 1, B, 2 | 1: walls stop the sight lines. B: walls block noise and you have to walk around them. 2: draws the walls in 3D. |
| Windows | a line on each window | 1 | Only glare needs windows. |
| Noise | a point on each loud thing | B | Where the noise comes from. |
| Quiet | outline of each quiet room | B | Where the escape walk ends. |

To use another plan: draw it on the `SOLACE_` layers; nothing to pick. The test file also has the improved plan on the `*_v2` layers, 20 m to the right: move those objects onto the `SOLACE_` layers (or rename the layers) to analyse it.

## 1 LIGHT & SIGHT

| Input | Control | What it does |
|---|---|---|
| spacing | slider, 0.5 m | Distance between grid points. Smaller is finer but slower. |
| rays | slider, 24 | Sight lines from each point. More gives smoother exposure. |

It outputs the **grid**: one object that carries the points (laid out nu across by nv up,
point i = v·nu + u), which are inside a room, and two measures per point. Everything after it
uses this grid. For previewing, it also outputs the inside `points`, `exposure` and `glare`:

- `exposure`: 0–1, how much open space you can see
- `glare`: 0–1, how close big windows are

## B SOUND & REFUGE

It gets the **grid** from 1 (one wire carrying the points, exposure and glare). B needs the same points so its numbers line up one-to-one with exposure and glare. It also gets **walls, noise, quiet, rooms** from the plan.

| Control | Default | What it changes |
|---|---|---|
| who it is for | 1 | 0 own weights, 1 balanced, 2 noise sensitive, 3 light sensitive, 4 needs refuge. 1–4 override the 4 weights; choose 0 to set the weights yourself. (A number slider rather than a dropdown, so it can sit in the Remote Control Panel.) |
| w_exposure, w_glare, w_noise, w_escape | 1 | How much each measure counts in the score. 0 means ignore it. |
| half_dist | 3 m | Noise is half as loud at this distance. Bigger means noise carries further. |
| wall_pass | 0.4 | Share of noise that gets through one wall. 0 means walls block all of it. |
| far_walk | 20 m | A walk this long or longer counts as escape = 1 (worst). |
| warn_score | 0.5 | A point can be a warning only if its score is at least this... |
| warn_dist | 6 m | ...AND the quiet room is further than this. |

Outputs:

- `noise_load`, `escape` and `score`: 0–1 per point
- `warnings`: True/False per point
- `report`: one line per room, worst first
- `mean_score`: one number for the whole plan (use it to compare plans)
- `info`: a short summary

## 2 VISUALS

It gets the grid from 1 and the results from B, because it colours the grid by them. It also gets walls, to draw them in 3D.

| Control | What it does |
|---|---|
| show | Which measure to colour by: 0 score, 1 exposure, 2 glare, 3 noise, 4 escape. |
| vmax | The score that gets full magenta. It is fixed so two plans use the same colours. |
| height | How tall the 3D landscape is. |
| contour | Spacing of the contour lines. |

Its outputs go to three Custom Previews (walls, warning rings and beacons, contours) with colour swatches, and to a Legend.

## Why separate components and not one?

- **Split by person.** Ugo wrote 1, Akanksha wrote B. Each could work alone because we agreed on the grid format (the "data contract").
- **Grasshopper can't loop back.** B needs A's grid, and the visuals need both. So the order has to be 1 → B → 2. A component can't feed its output back into an earlier one.
- **Speed.** Moving a Visuals slider only reruns Visuals. Moving a B slider skips the slow sight lines in 1.

## What the numbers mean

Every measure runs from 0 (calm) to 1 (too much).

- **score** is the weighted average of the four measures.
- A **warning** is "overloaded AND nowhere quiet nearby".
- Test plan with the default settings: mean load 0.31 and 29 warning points. The improved plan gives 0.25 and 13.

## The Remote Control Panel

Four settings are also published to Grasshopper's **Remote Control Panel** (group "SOLACE"), so they can be changed from a Rhino side panel without the canvas: who it is for, w_noise, warn_dist and show. Type `SolacePanel` in Rhino (or click it on the SOLACE toolbar) to open it.

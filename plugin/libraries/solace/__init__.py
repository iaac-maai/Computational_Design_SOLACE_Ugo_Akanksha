"""SOLACE: a sensory map of a floor plan.

    plan      read the plan from the five SOLACE_ layers
    light     the grid, visual exposure and glare            (Light & Sight, Ugo)
    sound     noise, the walk to a quiet room, the score     (Sound & Refuge, Akanksha)
    visuals   coloured map, 3D landscape, warnings, legend
    app       the SOLACE window and the drawing of results in Rhino

The same functions run in the Grasshopper components and the SOLACE command,
so both always give the same numbers.
"""
__version__ = "0.2.0"

from .light import Grid, light_and_sight          # noqa: F401
from .sound import PRESETS, PROFILES, Result, sound_and_refuge  # noqa: F401
from .visuals import Visuals, make_visuals         # noqa: F401


def analyse(rooms, walls, windows, noise, quiet, who="balanced", spacing=0.5, rays=24, **settings):
    """The whole chain in one call: grid -> light & sight -> sound & refuge. Returns a Result."""
    grid = light_and_sight(rooms, walls, windows, spacing, rays)
    return sound_and_refuge(grid, walls, noise, quiet, rooms, who, **settings)

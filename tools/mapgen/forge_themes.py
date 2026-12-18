# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
"""Forge themes: which stock materials, meshes, light colours and fog a generated map uses.

Picked from the stock maps (kit_survey.py: materials by area, meshes by count, light colours, fog) and checked by
eye on contact sheets (tex_sheet.py, mesh_sheet.py), so every theme uses things that already belong together.

Texture keys: wall_low (lower 512 uu of a wall, its trim at the bottom: a 1024 texel tile at scale 0.5), wall_high,
floor, ceiling (lists: one entry per room style), corridor_*, trim (horizontal band), pilaster (vertical), slab_top,
slab_side, pit_floor, hazard. Mesh roles name stock static meshes; the builder reads their bounding boxes from the
game files and places them by those (pivots differ from mesh to mesh).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # tools: toolkit.py
import toolkit  # noqa: E402

HA = 'HumanoidArchitecture.'
HH = 'HumanoidHardware.'

THEMES = {
    'foundry': dict(
        title='industrial foundry: concrete, rusted steel, sodium light',
        wall_low=[HA + 'Walls.wal01HA', HA + 'Walls.wal12HA', HA + 'Walls.wal02bHA'],
        wall_high=[HA + 'Bases.bas02HAb', HA + 'Bases.bas01HA', HA + 'Bases.bas13HA'],
        floor=[HA + 'Floors.flr03HA', HA + 'Floors.flr02HA', HA + 'Floors.flr08HA'],
        ceiling=[HA + 'Ceilings.cel01HA', HA + 'Ceilings.cel02HA', HA + 'Grates.grt01HAb'],
        corridor_wall=HA + 'Walls.wal12HA',
        corridor_floor=HA + 'Floors.flr03HA',
        corridor_ceiling=HA + 'Ceilings.cel02HA',
        trim=HA + 'Borders.bdr02HA',
        pilaster=HA + 'Borders.bdr01bHA',
        slab_top=HA + 'Floors.flr02HA',
        slab_side=HA + 'Borders.bdr02HA',
        pit_floor=HA + 'Floors.flr04HA',
        hazard=HA + 'Bases.bas17HA',
        column=HA + 'Bases.bas20HA',
        meshes=dict(
            girder=HH + 'Beams.jgirder01HA',
            support=HH + 'Beams.MVertSupport01HA',
            post='Industrial_Static.Objects.supportcolumna',
            railing='Industrial_Static.Objects.railing',
            baseboard=HH + 'Miscellaneous.SCwalltrimlongstraight01HA',
            hanging_lamp=HH + 'Miscellaneous.MquadLight01HA',
            wall_lamp=HH + 'Miscellaneous.SCCagedlight01HA',
            ceiling_lamp=HH + 'Miscellaneous.SClightAHA',
            props=[HH + 'Miscellaneous.Jpipebarrels', HH + 'Miscellaneous.jtank01HA', 'Pipe_Static.General.tubecanister',
                   'Pipe_Static.General.pipebarrels'],
            big_props=[HH + 'Miscellaneous.Generator01HA', HH + 'Miscellaneous.jLgVent01HA'],
            # flat wall pieces, front facing -Y, back at +Y (the builder turns them to each wall)
            wall_panels=['Industrial_Static.Objects.wallpanela', 'Industrial_Static.Objects.wallpanelc',
                         'Industrial_Static.Objects.wallpaneld', HH + 'WallPanels.jwallpanelE01HA'],
            wall_wheel=HH + 'Miscellaneous.wallwheel01HA',
            pipe_run=HH + 'Miscellaneous.jPowertube01HA',
        ),
        # light colours: hue 0-255 (Unreal), saturation 0 = full colour, 255 = white
        key=dict(hue=24, sat=150, bright=140),
        accent=dict(hue=150, sat=90, bright=130),
        pit=dict(hue=8, sat=40, bright=160),
        fog=dict(color=(70, 62, 50), start=600, end=7500),
        ambient=dict(bright=10, hue=150, sat=170),
        song=toolkit.get('forgeSong', 'KR-RobotFactory'),  # per game: toolkit.json
        # skybox: the four sides in clockwise order, roof, floor; rooms with an open sky (courtyards) and the sun
        sky=dict(sides=['SkyRenders.ElecFields.EFnorthb', 'SkyRenders.ElecFields.EFeastb',
                        'SkyRenders.ElecFields.EFsouthb', 'SkyRenders.ElecFields.EFwestb'],
                 up='SkyRenders.ElecFields.EFroofb', down='SkyRenders.ElecFields.EFfloorb',
                 rooms=2, sun=dict(hue=28, sat=170, bright=150, pitch=-11000, yaw=9000),
                 fog=(96, 84, 60)),
    ),
}

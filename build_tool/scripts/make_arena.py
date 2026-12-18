"""Write the stub Game_Project `games/arena` (task 10.7 part B1): the tour's output (make_template.py --tour) with the combat configuration of games/combat_world
(projectiles, sprites, enemies and the Enemy picture) and the weapons and Abilities of games/combat_probe (task 13A.7: with the two probe rows melee_special and zap_special). Since part E1 of task 10.7 the Rooms are the arena's own (below).

    .venv/bin/python build_tool/scripts/make_arena.py [--out DIR]       # default games/arena

It reads games/template, games/combat_world and games/combat_probe and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_template as mt                                                  # noqa: E402
ROOT = mt.ROOT
ARENA_GAME = """# The arena's identity. `id` names the ROM file (build/arena-arena/arena-arena.nes, `nesbuild build games/arena --arena`).
id: arena
config_version: 1
title: Arena
player_sprite: hero
"""
COMBAT_CONFIG = ("projectiles.yaml", "sprites.yaml", "enemies.yaml", "starting_state.yaml")
PROBE_CONFIG = ("abilities.yaml", "weapons.yaml")                            # from games/combat_probe (the probe rows melee_special and zap_special)
COMBAT_GRAPHICS = ("giant.png",)
FIGURE_SPRITE = """  - name: figure             # task 10.7 fix pass H1: the arena Enemy, 1 by 2 Tiles (8 by 16 px); the hitbox is the whole Sprite, so a shot at the Player's height hits it
    sheet: graphics/figure.png
    frame_width: 1
    frame_height: 2
    frames: 1
    origin_x: 0
    origin_y: 0
    palette: 1
    placement: shared
    hitbox: {width: 8, height: 16, offset_x: 0, offset_y: 0}
    animations:
      - name: idle
        steps:
          - {frame: 0, duration: 1}
"""
SPARK_HITBOX_OLD = "hitbox: {width: 4, height: 4, offset_x: 2, offset_y: 2}"
SPARK_HITBOX_NEW = "hitbox: {width: 2, height: 2, offset_x: 3, offset_y: 3}"   # engine fix list item 1: projectiles are 2 by 2 px (the dot is the middle 2 by 2 of the 8 by 8 Tile)
GRENADE_OLD = "{name: grenade, motion: arc, speed: 24, sprite: spark, gravity: 4, lift: 20,"
GRENADE_NEW = "{name: grenade, motion: arc, speed: 48, sprite: spark, gravity: 4, lift: 48,"       # engine fix list item 13: thrown about 72 px on flat ground, 18 px high (was 15 px, 3 px)
BUCKSHOT_OLD = "    max_projectiles: 5\n    shot_pattern: {count: 3, angle_step: 2}\n"
BUCKSHOT_NEW = "    max_projectiles: 3\n    fire_interval: 30\n    shot_pattern: {count: 3, angle_step: 2}\n"     # engine fix list item 12: one spread at a time, half a second apart
LASSO_UTILITY_OLD = "utility: {archetype: grapple, range: 64, pull_speed: 4.0}"
LASSO_UTILITY_NEW = "utility: {archetype: grapple, range: 64, pull_speed: 4.0, miss_sfx: 3}"      # engine fix list item 11: the effect lasso_miss (index 3 of audio.yaml sounds)
def spark_png(path: Path) -> None:
    mt.write_indexed(path, 8, 8, [p for row in mt.tile_rows(["........", "........", "........", "...33...", "...33...", "........", "........", "........"]) for p in row])
def figure_png(path: Path) -> None:
    top = mt.tile_rows(["..1111..", ".133331.", ".13..31.", ".133331.", "..1331..", ".111111.", "11333311", "13333331"])
    bottom = mt.tile_rows(["13311331", "13311331", ".131131.", ".131131.", ".131131.", ".131131.", ".1111111", "11111111"])
    mt.write_indexed(path, 8, 16, [p for row in top + bottom for p in row])
# ---------------------------------------------------------------------------------------------------- the Rooms (task 10.7 part E1)
# Two Areas, six Rooms; the order of `rooms` is the Room index: yard 0, range 1, tower 2, armory 3, cellar 4 (Meadow), lasso 5 (Canyon).
#   yard    Non_Scrolling, the start Room (Main_Weapon only): Doorways west (to range), east (to armory), up (to tower, by four planks) and the Door `gate` (to cellar).
#   range   Horizontal_Scrolling, 48 by 13: dynamite_blast (detonation, arc), the Player arrives at its east end (Minibosses and homing removed: wisp is gone).
#   tower   Vertical_Scrolling, 16 by 31: planks every 2 rows (a Full_Jump each): melee_special (hybrid), one Doorway at the bottom.
#   armory  Non_Scrolling: rapid_fire (time limited), buckshot (use limited) and the lasso; Doorways west (yard) and east (lasso, a Fade_Transition into Canyon).
#   cellar  Non_Scrolling, behind the Door; the spawn-cap Room (part E2: 7 Enemy placements for the pool of 5).
#   lasso   Horizontal_Scrolling, 32 by 13, the `grapple` pattern of games/combat_world: two Grapple_Points (Lasso) lift the Player to two planks that no jump reaches; zap_special lies on the second.
YARD, RANGE, TOWER, ARMORY, CELLAR, LASSO = "yard", "range", "tower", "armory", "cellar", "lasso"
RANGE_WIDTH, TOWER_HEIGHT, LASSO_WIDTH = 48, mt.TOUR_CLIMB_HEIGHT, 32
FLOOR_ENTRY = 11 * 16 - mt.STAND                       # entry_y of a Player standing on the floor (top y 176): 152
SKY, GROUND, BRICK, PLANK, WALL = mt.SKY, mt.GROUND, mt.BRICK, mt.PLANK, mt.WALL
def doorway(name: str, direction: str, entry: tuple[int, int], pos: tuple[int, int] = (0, 144), size: tuple[int, int] = (16, 32)) -> dict:
    return {"name": name, "x": pos[0], "y": pos[1], "w": size[0], "h": size[1], "direction": direction, "entry": entry}
def door_object(doc: dict, name: str, col: int, entry: tuple[int, int], ident: int) -> None:
    doc["layers"][1]["objects"].append({"id": ident, "class": "Door", "name": name, "x": 16 * col, "y": 144, "width": 16, "height": 32, "visible": True,
                                        "properties": [{"name": "entry_x", "type": "int", "value": entry[0]}, {"name": "entry_y", "type": "int", "value": entry[1]}]})
def grapple_object(doc: dict, ident: int, name: str, at: tuple[int, int], ability: str = "Lasso") -> None:
    """A Grapple_Point at `at`, the top corner of a ledge end (engine fix list item 7: no landing property; the Player lands centred on the point, standing on the ledge)."""
    doc["layers"][1]["objects"].append({"id": ident, "class": "Grapple_Point", "name": name, "x": at[0], "y": at[1], "width": 0, "height": 0, "visible": True,
                                        "properties": [{"name": "ability", "type": "string", "value": ability}]})
def floor(g, width: int, top: int = 11) -> None:
    for row in (top, top + 1):
        g.hline(row, 0, width - 1, GROUND)
def room_yard() -> dict:
    """Non_Scrolling 16 by 13. Floor top y 176. Doorways left and right (rows 9 and 10), up in the ceiling hole at column 7 (reached from plank D, row 3: a Full_Jump of 38.25 px
    rises 32 per plank: A row 9, B row 7, C row 5, D row 3, as in the tour's hub), and the Door `gate` at column 12, rows 9 and 10, on the floor."""
    g = mt.Grid(16, 13)
    floor(g, 16)
    g.vline(0, 0, 8, BRICK)
    g.vline(15, 0, 8, BRICK)
    g.hline(0, 1, 14, BRICK)
    for r, c0, c1 in ((1, 2, 5), (2, 9, 13)):                      # the wall pattern
        g.hline(r, c0, c1, WALL)
    for r, c0, c1 in ((9, 3, 5), (7, 8, 10), (5, 10, 11), (3, 7, 10)):
        g.hline(r, c0, c1, PLANK)
    g.put(9, 12, mt.DOOR_TOP)
    g.put(10, 12, mt.DOOR_BOTTOM)
    g.put(0, mt.HOLE_COL, SKY)
    doc = mt.tiled_map("Non_Scrolling", g, (96, FLOOR_ENTRY), [
        doorway("west", "left", (16 * RANGE_WIDTH - 32, FLOOR_ENTRY)),
        doorway("east", "right", (16, FLOOR_ENTRY)),
        doorway("up", "up", (16 * mt.HOLE_COL, 16 * (TOWER_HEIGHT - 2) - mt.STAND), (16 * mt.HOLE_COL, 0), (16, 16))])
    door_object(doc, "gate", 12, (16 * 7, FLOOR_ENTRY), 4)
    return doc
def room_range(width: int = RANGE_WIDTH) -> dict:
    """Horizontal_Scrolling, `width` by 13. The Doorway is on the right (the Player comes from the yard and walks west). Ground with a frieze; plank P (row 9, cols 22 to 25) is a Full_Jump
    (rise 32) from the floor and plank Q (row 7, cols 17 to 20, one column gap) another rise of 32 from P."""
    g = mt.Grid(width, 13)
    for c in range(4, width - 4, 8):
        for r in range(1, 5):
            g.put(r, c, WALL)
            g.put(r, c + 1, WALL)
    floor(g, width)
    g.vline(0, 0, 10, BRICK)
    g.vline(width - 1, 0, 8, BRICK)
    g.hline(9, 22, 25, PLANK)
    g.hline(7, 17, 20, PLANK)
    return mt.tiled_map("Horizontal_Scrolling", g, (32, FLOOR_ENTRY), [doorway("east", "right", (16, FLOOR_ENTRY), (16 * width - 16, 144))])
def room_tower(height: int = TOWER_HEIGHT) -> dict:
    """Vertical_Scrolling, 16 by `height`: the tour's climb without its top Doorway (the ceiling is closed). Planks every 2 rows, alternately cols 1 to 8 and 7 to 14."""
    doc = mt.room_tour_climb(height)
    data = doc["layers"][0]["data"]
    data[mt.HOLE_COL] = BRICK + 1                                  # row 0, the top Doorway's opening
    doc["layers"][1]["objects"] = [o for o in doc["layers"][1]["objects"] if o["name"] != "up"]
    return doc
def room_armory() -> dict:
    """Non_Scrolling 16 by 13, Doorways left and right (rows 9 and 10), a floor, a frieze and one decoration plank."""
    g = mt.Grid(16, 13)
    floor(g, 16)
    g.vline(0, 0, 8, BRICK)
    g.vline(15, 0, 8, BRICK)
    g.hline(0, 1, 14, BRICK)
    for r, c0, c1 in ((2, 2, 5), (2, 10, 13), (4, 4, 11)):
        g.hline(r, c0, c1, WALL)
    g.hline(7, 6, 9, PLANK)
    return mt.tiled_map("Non_Scrolling", g, (96, FLOOR_ENTRY), [
        doorway("west", "left", (16 * 14, FLOOR_ENTRY)),
        doorway("east", "right", (16, FLOOR_ENTRY))])
def room_cellar() -> dict:
    """Non_Scrolling 16 by 13: one closed screen with a floor and the Door `gate` (the way back) at column 7."""
    doc = mt.room_vault()
    doc["layers"][1]["objects"] = []
    door_object(doc, "gate", 7, (16 * 12, FLOOR_ENTRY), 1)
    return doc
def room_lasso(width: int = LASSO_WIDTH) -> dict:
    """Horizontal_Scrolling, `width` by 13. Plank L1 (row 8, cols 7 to 9, x 112 to 159, top y 128) is 48 px above the floor and plank L2 (row 5, cols 10 to 12, x 160 to 207, top y 80)
    48 px above L1 and 96 px above the floor: no jump (38.25 px) reaches either. Engine fix list item 7: a Grapple_Point is the top corner of a ledge end and the Lasso reaches it when the
    hitbox centre is within 16 px of it in x (and within the range, 64, in y). `to_ledge` (112, 128), the left end of L1, pulls a Player standing on the floor with its hitbox centre at
    x 96 to 128 (x 88 to 120) onto L1, centred on x 112 (landing 104, 104); `to_zap` (160, 80), the left end of L2, pulls a Player on the right end of L1 (centre 144 to 159) onto L2
    (landing 152, 56). From the floor L2 is 85 px up (centre y 165), out of the range."""
    g = mt.Grid(width, 13)
    for c in range(2, width - 4, 8):
        for r in range(1, 5):
            g.put(r, c, WALL)
            g.put(r, c + 1, WALL)
    floor(g, width)
    g.vline(0, 0, 8, BRICK)
    g.vline(width - 1, 0, 10, BRICK)
    g.hline(8, 7, 9, PLANK)
    g.hline(5, 10, 12, PLANK)
    doc = mt.tiled_map("Horizontal_Scrolling", g, (16, FLOOR_ENTRY), [doorway("west", "left", (16 * 14, FLOOR_ENTRY))])
    grapple_object(doc, 2, "to_ledge", (112, 128))
    grapple_object(doc, 3, "to_zap", (160, 80))
    return doc
# ---------------------------------------------------------------------------------------------------- the Enemies (task 10.7 part E2)
# Enemy definitions (ARENA_ENEMIES, written to config/enemies.yaml): walker (Patrol), wave (Sine_Flyer), gunner (Shooter, patrols) and zapper (Shooter, stands still), all with the `figure` Sprite
# (1 by 2 Tiles, hitbox 8 by 16, offset 0, 0; fix pass H1, it was `spark` 4 by 4). An Enemy placement is a Tiled object of class Enemy whose name is the definition and whose x, y are the top left of its Sprite: a ground Enemy stands with y = floor top - 16.
# Placements (Room: name x, y): yard walker; range gunner, wave, walker; tower wave, zapper (on a plank); armory none; lasso zapper; cellar the cap Room, 7 placements for the pool of 4
# Fix pass H1: no Enemy starts within 48 px (the larger of the x and y distances of the hitbox centres) of an arrival point of its Room (the Starting_State and the entries of the Doorways
# and Doors that lead in). Item 14 of task 10.8a (the entry wave spawns in the Room load, so every placement is live on the arrival frame; the user's decision): no Enemy of any Room can touch or
# shoot the Player in the first 60 frames at any arrival point (test_arena_build.py arrival_audit, from the map data). The yard walker (a Patrol, it starts toward the left at 0.75 px a frame) is at
# x 170: its 60 frame path (x 125 to 178) lies between the start (Player_Hitbox x 99 to 109) and the Door's arrival (x 195 to 205), with gaps of 15 and 17 px (the audit's figures, 1 px of tolerance); it is 26 px (centre) from
# the Door's arrival, the one place where the H1 rule of 48 px does not hold (no floor spot of the yard has both). The cellar: the gunner (patrols, range 80) is at x 232, out of range of the Door's
# arrival (x 112) for the 60 frames (86 px at frame 59); the first wave moved from x 90 to x 60 (the session replay's cellar lag allowance of decision 38 holds with it: 3 passes); the walkers
# stay at x 16, 40, 64, the zapper at x 224 and the flyers at y 100 (13 px above the Player's head).
# (Max_Active_Enemies 4, physics.yaml; was the default 5): the cellar is one screen, so the entry wave (task 10.8a, decision 41) spawns the first 4 by placement index (walker, walker, wave, gunner) in the Room load and disarms the other 3 for the visit.
ENEMY_Y = 176 - 16                                       # y of a ground Enemy on the floor (top y 176): the `figure` Sprite is 16 px high and its hitbox starts at the top (fix pass H1)
ARENA_POOL = "# Enemy_Pool size (R29.1): the arena keeps 4 (default 5); the pool RAM freed goes to the reserve.\nmax_active_enemies: 4\n"
ARENA_ENEMIES = """# The arena's Enemies (task 10.7 part E2): one Patrol, two Shooters and one Sine_Flyer (definitions of games/combat_world), all with the figure Sprite.
# Health is chosen so that every weapon kind kills one in a few hits: thin_blade 4 (one hit each), pistol 2 (walker 1 hit, gunner and zapper 2), rapid_fire and zap_special 1 (walker and wave 2 hits), buckshot 3,
# melee_special 4 and dynamite 8 (one hit each).
enemies:
  - {name: walker, archetype: Patrol, health: 2, contact_damage: 1, speed: 12, sprite: figure}
  - {name: wave, archetype: Sine_Flyer, health: 2, contact_damage: 1, speed: 20, sprite: figure, params: {amplitude: 24, period: 100}}
  - {name: gunner, archetype: Shooter, health: 3, contact_damage: 1, speed: 8, sprite: figure, params: {range: 10, fire_interval: 45, patrol: true}, weapon: {kind: ranged, damage: 2, projectile: bullet}}
  - {name: zapper, archetype: Shooter, health: 3, contact_damage: 1, sprite: figure, hit_reaction: stun, stun_frames: 40, params: {range: 6, fire_interval: 30, patrol: false}, weapon: {kind: ranged, damage: 2, projectile: bullet}}
"""
ENEMY_PLACEMENTS = {
    YARD: [("walker", 170, ENEMY_Y)],
    RANGE: [("gunner", 200, ENEMY_Y), ("wave", 460, 110), ("walker", 500, ENEMY_Y)],
    TOWER: [("wave", 190, 120), ("zapper", 40, 368 - 16)],         # engine fix list item 4: the zapper stands on the plank of row 23 (cols 1 to 8, top y 368), two planks above the floor (it was row 11)
    ARMORY: [],
    LASSO: [("zapper", 400, ENEMY_Y)],
    CELLAR: [("walker", 16, ENEMY_Y), ("walker", 40, ENEMY_Y), ("wave", 60, 100), ("gunner", 232, ENEMY_Y), ("walker", 64, ENEMY_Y), ("zapper", 224, ENEMY_Y), ("wave", 208, 100)],
}
def add_enemies(doc: dict, items: list[tuple[str, int, int]]) -> None:
    objs = doc["layers"][1]["objects"]
    ident = max([o["id"] for o in objs], default=0)
    for name, x, y in items:
        ident += 1
        objs.append({"id": ident, "class": "Enemy", "name": name, "x": x, "y": y, "width": 0, "height": 0, "visible": True})
def arena_rooms() -> dict[str, dict]:
    rooms = {YARD: room_yard(), RANGE: room_range(), TOWER: room_tower(), ARMORY: room_armory(), CELLAR: room_cellar(), LASSO: room_lasso()}
    for name, items in ENEMY_PLACEMENTS.items():
        add_enemies(rooms[name], items)
    return rooms
ARENA_AREAS = mt.TOUR_AREAS.replace("# Two Areas, six Rooms. The order of `rooms` is the Room index: start 0, climb 1, hub 2 (Meadow), arrival 3, corridor 4, vault 5 (Canyon).",
                                    "# Two Areas, six Rooms. The order of `rooms` is the Room index: yard 0, range 1, tower 2, armory 3, cellar 4 (Meadow), lasso 5 (Canyon).") \
    .replace("rooms: [start, climb, hub]", "rooms: [yard, range, tower, armory, cellar]").replace("rooms: [arrival, corridor, vault]", "rooms: [lasso]") \
    .replace("music: canyon", "music: meadow")                                # decision 3 of task 10.7 (part F): Mars for every Area
ARENA_AUDIO = """# The arena's two tracks (task 10.7 part F, decision 3). meadow is Mars (SketchyLogic, CC0 1.0) and is the music of every Area; intro is the Area_Intro jingle, cut from Mars
# by make_arena.py (cut_intro, see audio/SOURCE.md). Never Theme or Blip of spike_sample.txt. The Build_Tool merges the files into one project, song k = track k.
tracks:
  - {name: meadow, file: audio/meadow.txt}
  - {name: intro, file: audio/intro.txt}
# The seven sound effects (task 13.4 part D1; the first five keep their place from engine fix list items 11 and 12, so the weapon row miss_sfx 3 still names lasso_miss): the effect index is the place in this list.
# The events of R46.1 that the arena plays are named under `events`; the Engine plays them through the SOUND_EVENT hooks (weapon.s, grapple.s, physics.s) with the priorities of decision 8 of
# docs/spec-proposals/audio-13-4.md (R46.9): death 7, damage 5, insufficient Ammo 4, grapple and its miss 3, weapon fire and melee swing 2. The other events (item, extra life, Ability, Boss defeat,
# locked Door) are task 13.4 part D2.
sounds:
  - {name: shot, file: audio/shot.txt, priority: 2}
  - {name: hurt, file: audio/hurt.txt, priority: 5}
  - {name: lasso_hit, file: audio/lasso_hit.txt, priority: 3}
  - {name: lasso_miss, file: audio/lasso_miss.txt, priority: 3}
  - {name: swing, file: audio/swing.txt, priority: 2}
  - {name: death, file: audio/death.txt, priority: 7}
  - {name: no_ammo, file: audio/no_ammo.txt, priority: 4}
events:
  weapon_fire: shot
  melee_swing: swing
  damage: hurt
  death: death
  insufficient_ammo: no_ammo
  grapple: lasso_hit
  grapple_miss: lasso_miss
title_music: meadow
ready_jingle: meadow
game_over_jingle: meadow
area_intro_jingle: intro
"""

def _sfx_instrument(name: str, volume: int, duty: int | None) -> str:
    """A flat instrument: one looping Volume value and one Duty value, so the Sound_Engine has no envelope to step on each tick (DR9: see sound_files)."""
    out = f'\tInstrument Name="{name}"\n\t\tEnvelope Type="Volume" Length="1" Loop="0" Values="{volume}"\n'
    return out + (f'\t\tEnvelope Type="DutyCycle" Length="1" Values="{duty}"\n' if duty is not None else "")
def _sfx_song(title: str, instruments: str, channels: dict[str, object]) -> str:
    """One sound effect as a FamiStudio text export: one song of one pattern, one row per frame (the tempo mode of Mars, FamiTracker, with tempo 150 and speed 1). Each channel plays one
    note (value, instrument, frames) or a list of them one after the other, and then stops."""
    plan = {ch: (spec if isinstance(spec, list) else [spec]) for ch, spec in channels.items()}
    length = max([32] + [sum(n[2] for n in spec) + 1 for spec in channels.values() if isinstance(spec, list)])      # a single note keeps the 32 rows of the earlier files
    out = 'Project Version="4.5.4" TempoMode="FamiTracker"\n' + instruments
    out += f'\tSong Name="{title}" Length="1" LoopPoint="0" PatternLength="{length}" BeatLength="4" FamiTrackerTempo="150" FamiTrackerSpeed="1"\n'
    for ch in ("Square1", "Square2", "Triangle", "Noise", "DPCM"):
        out += f'\t\tChannel Type="{ch}"\n'
        if ch in plan:
            out += f'\t\t\tPattern Name="{title}"\n'
            at = 0
            for value, ins, frames in plan[ch]:
                out += f'\t\t\t\tNote Time="{at}" Value="{value}" Duration="{frames}" Instrument="{ins}"\n'
                at += frames
            out += f'\t\t\t\tNote Time="{at}" Value="Stop"\n\t\t\tPatternInstance Time="0" Pattern="{title}"\n'
    return out
def sound_files() -> dict[str, str]:
    """The seven arena sound effects (task 13.4 part D1), original FamiStudio text exports, public domain (CC0), each on its own channels with its own pitch, duty and length. Every note is flat
    (one looping Volume value, one Duty value: no envelope steps) and each effect has one to three notes: DR9 allows 3,700 cycles for the worst update tick with both effect streams busy, and
    every note change adds 90 to 160 cycles to the worst tick of the Area_Intro jingle (test_arena_audio.py, test_arena_dr9). shot: a thin falling pew (Square1, 12.5% duty, 7 frames);
    hurt: a noise crack over a falling buzz (Noise and Square2, 12 frames); lasso_hit: a rising three-note chirp (Square2, 14 frames); lasso_miss: a falling hollow note (Square1, 75% duty,
    22 frames); swing: a whoosh that fades (Noise, 7 frames); death: a long low note over a noise rumble (Square1 and Noise, 44 frames); no_ammo: two dull clicks (Square1, 10 frames)."""
    ins = _sfx_instrument
    return {
        "shot.txt": _sfx_song("shot", ins("ShotThin", 13, 0), {"Square1": [("E6", "ShotThin", 3), ("B5", "ShotThin", 4)]}),
        "hurt.txt": _sfx_song("hurt", ins("HurtCrack", 15, None) + ins("HurtBuzz", 13, 2), {"Noise": ("C#1", "HurtCrack", 12), "Square2": ("C3", "HurtBuzz", 12)}),
        "lasso_hit.txt": _sfx_song("lasso_hit", ins("LassoBright", 12, 2), {"Square2": [("C6", "LassoBright", 4), ("E6", "LassoBright", 4), ("G6", "LassoBright", 6)]}),
        "lasso_miss.txt": _sfx_song("lasso_miss", ins("LassoHollow", 12, 3), {"Square1": [("G3", "LassoHollow", 10), ("G2", "LassoHollow", 12)]}),
        "swing.txt": _sfx_song("swing", ins("SwingWhoosh", 10, None) + ins("SwingFade", 6, None), {"Noise": [("A1", "SwingWhoosh", 4), ("C2", "SwingFade", 3)]}),
        "death.txt": _sfx_song("death", ins("DeathLow", 14, 2) + ins("DeathNoise", 12, None),
                               {"Square1": [("C2", "DeathLow", 44)], "Noise": [("D#1", "DeathNoise", 30)]}),      # lists: a pattern longer than 32 rows
        "no_ammo.txt": _sfx_song("no_ammo", ins("NoAmmoDull", 12, 2), {"Square1": [("G2", "NoAmmoDull", 4), ("C2", "NoAmmoDull", 6)]}),
    }
INTRO_PATTERN_SLOT, INTRO_ROWS = 3, 32          # the jingle: the first 32 rows of the 4th pattern slot of Mars (all four channels play there); 32 rows at 5.47 frames are 175 frames, the Area_Intro lasts 180


def cut_intro(mars: str) -> str:
    """The Area_Intro jingle: a one-pattern song made from Mars. Of the one Song block, keep the pattern played in slot INTRO_PATTERN_SLOT on each channel, keep its notes of rows 0 to
    INTRO_ROWS - 1 (a note that runs past the end is shortened to it), set Length to 1 and PatternLength to INTRO_ROWS, and name the song "Intro". Instruments, tempo and speed are unchanged; the notes are copied."""
    import re
    lines = mars.split("\n")
    i = 0
    result = []
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("\tSong "):
            ln = ln.replace('Name="New song"', 'Name="Intro"', 1)                   # the Build_Tool refuses two songs with one name
            ln = re.sub(r'Length="\d+"', 'Length="1"', ln, count=1)
            ln = re.sub(r'PatternLength="\d+"', f'PatternLength="{INTRO_ROWS}"', ln)
            result.append(ln)
            i += 1
            continue
        if ln.startswith("\t\tChannel "):
            j = i + 1
            while j < len(lines) and lines[j].startswith("\t\t\t"):
                j += 1
            block = lines[i + 1:j]
            used = next(re.search(r'Pattern="(\w+)"', b).group(1) for b in block if b.startswith("\t\t\tPatternInstance") and f'Time="{INTRO_PATTERN_SLOT}"' in b)
            result.append(ln)
            keep = False
            for b in block:
                if b.startswith("\t\t\tPattern Name="):
                    keep = f'Name="{used}"' in b
                    if keep:
                        result.append(b)
                elif b.startswith("\t\t\t\t"):
                    if keep:
                        t = int(re.search(r'Time="(\d+)"', b).group(1))
                        if t < INTRO_ROWS:
                            d = re.search(r'Duration="(\d+)"', b)
                            if d:
                                b = b.replace(d.group(0), f'Duration="{min(int(d.group(1)), INTRO_ROWS - t)}"')
                            result.append(b)
            result.append(f'\t\t\tPatternInstance Time="0" Pattern="{used}"')
            i = j
            continue
        result.append(ln)
        i += 1
    return "\n".join(result)
ARENA_AUDIO_SOURCE = """# Audio of the arena
Two tracks and seven sound effects, one FamiStudio text export each. The effects (`shot.txt`, `hurt.txt`, `lasso_hit.txt`, `lasso_miss.txt`, `swing.txt`, `death.txt`, `no_ammo.txt`, effect index 0 to 6) are original sounds of one to three notes written by `sound_files` in `build_tool/scripts/make_arena.py` (public domain, CC0; task 13.4 part D1) and may be replaced; `config/audio.yaml` names the event each one plays. `config/audio.yaml` lists them; the Build_Tool merges them into one project (song 0 meadow, 1 intro). Every Area uses song 0 (Mars). There is no other music in this folder: never Theme or Blip of `spike_sample.txt`, no Mercury (4,403 cycles, over the DR9 limit of 3,700).
| File | Used for | What it is |
|---|---|---|
| `meadow.txt` | the music of every Area, the title, the ready and game over tracks (song 0) | **Mars**, a byte-for-byte copy of `test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/mars-2a03-nodpcm.txt` |
| `intro.txt` | the Area_Intro jingle (song 1) | an excerpt of Mars, made by `cut_intro` in `build_tool/scripts/make_arena.py` (below). The real jingle comes with task 13.4 and R46.1 |
## Mars
| Field | Value |
|---|---|
| Title | Mars (a track of "NES Shooter Music (5 tracks, 3 jingles)") |
| Author | SketchyLogic |
| URL | https://opengameart.org/content/nes-shooter-music-5-tracks-3-jingles |
| License | CC0 1.0 (public domain dedication), confirmed by the user on the page above on 2026-12-03 |
| Derivation | `Mars.ftm` (FamiTracker) was exported with the pinned FamiStudio 4.5.4 (`famistudio-txt-export`) and reduced to the 2A03 channels, because an MMC3 board has no expansion audio: `build_tool/nesbuild/strip_expansion.py --no-dpcm` removed the VRC6 channels and instruments and the DPCM channel and sample (DPCM is not supported, design.md section 11 item 15), on 2026-12-03. The 2A03 channels are unchanged. `meadow.txt` is a byte-for-byte copy of the derived file (see the SOURCE.md next to it). |
## intro.txt: the excerpt
| Field | Value |
|---|---|
| Derived from | `meadow.txt` (Mars), by `cut_intro` in `build_tool/scripts/make_arena.py`, run by `.venv/bin/python build_tool/scripts/make_arena.py` |
| Method | The song has one pattern. On each of the four channels it is the pattern that Mars plays in the 4th pattern slot (time 3), rows 0 to 31 of its 64 (a note that runs past row 31 is shortened to it). `Length` is 1, `PatternLength` is 32 and the song is named "Intro" (two songs of one name are refused). Instruments, tempo (137) and speed (5) are unchanged, and no note is edited. 32 rows are about 175 frames; the Area_Intro lasts 180 |
| Date | 2026-12 (task 10.7 part F) |
The user lifted the project's third-party audio rule for Mars and for `games/tour` and `games/arena` only (see `test_harness/fixtures/audio/third_party/README.md`).
"""
ARENA_CONNECTIONS = """# Which Doorway or Door leads to which, both ways (R11.12, R11.27). Task 10.7 part E1.
# yard - range, yard - tower, yard - armory: Transition_Scroll (same Area). armory - lasso: Fade_Transition with the Area_Intro (Meadow to Canyon, R11.8).
# yard - cellar: a Door, Fade_Transition without the Area_Intro (R11.22). range (Horizontal_Scrolling) and tower (Vertical_Scrolling) connect only through the yard (R11.6, R11.7).
connections:
  - {room: yard, doorway: west, to_room: range, to_doorway: east}
  - {room: range, doorway: east, to_room: yard, to_doorway: west}
  - {room: yard, doorway: up, to_room: tower, to_doorway: down}
  - {room: tower, doorway: down, to_room: yard, to_doorway: up}
  - {room: yard, doorway: east, to_room: armory, to_doorway: west}
  - {room: armory, doorway: west, to_room: yard, to_doorway: east}
  - {room: armory, doorway: east, to_room: lasso, to_doorway: west}
  - {room: lasso, doorway: west, to_room: armory, to_doorway: east}
doors:
  - {room: yard, door: gate, to_room: cellar, to_door: gate}
  - {room: cellar, door: gate, to_room: yard, to_door: gate}
"""
# The pickups (task 10.7 part C, rearranged in part E1; format in build_tool/nesbuild/pickups.py): <room> <x> <y> temp <weapon> <amount> | <room> <x> <y> special <weapon>. Every pickup is 8 by 8
# and rests on a floor or plank cell (y = the top of that cell minus 8), reached by walking, a Full_Jump or the Lasso. Every kind of tasks 10.1 and 10.6 appears: straight and time limited
# (rapid_fire, rounds), spread and use limited (buckshot), arc with detonation and Item_Ammo (dynamite_blast),
# hybrid swing projectile with Item_Ammo (melee_special), the Lasso, and zap_special (the straight zap with the full-screen detonation, no Item_Ammo). The Lasso lies in the armory, before the Grapple_Points of the lasso Room.
PICKUPS = """# The arena's pickups: <room> <x> <y> temp <weapon> <amount> | <room> <x> <y> special <weapon>   (task 10.7 parts C and E1; written by build_tool/scripts/make_arena.py)
armory 56 168 temp rapid_fire 30
armory 104 168 temp buckshot 10
armory 152 168 special lasso
range 296 104 special dynamite_blast
tower 40 232 temp timed_burst 20
tower 40 40 special melee_special
lasso 184 72 special zap_special
"""
SHORT_BLADE_OLD = "  - {name: short_blade, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}"
THIN_BLADE_NEW = ("  - {name: thin_blade, kind: melee, damage: 4, melee_hitbox: {width: 24, height: 4, offset_x: 5, offset_y: -2}, startup_frames: 0, active_frames: 3, recovery_frames: 2}"
                  "   # task 13A.7: the arena's start Main_Weapon (a thin melee box from the middle of the Player, so the Swing draws the thin bar of Tile $5C; offset_x 5 is the Player hitbox half width)")
START_STATE = ("room: start\nentry_x: 24\nentry_y: 168\n", f"room: yard\nentry_x: 96\nentry_y: {FLOOR_ENTRY}\n")
# The HUD of the arena (task 13.1 part H): the Weapon_Meter replaces the weapon field of the status line (row 2, tile columns 19 to 22, at the right of the velocity). Same palette, flash and Tiles as
# games/hud_demo: colour 1 of palette 3 is the meter's own entry and the one that flashes (normal_color 32 white, highlight_color 22 red), the stripes and every other HUD Tile use colours 2 and 3.
T_METER = 62                                        # the 11 Tiles of the Weapon_Meter in graphics/hud.png: digits 0 to 9, then the infinity symbol (hud.yaml weapon_meter tile)
INFINITY_8 = ["........", "........", ".XX..XX.", "X..XX..X", "X..XX..X", ".XX..XX.", "........", "........"]
ARENA_HUD = f"""# Positions are in Tiles of the HUD_Band (32 across, 4 down). `graphics` is the 128-Tile HUD bank: the font and the Weapon_Meter's 11 Tiles.
graphics: graphics/hud.png
# Background palette 3, the HUD's own in every Area (R45.12, R45.28): colour 1 is the Weapon_Meter's own entry and the one that flashes (the same as normal_color), colour 2 black 15 (the stripes and the
# background of the band), colour 3 white 48 (the text). Colour 0 is the shared backdrop, which no HUD Tile uses.
palette: [32, 15, 48]
# Row 2 holds the status line of the arena (a diagnostic, playtest.c) from column 2; the Weapon_Meter sits at the right end of it. The name and the Health bar are the other ROMs' (the arena draws neither).
elements:
  health_bar: {{x: 1, y: 3, width: 10, height: 1, segment_size: 5}}
  weapon_meter: {{x: 19, y: 2, width: 4, height: 1, normal_color: 32, highlight_color: 22, tile: {T_METER}}}
"""
def arena_hud_png(path: Path) -> None:
    """The template's font (background colour 2, glyphs colour 3) and the 11 Tiles of the Weapon_Meter: the digits in colour 1 on colour 2, the infinity symbol in colour 1."""
    glyphs = mt.font_glyphs()
    tiles = []
    for n in range(128):
        rows = [[2] * 8 for _ in range(8)]
        bits = glyphs.get(chr(n + 32))
        if bits:
            for r, b in enumerate(bits):
                for c in range(5):
                    if b >> (4 - c) & 1:
                        rows[r][c + 1] = 3
        tiles.append(rows)
    for d in range(10):
        tiles[T_METER + d] = [[1 if v == 3 else v for v in row] for row in tiles[16 + d]]
    tiles[T_METER + 10] = [[2 if ch == "." else 1 for ch in row] for row in INFINITY_8]
    mt.write_indexed(path, *mt.sheet(tiles, 16))
def write_arena(out: Path, template: Path, combat: Path, probe: Path) -> None:
    mt.write_tour(out, template)
    (out / "config" / "hud.yaml").write_text(ARENA_HUD)
    arena_hud_png(out / "graphics" / "hud.png")
    for stale in ("canyon.txt", "intro.txt"):                                  # the tour's Theme and Blip copies: never in the arena (decision 3)
        (out / "audio" / stale).unlink(missing_ok=True)
    mars = mt.MARS_FILE.read_text()
    (out / "audio" / "meadow.txt").write_bytes(mt.MARS_FILE.read_bytes())
    (out / "audio" / "intro.txt").write_text(cut_intro(mars))
    for name, text in sound_files().items():
        (out / "audio" / name).write_text(text)
    (out / "audio" / "SOURCE.md").write_text(ARENA_AUDIO_SOURCE)
    (out / "config" / "audio.yaml").write_text(ARENA_AUDIO)
    for name in COMBAT_CONFIG:
        shutil.copyfile(combat / "config" / name, out / "config" / name)
    for name in PROBE_CONFIG:
        shutil.copyfile(probe / "config" / name, out / "config" / name)
    projectiles = (out / "config" / "projectiles.yaml").read_text()
    assert projectiles.count(GRENADE_OLD) == 1
    (out / "config" / "projectiles.yaml").write_text(projectiles.replace(GRENADE_OLD, GRENADE_NEW))
    weapons = (out / "config" / "weapons.yaml").read_text()
    assert LASSO_UTILITY_OLD in weapons and weapons.count(BUCKSHOT_OLD) == 1 and SHORT_BLADE_OLD in weapons
    (out / "config" / "weapons.yaml").write_text(weapons.replace(LASSO_UTILITY_OLD, LASSO_UTILITY_NEW).replace(BUCKSHOT_OLD, BUCKSHOT_NEW).replace(SHORT_BLADE_OLD, THIN_BLADE_NEW))
    for name in COMBAT_GRAPHICS:
        shutil.copyfile(combat / "graphics" / name, out / "graphics" / name)
    figure_png(out / "graphics" / "figure.png")
    spark_png(out / "graphics" / "spark.png")
    sprites = (out / "config" / "sprites.yaml").read_text()
    assert SPARK_HITBOX_OLD in sprites
    sprites = sprites.replace(SPARK_HITBOX_OLD, SPARK_HITBOX_NEW)
    (out / "config" / "sprites.yaml").write_text(sprites.rstrip("\n") + "\n" + FIGURE_SPRITE)
    (out / "config" / "game.yaml").write_text(ARENA_GAME)
    for stale in (out / "maps").glob("*.json"):                                # the tour's Rooms
        stale.unlink()
    for name, doc in arena_rooms().items():
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
    (out / "config" / "areas.yaml").write_text(ARENA_AREAS)
    (out / "config" / "connections.yaml").write_text(ARENA_CONNECTIONS)
    state = (out / "config" / "starting_state.yaml").read_text()
    assert START_STATE[0] in state
    (out / "config" / "starting_state.yaml").write_text(state.replace(*START_STATE).replace("main_weapon: short_blade", "main_weapon: thin_blade"))
    (out / "pickups.txt").write_text(PICKUPS)
    (out / "config" / "enemies.yaml").write_text(ARENA_ENEMIES)
    physics = (out / "config" / "physics.yaml").read_text()
    (out / "config" / "physics.yaml").write_text(physics.rstrip("\n") + "\n" + ARENA_POOL)
    strings = (probe / "config" / "text.yaml").read_text().split("strings:")[1]      # the Ability messages that abilities.yaml names
    text = (out / "config" / "text.yaml").read_text().replace("TOUR", "ARENA")
    (out / "config" / "text.yaml").write_text(text + "strings:" + strings)
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "games" / "arena", help="the Game_Project directory (default games/arena)")
    a = ap.parse_args()
    write_arena(a.out, ROOT / "games" / "template", ROOT / "games" / "combat_world", ROOT / "games" / "combat_probe")
if __name__ == "__main__":
    main()

"""Task 14.2 part C2a: the Items, the belt, the water and the weapons of games/dust_and_iron in the game ROM (`nesbuild build games/dust_and_iron --game`). Project copies start the Player in a chosen Room
(starting_state.yaml, as test_dust_rooms_game.py); lua/dust_items.lua plays each run.
1. Room `square`: the Canteen (an Ability Item, no Ability_Gate for it in the Room) shows the Ability message as a Message_Popup over the visible Room, freezes the Player for the display time (180 frames plus the Room redraw), sets the
   Ability_Mask bit and has no lag frame.
2. Room `stream`: standing still on belt_right (1 pixel a frame) the Player moves 1 pixel each frame, grounded; the water Tile (Tiles 128 to 131) takes the three frames of the tile_animation in turn (area_r1 0, 1, 2
   and the pattern bytes the PPU reads change), one step every 16 passes.
3. Armor_Level 2: the armadillo (Health 6) takes no damage from the pocketknife, the Bowie knife, rapid_fire or buckshot (each reaches it: the shared damage function is called for it) and loses 3 Health a hit
   from armor_piercing_ammo; the shots of armor_piercing_ammo: at most 2 on screen, at least 15 frames apart, 256 pixels of flight (speed 4 pixels a frame, lifetime 64). The `piercing_pack` Item (Room `store`)
   adds 10 rounds, capped at 20.
4. Room `powder`: the `bowie_upgrade` Item switches the Main_Weapon from the pocketknife (melee width 10) to the Bowie knife (22) and is collected once (the Collected_Flag is set; the script puts the pocketknife back and walking over the place again grants
   nothing; a hook cannot count the pickup: the hooks of a copy overflow bank 2 of the game ROM by 18 bytes).
The address of apply_core (combat.s) is found in the ROM by its entry code (the operand of the `jsr` in `_apply_player_damage_to_target`).
Long tests: none (about 30 seconds: five builds, eleven runs)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
LUA = (HARNESS_DIR / "lua" / "dust_items.lua").read_text()
pytestmark = pytest.mark.emulator
FROZEN, SETTLE, MESSAGE_FRAMES = 7, 20, 180            # PH_ST_FROZEN (physics.h), the standing frames before the route starts, MSG_SCREEN_FRAMES (message.h)
PROJ_N = 8                                             # the projectile slots read by the Lua (PROJ_SLOTS covers the Player's and the Enemies')
CONFIG = HARNESS_DIR.parent / "games" / "dust_and_iron" / "config"
ENEMIES = sorted(e["name"] for e in yaml.safe_load((CONFIG / "enemies.yaml").read_text())["enemies"])
WEAPONS = yaml.safe_load((CONFIG / "weapons.yaml").read_text())
MAINS = sorted(w["name"] for w in WEAPONS["main_weapons"])
TEMPS = sorted(w["name"] for w in WEAPONS["temporary_weapons"])
# name: (entry_x, entry_y, unused); the Room is the part of the name before the underscore
STARTS = {"square": (96, 144, False), "stream_belt": (224, 144, False), "stream_fight": (560, 144, False), "powder": (112, 144, False), "store": (40, 144, False)}
@pytest.fixture(scope="module")
def builds(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_items")
    out = {}
    for name, (x, y, _) in STARTS.items():
        room = name.split("_")[0]
        dst = root / name / "dust_and_iron"
        shutil.copytree(PROJECT, dst)
        (dst / "config" / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {x}\nentry_y: {y}\nmax_health: 20\nmain_weapon: pocketknife\n")
        assert build_project(dst, root / name / "build", game=True) == 0
        out[name] = root / name / "build" / "dust_and_iron-game"
    return out
def apply_core(built) -> int:
    """The address of apply_core: the operand of the `jsr` before `ldx #0 / rts` in `_apply_player_damage_to_target` (sta, stx, jsr popa, sta, jsr popa, tax, lda, jsr apply_core)."""
    rom = (built / "dust_and_iron-game.nes").read_bytes()
    popa = next(int(line.split()[1], 16) for line in (built / "dust_and_iron-game.lbl").read_text().splitlines() if line.endswith(" .popa"))
    pattern = re.compile(b"\x20" + popa.to_bytes(2, "little") + b"\x85.\x20" + popa.to_bytes(2, "little") + b"\xaa\xa5.\x20(..)\xa2\x00\x60", re.S)
    found = pattern.findall(rom)
    assert len(found) == 1, found
    return int.from_bytes(found[0], "little")
def go(builds, name, mode, frames=0, **extra):
    built = builds[name]
    prelude = {"MODE": f"'{mode}'", "SETTLE": SETTLE, "FROZEN": FROZEN, "FRAMES": frames, "APPLY_CORE": apply_core(built), "ARM": ENEMIES.index("armadillo"), "PROJ_N": PROJ_N,
               "AP_ROW": TEMPS.index("armor_piercing_ammo"), "BUCKSHOT_ROW": TEMPS.index("buckshot"), "RAPID_ROW": TEMPS.index("rapid_fire"),
               "BOWIE_ROW": MAINS.index("bowie_knife"), "POCKET_ROW": MAINS.index("pocketknife"), "WEAPON": "''", "DIR": "'right'", "START_TYPE": 255, "START_VAL": 0, "NOPAD": 0, "TX": 0, "TY": 0}
    prelude.update({k: (f"'{v}'" if isinstance(v, str) else v) for k, v in extra.items()})
    script = "".join(f"{k} = {v}\n" for k, v in prelude.items()) + LUA
    result = run_rom(built / "dust_and_iron-game.nes", load_symbols(built / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = result.info
    if extra.get("DBG"):
        print("DBG", info["big"], extra, info["lag"], info["lagf"], info["calls"][:80], info["ahp"], info["shots"][:60], info["maxproj"], info["travel"][:80])
        return info
    assert info["lag"] == "0", info                                              # no lag frame in the gameplay frames
    lag = int(info["measure_lag_frames"])
    assert lag <= 1 and (lag == 0 or int(info["measure_lag_last_frame"]) <= 5), (lag, info.get("measure_lag_first_frame"), info.get("measure_lag_last_frame"))      # only the boot Room load (frame 4)
    return info
def ints(text):
    return [int(v) for v in text.split(",")] if text else []
# ------------------------------------------------------------------------------------------------ 1. the Canteen
def test_the_canteen_shows_the_ability_message_popup_over_the_room_and_freezes_the_player(builds):
    """Was: the full-screen Message_Screen (no Sprite, the text in the nametables). Now: the popup box holds the CANTEEN text exactly (the model of test_message_popup.py), the Room cells outside the box and the Sprites
    are still there, the Player stands still for the 184 frames measured (180 hold plus the box draw and the restore), the nametables after equal those before, the Ability_Mask bit is set, no lag."""
    import test_message_popup as tmp
    from nesbuild.charmap import charmap_of, text_to_tiles
    info = go(builds, "square", "canteen")
    assert MESSAGE_FRAMES <= int(info["frozen"]) <= MESSAGE_FRAMES + 30, info
    assert int(info["frozen"]) == 184, info["frozen"]                                                    # as measured
    assert info["still"] == "1" and info["nt_changed"] == "1", info                                      # frozen in place, the popup is in the nametables
    assert info["oam_ff"] == "0" and int(info["oam_vis"]) > 0, info                                     # the Sprites are not blanked: the Room shows around the box
    v = dict(zip(tmp.VARS, (int(x) for x in info["pvars"].split(","))))
    assert v["state"] == 2 and v["lines"] == 1 and v["ph_state"] == FROZEN, v                            # the HOLD state of a one line text
    text = yaml.safe_load((PROJECT / "config" / "text.yaml").read_text())
    lines = [text_to_tiles("CANTEEN", "strings.msg.canteen", "text.yaml", charmap_of({"text.yaml": text}))]
    want = tmp.expected_cells(v, lines)
    want.update({o + (0x400 if v["vert"] else 0x800): t for o, t in list(want.items())})
    first, during, after = (bytes.fromhex(info[k]) for k in ("nt_first", "nt_during", "nt_after"))
    assert [(hex(o), during[o], t) for o, t in want.items() if during[o] != t] == []                    # the text tiles and the border match
    outside = [o for o in range(0x80, 4096) if o not in want and not 0x400 <= o < 0x480 and first[o] and during[o] != first[o]]    # (cells still 0 at the first frame: the redraw also loads the column ahead of the edge)
    assert outside == [], [(hex(o), first[o], during[o], after[o]) for o in outside[:8]]                                                  # the Room cells around the box are untouched
    def beyond_edge(o):                                     # the 33rd cell of a box row (and the 9th Attribute_Table byte): it lies past the right edge of the screen, no pixel of it shows, the stream loads it when the Camera moves
        page, nt0 = (o >> 10) & 1, v["cam_nt"] & 1
        if (o & 0x3FF) < 0x3C0:
            return ((page * 32 + (o & 31)) - (nt0 * 32 + v["off"])) % 64 == 32
        return ((page * 8 + (o & 7)) - (nt0 * 8 + (v["off"] >> 2))) % 16 == 8
    restored = [o for o in range(0x80, 0x800) if not 0x400 <= o < 0x480 and first[o] and after[o] != first[o] and not (o in want and beyond_edge(o))]
    assert restored == [], (v, [(hex(o), first[o], during[o], after[o]) for o in restored[:8]])                                                # and the Room is as before afterwards
    assert info["mask_before"] == "0" and int(info["mask_after"]) & 0x04, info                         # the Canteen is Ability id 10: byte 1, bit 2
    assert info["dead"] == "0", info
# ------------------------------------------------------------------------------------------------ 2. the belt and the water
@pytest.fixture(scope="module")
def stream(builds):
    return go(builds, "stream_belt", "belt", 200)
def test_the_player_on_the_belt_moves_one_pixel_a_frame_with_no_key_and_stays_grounded(stream):
    rows = [r.split(":") for r in stream["belt"].split(",")]
    states = [int(r[0]) for r in rows]
    xs = [int(r[1]) for r in rows]
    assert states.count(0) == len(states), states                                  # PH_ST_GROUNDED all the time, never in the air
    assert all(int(r[2]) != 0 for r in rows), rows[:3]                             # ph_drift: the drift of a belt is on
    assert [b - a for a, b in zip(xs, xs[1:])] == [1] * (len(xs) - 1), xs          # belt_right: 1.0 pixel a frame
    assert all(r[3] == rows[0][3] for r in rows), rows                             # nothing hurt the Player
def test_the_water_tiles_change_frame_over_time_as_the_tile_animation_steps(stream):
    r1 = ints(stream["r1"])
    pat = ints(stream["pat"])
    steps = [i for i in range(1, len(r1)) if r1[i] != r1[i - 1]]
    assert len(set(r1)) == 3, sorted(set(r1))                                      # the tileset and the 2 frames of tile_animation
    assert len(steps) >= 8 and all(b - a == 16 for a, b in zip(steps, steps[1:])), steps       # frame_time 16: one step every 16 passes
    assert len(set(pat)) == 3, sorted(set(pat))                                    # the pattern bytes of Tiles 128 to 131 differ in each frame
    changes = [i for i in range(1, len(pat)) if pat[i] != pat[i - 1]]
    assert len(changes) == len(steps) and all(0 <= c - s <= 1 for c, s in zip(changes, steps)), (steps, changes)      # every step shows in the PPU's Tiles, in the same frame or the next (the sample is taken at the end of the frame)
# ------------------------------------------------------------------------------------------------ 3. armor-piercing
def fight(builds, weapon, frames=150):
    info = go(builds, "stream_fight", "fight", frames, WEAPON=weapon, DIR="toward")           # the armadillo patrols next to the Player's place (x 560) and comes to it; each press faces it (it walks past the Player)
    info["arm_calls"] = [c.split(":") for c in info["calls"].split(",") if c and int(c.split(":")[2]) == int(info["slot"])]
    return info
@pytest.mark.parametrize("weapon, weapon_id", [("knife", 1), ("bowie", 0), ("rapid", 6), ("buckshot", 5)])       # the Weapon id: weapon_table row, or the row count (4) plus the temp_weapon_table row
def test_the_armored_patrol_is_not_hurt_by_a_knife_or_ammo_below_level_2(builds, weapon, weapon_id):
    info = fight(builds, weapon)
    assert info["dead"] == "0", info
    assert any(int(c[1]) == weapon_id for c in info["arm_calls"]), info            # the weapon reached the armadillo (the damage function ran for it) ...
    assert info["hseen"] == "6" and info["ahp"] == "6", info                       # ... and its Health stayed 6 all the time
    if weapon in ("rapid", "buckshot"):
        assert ints(info["shots"]), info
def test_armor_piercing_ammo_hurts_the_armored_patrol_by_3_a_hit(builds):
    info = fight(builds, "ap")
    assert info["dead"] == "0", info
    assert any(int(c[1]) == 4 for c in info["arm_calls"]), info                    # Weapon id 4: row count 4 plus temp_weapon_table row 0
    assert info["hseen"] == "0,3,6", info                                          # Health 6, then 3, then 0: 3 Health a hit (damage 3)
def test_armor_piercing_ammo_fires_two_shots_at_most_15_frames_apart_over_256_pixels(builds):
    info = fight(builds, "ap", 300)
    shots = ints(info["shots"])
    assert len(shots) >= 8, shots
    assert min(b - a for a, b in zip(shots, shots[1:])) >= 15, shots               # fire_interval 15
    assert int(info["maxproj"]) == 2, info                                         # max_projectiles 2
    flights = [tuple(int(v) for v in f.split(":")[:2]) for f in info["travel"].split(",") if f]
    free = [f for f in flights if f[1] >= 63]                                      # the shots that flew their whole lifetime (64 updates; the first and the last position are not seen)
    assert len(free) >= 3 and all(d >= 248 for d, _ in free), flights              # speed 64 (4 pixels a frame) over 64 updates: 256 pixels, seen as 62 steps of 4
def test_the_piercing_pack_adds_10_rounds_capped_at_20(builds):
    ap = TEMPS.index("armor_piercing_ammo")
    start = go(builds, "store", "pickup", 60, TX=176, TY=24)
    assert start["tmp_type"] == str(ap) and start["tmp_val"] == "10", start
    more = go(builds, "store", "pickup", 60, TX=176, TY=24, START_TYPE=ap, START_VAL=15)
    assert more["tmp_type"] == str(ap) and more["tmp_val"] == "20", more           # 15 + 10, capped at 20
# ------------------------------------------------------------------------------------------------ 4. the Bowie knife
def test_the_bowie_item_switches_the_main_weapon_and_is_collected_once(builds):
    info = go(builds, "powder", "bowie", 60)
    assert info["main_before"] == str(MAINS.index("pocketknife")) and info["main_after"] == str(MAINS.index("bowie_knife")), info
    assert (info["width_before"], info["width_after"]) == ("16", "24"), info       # the melee hitbox is longer (the knife is drawn in whole 8 pixel Tiles)
    assert info["main_reset"] == info["main_final"] == str(MAINS.index("pocketknife")), info      # the Lua put the pocketknife back after the pickup: walking over the place again 2 more times grants nothing
    assert info["collected_before"] != info["collected_after"] == info["collected_final"], info   # the Collected_Flag was set at the pickup and did not change again
    assert info["dead"] == "0", info

"""Task 14.1 part B: the OAM builder in the game loop (engine/src/game.c, oam_build.s; docs/engineering-notes/task-14/14.1-game-rom.md). The ROM is `nesbuild build games/template --game` (build/<project>-game/): the flow ROM
with the HUD, the combat world and the OAM builder, which draws every Sprite category from the real pools. One emulator run (test_harness/lua/game_rom.lua), the player's route through the free-running ROM:
  * the title and the New Game fade show no Sprite (the flow's own screens set no tf_mode; game.c hides the OAM while fl_phase is FL_TITLE or FL_FADE);
  * on gameplay frames the Player's Sprites are at OAM entries 0 to 5 (the hero's frame, from ph_x and ph_y less the Camera), and no other entry is shown (the Patrol Enemy of Room start is off screen in the first 60 frames);
  * the Player dies (ph_state written to DEAD): during the 60 frames of FL_DEATH OAM holds the Frame of the hero's `death` Animation every frame, and from the first frame of the respawn fade (FL_FADE) no Sprite is shown;
  * lag: the boot Room load (frame 4, rendering off) is over budget in every flow ROM; no other frame lags or runs over one NMI interval.
The Enemy and Item categories of this route are not checked here; the Enemy is checked in the 600 frame run of part E (the end of this file's first block).
Task 14.1 part C (the end of this file): the Ability Message_Popup of the game ROM (message.c in code bank 8) in a Vertical_Scrolling Room and in a Horizontal_Scrolling one (the text Tiles in the nametable while it shows, the Playfield back after it;
the template copy gets an Ability, a text, an Item and an Ability_Gate), and the Area's sprite CHR window (MMC3 R3 to R5) after a Room load and after a Fade_Transition into another Area, in games/game_areas (the registers change only on black frames).
Task 14.1 part D (the end of this file): the Game_Hooks of the game ROM in games/game_hooks (enemy_defeated for an Enemy and for the Boss at the killing hit, game_start once, room_exit and room_enter, their cycles in a Transition_Scroll) and
the Environment and the drifting Metatile in games/game_env (the damage sound and the flash of a drain loss, the key item, env_frame once in every gameplay frame, the belt, the env_frame cycles).
Long tests: none (the whole file takes about 30 seconds)."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.sprites import decode_sprite_table
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "template"
emulator = pytest.mark.emulator
ANIM_DEATH = 7                                                                      # sprites.py BUILT_IN_ANIMATIONS
def lua(name):
    return (HARNESS_DIR / "lua" / name).read_text()
def lua_frame(frame):
    return "{" + ",".join(f"{{{t},{x},{y}}}" for t, x, y in frame) + "}"
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_rom")
    assert build_project(PROJECT, root / "build", game=True) == 0
    out = root / "build" / "template-game"
    hero = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())[0]            # game.yaml player_sprite: hero
    death = [a for a in hero.animations if a[0] == ANIM_DEATH]
    assert death and not death[0][1], "the template's hero has a non-looping death Animation"
    death_frame = hero.frames[death[0][2][0][0]]
    sym = load_symbols(out / "template-game.lbl")
    prelude = (f"IDLE_FRAMES = {{{','.join(lua_frame(f) for f in hero.frames)}}}\nDEATH_FRAME = {lua_frame(death_frame)}\nPLAYER_N = {hero.sprite_count}\n")
    result = run_rom(out / "template-game.nes", sym, prelude + lua("game_rom.lua"), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    rec = {}
    for item in result.info["route"].split(";"):
        name, *vals = item.split(":")
        rec[name] = [int(v) for v in vals]
    return result, rec, hero, death_frame
@emulator
def test_the_title_and_the_new_game_fade_show_no_sprite(run):
    rec = run[1]
    assert rec["title"][0] > 20 and rec["title"][1] == 0, rec["title"]              # frames checked, frames with a visible entry
    assert rec["newgame"][0] > 10 and rec["newgame"][1] == 0, rec["newgame"]
@emulator
def test_the_players_sprites_are_in_entries_0_onward_on_gameplay_frames_and_nothing_follows(run):
    n, wrong, other = run[1]["play"][0], run[1]["play"][1], run[1]["play"][2]
    assert n >= 30 and wrong == 0 and other == 0, run[1]["play"]
    assert run[2].sprite_count == 6 and len(run[3]) == 6                           # the hero is 2 by 3 Tiles: the Player's budget (6) is whole
@emulator
def test_the_death_frame_is_drawn_every_frame_of_the_death_sequence_and_no_sprite_follows_it(run):
    rec = run[1]
    frames, wrong, other = rec["death"][0], rec["death"][1], rec["death"][2]
    assert frames == 60 and wrong == 0 and other == 0, rec["death"]               # FLOW_DEATH_FRAMES; the death Animation of the Player for PH_ST_DEAD
    assert run[3] != run[2].frames[0]                                               # not the idle frame the Player had before
    n, visible, first_fd = rec["fade"][0], rec["fade"][1], rec["fade"][3]
    assert n >= 30 and visible == 0 and first_fd == 1, rec["fade"]                 # the respawn fade out (FP_OUT) from its first frame: nothing shown
@emulator
def test_no_lag_frame_after_the_boot_room_load(run):
    info = run[0].info
    assert int(info["measure_lag_frames"]) == 0, info["measure_lag_frames"]
    over = int(info["measure_over_frames"])
    assert over <= 1 and (over == 0 or int(info["measure_over_first_frame"]) <= 5), (over, info.get("measure_over_first_frame"))      # frame 4: the boot Room load with rendering off
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Task 14.1 part E (the Verify item): the template built with --game, booted, a New Game from the title, 600 gameplay frames of walking right and jumping. games/template has the Enemy `walker` (Patrol, Room start),
# the Ability Canteen (Item in hub), max_health 20 and the animated torch Tiles.
@pytest.fixture(scope="module")
def play600(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_play")
    assert build_project(PROJECT, root / "build", game=True) == 0
    out = root / "build" / "template-game"
    hero = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())[0]
    result = run_rom(out / "template-game.nes", load_symbols(out / "template-game.lbl"), f"PLAYER_N = {hero.sprite_count}\n" + lua("game_play.lua"), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    n, x0, xmax, air, land, on_screen, drawn, dead, first = (int(v) for v in result.info["play"].split(":"))
    return result, {"frames": n, "x0": x0, "xmax": xmax, "air": air, "land": land, "on_screen": on_screen, "drawn": drawn, "dead": dead, "first": first}


@emulator
def test_the_template_game_walks_and_jumps_for_600_gameplay_frames_with_no_lag(play600):
    result, rec = play600
    assert rec["frames"] == 600 and rec["dead"] == 0, rec
    assert rec["xmax"] >= rec["x0"] + 100, rec                                    # the Player's x grows
    assert rec["air"] >= 20 and rec["land"] >= 3, rec                              # the Player leaves the ground and lands, again and again
    info = result.info
    assert int(info["measure_lag_frames"]) == 0, info["measure_lag_frames"]       # no lag frame, the boot Room load (frame 4, rendering off) included
    over = int(info["measure_over_frames"])
    assert over <= 1 and (over == 0 or int(info["measure_over_first_frame"]) <= 5), (over, info.get("measure_over_first_frame"))      # the frames over one NMI interval: only the boot frame


@emulator
def test_the_enemy_is_drawn_by_the_oam_builder_once_it_is_on_screen(play600):
    rec = play600[1]
    assert rec["on_screen"] >= 30, rec                                             # the Player reaches the Patrol Enemy of Room start
    assert rec["drawn"] == rec["on_screen"], rec                                   # on every frame it is on screen, OAM holds its Sprite at its place


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Task 14.1 part C: the Area's sprite CHR window (MMC3 R3 to R5) on a Room load and on a Fade_Transition into another Area (decision 3 of docs/spec-proposals/chr-13-8.md), in the project games/game_areas.
AREAS_PROJECT = REPO / "games" / "game_areas"
OAM_ENGINE_TILES = (0x5B, 0x5C, 0x5D, 0x5E, 0x5F, 0x60, 0x61)                     # the Swing, the thin Swing, the Grapple_Point ring, the rope knot and the three knife Tiles of the OAM builder (sprites.py ENGINE_SPRITE_TILES)
def table_banks(out):
    """{table name: (1 KB CHR bank, byte offset in CHR-ROM)} for the CHR tables of the map file."""
    found = {}
    for line in (out / "tables.map").read_text().splitlines():
        m = re.match(r"table (\S+) CHR(\d+) \$([0-9A-F]+) (\d+)", line)
        if m:
            found[m.group(1)] = (int(m.group(2)), int(m.group(3), 16))
    return found
def chr_rom(rom):
    data = rom.read_bytes()
    return data[16 + data[4] * 16384:]
@pytest.fixture(scope="module")
def areas_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_areas")
    assert build_project(AREAS_PROJECT, root / "build", game=True) == 0
    out = root / "build" / "game_areas-game"
    rom = out / "game_areas-game.nes"
    result = run_rom(rom, load_symbols(out / "game_areas-game.lbl"), lua("game_areas.lua"), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result, table_banks(out), chr_rom(rom)
def stop_regs(result, name):
    r3, r4, r5, area, room = (int(v) for v in result.info[f"at_{name}"].split(","))
    return (r3, r4, r5), area, room
@emulator
def test_the_sprite_window_is_the_areas_after_a_room_load_and_after_a_fade_into_the_other_area(areas_run):
    result, banks, _chr = areas_run
    meadow, canyon = banks["area0_sprite_chr"][0], banks["area1_sprite_chr"][0]
    assert meadow != canyon
    want = {"title": (meadow, 0, 0), "play": (meadow, 0, 2), "cave": (canyon, 1, 3), "hub": (meadow, 0, 2)}       # the first bank of the window, the Area, the Room index (the boot Room is Room 0; the New Game starts in hub, Room 2, as starting_state.yaml says)
    for name, (first, area, room) in want.items():
        regs, got_area, got_room = stop_regs(result, name)
        assert regs == (first, first + 1, first + 2) and (got_area, got_room) == (area, room), (name, regs, got_area, got_room)
@emulator
def test_the_pattern_table_shows_the_areas_own_sprite_sheet_and_the_engine_tiles_in_every_area(areas_run):
    result, banks, rom_chr = areas_run
    for name, key in (("title", "area0_sprite_chr"), ("play", "area0_sprite_chr"), ("cave", "area1_sprite_chr"), ("hub", "area0_sprite_chr")):
        shown = bytes.fromhex(result.info[f"chr_{name}"])
        offset = banks[key][1]
        assert shown == rom_chr[offset:offset + 3072], name                                   # $1400 to $1FFF is the window: R3 to R5 are the three KB of the Area's table
    gem = bytes.fromhex(result.info["chr_cave"])[:16]
    assert any(gem) and not any(bytes.fromhex(result.info["chr_play"])[:16])                 # the gem Tile (slot 0 of Canyon) is in Canyon's window and not in Meadow's
    for name in ("play", "cave"):
        window = bytes.fromhex(result.info[f"chr_{name}"])
        for n in OAM_ENGINE_TILES:
            assert any(window[(n - 64) * 16:(n - 63) * 16]), (name, hex(n))                   # the OAM builder's Tiles are in the window of every Area
@emulator
def test_r3_to_r5_change_only_while_the_playfield_is_black(areas_run):
    writes = [[int(v) for v in w.split(":")] for w in areas_run[0].info["writes"].split(";")]
    banks = areas_run[1]
    assert len(writes) >= 9 and {w[1] for w in writes} >= {banks["area0_sprite_chr"][0], banks["area1_sprite_chr"][0]}, writes             # the boot load, the fade into Canyon, the fade back (3 registers each)
    for reg, value, phase, rendering, room in writes:
        assert not rendering or phase == 4, (reg, value, phase, rendering, room)              # rendering is off (a Direct_Load) or the Fade_Transition is in FP_LOAD (FP_LOAD: every palette black)
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Task 14.1 part C: the Ability Message_Popup in the game ROM (message.c in code bank 8), in a Vertical_Scrolling Room (carried from 13.5 part F) and in a Horizontal_Scrolling one. The template has no Ability and no text, so the
# test builds a copy of it with the Ability Boots (a 3 line message), an Item that grants it and a placement of that Item; the New Game starts in the Room under test and the Player walks into the Item.
import json
import shutil
import yaml
from nesbuild.charmap import charmap_of, text_to_tiles
MESSAGE_LINES = ["YOU FOUND BOOTS", "PRESS A TWICE", "TO JUMP HIGHER"]
FROZEN = 7                                      # PH_ST_FROZEN (physics.h)
MESSAGE_FRAMES = 180                            # MSG_SCREEN_FRAMES (message.h): the hold of the popup, counted in frozen frames (the name is the old Message_Screen one)
DURING_AT, LATE_AT, AFTER_WAIT, SETTLE = 14, 170, 4, 20
def message_project(root, room, entry, item, gate):
    """A copy of the template whose New Game starts in `room` at `entry` (x, y) and whose `room` map holds the Item `boots_item` at `item` (x, y) and an Ability_Gate (Boots) at `gate` (x, y, guarded Doorway name): the
    Engine's acquisition message (item.c ability_message); since task 14.2 part A the game ROM builds it without an Ability_Gate too (test_game_ability.py), the gate here keeps -D GATES covered."""
    dst = root / "msg_project"
    shutil.copytree(PROJECT, dst)
    config = dst / "config"
    (config / "abilities.yaml").write_text((config / "abilities.yaml").read_text().rstrip("\n") + "\n  - {name: Boots, id: 9, effect: extra_jump, message: msg.boots}\n")      # the template's Canteen stays (its Item is in hub)
    (config / "items.yaml").write_text((config / "items.yaml").read_text().rstrip("\n") + "\n  - name: boots_item\n    effect: grant_ability\n    ability: Boots\n    sprite: spark\n")
    (config / "text.yaml").write_text((config / "text.yaml").read_text().rstrip("\n") + "\n  msg.boots: \"" + "\\n".join(MESSAGE_LINES) + "\"\n")      # the template's text.yaml ends with its `strings:` block (msg.canteen)
    (config / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {entry[0]}\nentry_y: {entry[1]}\nmax_health: 50\nmain_weapon: short_blade\n")
    path = dst / "maps" / f"{room}.json"
    data = json.loads(path.read_text())
    for layer in data["layers"]:
        if layer["type"] == "objectgroup":
            layer["objects"].append({"id": 99, "class": "Item", "name": "boots_item", "x": item[0], "y": item[1], "width": 0, "height": 0, "visible": True})
            layer["objects"].append({"id": 98, "class": "Ability_Gate", "name": "boots_gate", "x": gate[0], "y": gate[1], "width": 16, "height": 32, "visible": True,
                                     "properties": [{"name": "ability", "type": "string", "value": "Boots"}, {"name": "guards", "type": "string", "value": gate[2]}]})
    path.write_text(json.dumps(data, indent=1))
    return dst
def message_run(tmp_path_factory, room, entry, item, gate):
    root = tmp_path_factory.mktemp(f"game_message_{room}")
    project = message_project(root, room, entry, item, gate)
    assert build_project(project, root / "build", game=True) == 0
    out = root / "build" / "msg_project-game"
    prelude = f"local FROZEN, DURING_AT, LATE_AT, AFTER_WAIT, SETTLE = {FROZEN}, {DURING_AT}, {LATE_AT}, {AFTER_WAIT}, {SETTLE}\n"
    rom = out / "template-game.nes"
    result = run_rom(rom, load_symbols(out / "template-game.lbl"), prelude + lua("game_message.lua"), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def popup_run(tmp_path_factory, room, entry, item, gate):
    """The game ROM with the Ability_Gate (-D GATES) of message_project, run with the popup script of test_message_popup.py (game_message_popup.lua). Returns (result, rom)."""
    import test_message_popup as tmp                    # imported here: test_message_popup imports this module
    root = tmp_path_factory.mktemp(f"game_message_{room}")
    project = message_project(root, room, entry, item, gate)
    assert build_project(project, root / "build", game=True) == 0
    out = root / "build" / "msg_project-game"
    prelude = f"local FROZEN, DURING_AT, AFTER_WAIT, SETTLE = {FROZEN}, {tmp.DURING_AT}, {tmp.AFTER_WAIT}, {tmp.SETTLE}\n"
    rom = out / "template-game.nes"
    result = run_rom(rom, load_symbols(out / "template-game.lbl"), prelude + lua("game_message_popup.lua"), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result, rom
@pytest.fixture(scope="module")
def vmessage(tmp_path_factory):
    return popup_run(tmp_path_factory, "climb", (48, 380), (88, 400), (112, 608, "down"))
@pytest.fixture(scope="module")
def hmessage(tmp_path_factory):
    return popup_run(tmp_path_factory, "start", (24, 152), (88, 134), (744, 128, "east"))      # task 30: the Room lost its top row, every y is 16 smaller
def message_tiles():
    text = yaml.safe_load((PROJECT / "config" / "text.yaml").read_text())
    return [text_to_tiles(line, "strings.msg.boots", "text.yaml", charmap_of({"text.yaml": text})) for line in MESSAGE_LINES]
def popup_shots(run):
    import test_message_popup as tmp
    result, rom = run
    return tmp.Shot(result, "before"), tmp.Shot(result, "during"), tmp.Shot(result, "after"), rom
def camera_of(shot):
    return tuple(shot.vars[k] for k in ("camera_x", "camera_y", "camera_nt"))
def series(run):
    import test_message_popup as tmp
    return tmp.series(run[0])
def outside_box_differences(before, during):
    import test_message_popup as tmp
    top, bottom = tmp.band_of(during.vars)
    return [(x, y) for y in range(48, 240) if not top <= y < bottom for x in range(256)
            if (x, y) not in before.mask and (x, y) not in during.mask and before.png[y][x] != during.png[y][x]]
def picture_differences(a, b):
    return [(x, y) for y in range(48, 240) for x in range(256) if (x, y) not in a.mask and (x, y) not in b.mask and a.png[y][x] != b.png[y][x]]
def popup_text_cells_wrong(shot, vertical):
    """The cells of the popup box in `shot` that differ from the 3 lines of MESSAGE_LINES (through the character map), the border Tiles and Tile 0 (test_message_popup.expected_cells)."""
    import test_message_popup as tmp
    v = shot.vars
    assert v["lines"] == 3 and v["state"] == 2 and bool(v["vert"]) == vertical, v
    want = tmp.expected_cells(v, message_tiles())
    want.update({o + (0x400 if v["vert"] else 0x800): t for o, t in list(want.items())})
    return [(hex(o), shot.nt[o], t) for o, t in want.items() if shot.nt[o] != t]
@emulator
def test_a_vertical_room_shows_the_popup_text_tiles_in_the_band_with_the_camera_unchanged(vmessage):
    """Was: the text Tiles in the ring slots with the Camera moved onto a slot and no Sprite over the text (Message_Screen). Now: the popup box holds the 3 text lines exactly, the Camera is not moved (it is off a slot, so
    the old aligning would show), the Room is visible around the box, and the Sprites stay."""
    before, during, after, rom = popup_shots(vmessage)
    assert before.vars["rl_type"] == 2 and before.vars["camera_y"] % 16 != 0, before.vars              # RL_VERTICAL, and the Camera is not on a slot
    assert popup_text_cells_wrong(during, True) == []
    assert camera_of(during) == camera_of(before)
    assert outside_box_differences(before, during) == []
    assert any(y != 0xFF for y in during.oam[0::4]), "the Sprites are drawn over the Room"
@emulator
def test_a_vertical_room_has_the_playfield_back_after_the_message(vmessage):
    """The Camera, the Room state and the Playfield picture are as before the popup, and no Room cell of the nametables changed."""
    before, during, after, rom = popup_shots(vmessage)
    assert camera_of(after) == camera_of(before) and after.vars["state"] == 0 and after.vars["rl_type"] == before.vars["rl_type"] and after.vars["rl_ring"] == before.vars["rl_ring"]
    hud = set(range(0xC0)) | set(range(0x3C0, 0x3C8)) | set(range(0x400, 0x4C0))      # task 30: the HUD_Band is tile rows 0 to 5
    changed = [i for i in range(len(before.nt)) if before.nt[i] != after.nt[i] and i not in hud and before.nt[i]]
    assert not changed, [hex(i) for i in changed[:20]]
    assert picture_differences(before, after) == []
    assert any(during.nt[i] != before.nt[i] for i in range(len(before.nt)) if i not in hud)         # and the popup did change the nametable while it showed
@emulator
def test_a_vertical_room_freezes_the_player_for_the_display_and_never_lags(vmessage):
    fr = series(vmessage)
    frozen = [f for f in fr if int(f["st"]) == FROZEN]
    assert MESSAGE_FRAMES <= len(frozen) <= MESSAGE_FRAMES + 8, len(frozen)                       # the hold, then the restore of the band, still frozen
    assert all((f["x"], f["y"]) == (frozen[0]["x"], frozen[0]["y"]) for f in frozen)
    assert not any(int(f["lag"]) for f in fr), [i for i, f in enumerate(fr) if int(f["lag"])]
@emulator
def test_a_horizontal_room_still_shows_the_popup_text_and_restores_the_room_in_the_game_rom(hmessage):
    """Was: a row of the page holds the line (weak: `or got != [0]*32`). Now: every text and border cell of the box is as modelled, the Room is visible around the box, and the picture and the nametables after equal before."""
    before, during, after, rom = popup_shots(hmessage)
    assert before.vars["rl_type"] == 1, before.vars                                              # RL_HORIZONTAL
    assert popup_text_cells_wrong(during, False) == []
    assert camera_of(during) == camera_of(before) == camera_of(after)
    assert outside_box_differences(before, during) == []
    assert picture_differences(before, after) == []
    assert [i for i in range(0xC0, 4096) if not 0x400 <= i < 0x4C0 and before.nt[i] and after.nt[i] != before.nt[i]] == []
    assert not any(int(f["lag"]) for f in series(hmessage))
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Task 14.1 part D: the Game_Hooks of the game ROM (games/game_hooks, `--game` with config/hooks.yaml registers them): enemy_defeated for an Enemy and for the Boss at the killing hit (combat.s, bank 0), game_start once
# (flow_new_game), room_exit and room_enter around a Transition_Scroll, and their cycles. One run: test_harness/lua/game_hooks.lua.
HOOKS_PROJECT = REPO / "games" / "game_hooks"
HK_GAME_START, HK_ROOM_ENTER, HK_ROOM_EXIT, HK_ENEMY_DEFEATED = 0, 1, 2, 4
LC_DYING = 5
@pytest.fixture(scope="module")
def hooks_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_hooks")
    assert build_project(HOOKS_PROJECT, root / "build", game=True) == 0
    out = root / "build" / "game_hooks-game"
    result = run_rom(out / "game_hooks-game.nes", load_symbols(out / "game_hooks-game.lbl"), lua("game_hooks.lua"), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    assert result.info["end"] == "after", result.info["end"]
    raw = bytes.fromhex(result.info["log"])
    records = [tuple(raw[i:i + 4]) for i in range(0, 40, 4)][:int(result.info["n"])]
    defeats = [dict(zip(("frame", "slot", "arch", "boss_state", "boss_health", "room", "enemy_state", "boss_flags"), (int(v) for v in d.split(":")))) for d in result.info["defeat"].split(";") if d]
    tx = [(k, int(c), int(f)) for k, c, f, _ in (i.split(":") for i in result.info["tx"].split(";") if i)]
    return result, records, defeats, tx
@emulator
def test_game_start_fires_once_and_the_log_is_in_the_order_of_the_route(hooks_run):
    _, records, _, _ = hooks_run
    events = [r[0] for r in records]
    assert events.count(HK_GAME_START) == 1 and events[0] == HK_GAME_START, records                          # flow_new_game fires it; the loop of the tours (tour.c) is not in this ROM (tour.c's site is #ifndef FLOW)
    assert events[1:] == [HK_ROOM_ENTER, HK_ENEMY_DEFEATED, HK_ROOM_EXIT, HK_ROOM_ENTER, HK_ENEMY_DEFEATED, HK_ROOM_EXIT, HK_ROOM_ENTER], records      # game_start, then room_enter of the first Room (the New Game's own fade ends in flow.c)
    assert [r[1] for r in records if r[0] == HK_ROOM_ENTER] == [0, 2, 0] and [r[1] for r in records if r[0] == HK_ROOM_EXIT] == [0, 2], records      # start, hub (through the east Doorway), start again (the west Doorway of hub)
@emulator
def test_an_enemy_fires_enemy_defeated_at_the_killing_hit(hooks_run):
    _, records, defeats, _ = hooks_run
    first = defeats[0]
    assert (first["slot"] < 4, first["arch"], first["room"]) == (True, 0, 0), first                          # the pool slot, the Enemy definition 0 (grunt, bit 7 clear), Room start
    assert first["enemy_state"] >> 5 == LC_DYING, first                                                        # the hook runs in the hit that kills, not later: the Enemy is dying, not yet free
    assert [r for r in records if r[0] == HK_ENEMY_DEFEATED][0][1:3] == (first["slot"], 0)
@emulator
def test_the_boss_fires_enemy_defeated_at_the_killing_hit_once(hooks_run):
    _, records, defeats, _ = hooks_run
    assert len(defeats) == 2, defeats                                                                          # the Enemy and the Boss; boss.c's despawn site (240 frames later) added no third
    boss = defeats[1]
    assert (boss["slot"], boss["arch"], boss["room"]) == (4, 0x80, 2), boss                                    # the Boss_Slot (after the 4 pool entries), the Boss id with bit 7, Room hub
    assert boss["boss_state"] >> 5 == LC_DYING and boss["boss_health"] == 0, boss                              # at the killing hit: the Boss is dying with no Health, the defeat animation (60 frames) has not run
    assert [r for r in records if r[0] == HK_ENEMY_DEFEATED][1][1:3] == (4, 0x80)
# The cycles of the two Transition_Scrolls of the route, with a real room_exit and room_enter hook call (engine/docs/cpu-budget.md, "Game ROM (task 14.1)"). Main loop frame = frame_begin to frame_end (an NMI that
# lands inside, because the frame lags, is counted). LOOP_BUDGET is the 23,980 cycles of the cpu-budget document (29,780 less the NMI, the Sound_Engine and the IRQs).
LOOP_BUDGET = 23980
def transition_frames(tx):
    """[(first, [mid...], last)] for each Transition_Scroll of the route: the cycles of its first, middle and last main loop frames."""
    out = []
    for kind, cycles, _frame in tx:
        if kind == "first":
            out.append([cycles, [], None])
        elif kind == "mid":
            out[-1][1].append(cycles)
        else:
            out[-1][2] = cycles
    return out
@emulator
def test_the_transition_scroll_frames_with_room_hooks_never_lag(hooks_run):
    result, _, _, tx = hooks_run
    scrolls = transition_frames(tx)
    assert len(scrolls) == 2 and all(s[2] is not None for s in scrolls), tx
    (first_a, mids_a, last_a), (first_b, mids_b, last_b) = scrolls                                           # start to hub (the Boss Room), then hub to start
    assert first_a <= LOOP_BUDGET and first_b <= LOOP_BUDGET, (first_a, first_b)                                # the exit hook, transition_begin and the first step
    assert max(mids_a + mids_b) <= 14500, max(mids_a + mids_b)                                                 # a scroll frame (a column queued)
    assert last_b <= LOOP_BUDGET, last_b                                                                        # the arrival in start (no Boss)
    # The arrival in the Boss Room hub (the Boss, the seal, the reward, the title card and the music request) measured 27,352 cycles: over the 23,980 main-loop line of the cpu-budget document, under one
    # NMI interval. The room_enter hook is fired at the start of the next pass (rules.c tf_enter, game.c), so that frame does not lag (with the hook on the arrival frame it was 29,376 and lagged). The
    # arrival frame is carried to task 15 with the entry wave move of 10.8a item 14 (tasks.md).
    assert LOOP_BUDGET < last_a <= 27500, last_a
    assert int(result.info["measure_lag_frames"]) == 0, (result.info["measure_lag_frames"], result.info.get("measure_lag_first_frame"))
@emulator
def test_a_room_hook_call_costs_about_570_cycles_in_hook_call(hooks_run):
    figures = {n: (int(c), int(m)) for n, c, m in (i.split(":") for i in hooks_run[0].info["hookc"].split(";"))}
    assert figures["hook_room_enter"][0] == 3 and figures["hook_room_exit"][0] == 2 and figures["hook_call"][0] == 8, figures
    assert figures["hook_room_enter"][1] <= 500 and figures["hook_call"][1] <= 650, figures                      # the function alone (423) and hook_call with the function inside (570); call_bank's two bank switches are outside
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Task 14.1 part D: the Environment (env.c, -D ENV; 13A.10, R10.26) and the drifting Metatile (-D DRIFT; 13B.6, R54) in the game ROM, in games/game_env (a copy of the template with an Area Environment `desert`: a drain of
# 2 Health every 60 frames, key item Canteen; the sound event `damage`; belt_right under the start of Room start; the Item `canteen` in hub). One run: test_harness/lua/game_env.lua.
ENV_PROJECT = REPO / "games" / "game_env"
AEV_DAMAGE, AEV_ABILITY = 4, 6                                              # audio_events.py EVENTS
DAMAGE_EFFECT = 1                                                           # audio.yaml: death is effect 0, damage effect 1
DRIFT_STEP = 128                                                            # belt_right: 0.5 pixel a frame, in 1/256 pixel
ST_DEAD, ST_FROZEN = 6, 7
FRAME_FIELDS = ("pt", "phase", "tf", "state", "drift", "x24", "health", "inv", "flags", "vis", "env_t", "calls", "envcyc")
@pytest.fixture(scope="module")
def env_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_env")
    assert build_project(ENV_PROJECT, root / "build", game=True) == 0
    out = root / "build" / "game_env-game"
    result = run_rom(out / "game_env-game.nes", load_symbols(out / "game_env-game.lbl"), lua("game_env.lua"), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    assert result.info["end"] == "after" and result.info["key"] == "1", result.info["end"]
    frames = [dict(zip(FRAME_FIELDS, (int(v) for v in f.split(":")))) for f in result.info["fr"].split(";")]
    events = [tuple(int(v) for v in e.split(":")) for e in result.info["ev"].split(";") if e]
    sfx = [tuple(int(v) for v in e.split(":")) for e in result.info["sfx"].split(";") if e]
    return result, frames, events, sfx
def play_frames(frames):
    return [f for f in frames if f["phase"] == 0]
@emulator
def test_a_drain_loss_plays_the_damage_sound_and_the_player_flashes(env_run):
    _, frames, events, sfx = env_run
    play = play_frames(frames)
    losses = [i for i in range(1, len(play)) if play[i]["health"] < play[i - 1]["health"]]
    assert len(losses) >= 8 and all(play[i - 1]["health"] - play[i]["health"] == 2 for i in losses), losses     # 2 Health every 60 frames until the key item
    damage = [f for f, e in events if e == AEV_DAMAGE]
    assert len(damage) == len(losses) and all(b - a == 60 for a, b in zip(damage, damage[1:])), damage         # one AEV_DAMAGE for each loss, 60 frames apart
    assert all(any(f2 == f1 + 1 for f2, e in sfx if e == DAMAGE_EFFECT) for f1 in damage), (damage, sfx)        # and the Sound_Engine starts the damage effect in the next frame
    whole = 0
    for i in losses:
        window = play[i:i + 60]
        assert window[0]["inv"] >= 58 and window[0]["flags"] & 8, window[0]                                     # the invincibility frames (PH_INVINCIBLE) start with the loss
        if all(f["tf"] == 0 and f["state"] != ST_FROZEN for f in window):                                         # a window with no scroll and no Message_Screen in it
            shown = [f["vis"] for f in window]
            assert shown.count(0) >= 20 and shown.count(1) >= 20, shown                                          # the flicker of R19.2: the Player's Sprites come and go
            whole += 1
    assert whole >= 5, whole
    assert all(f["vis"] == 1 for f in play if f["inv"] == 0 and f["tf"] == 0 and f["state"] not in (ST_DEAD, ST_FROZEN)), "a Sprite is hidden with no invincibility"
@emulator
def test_the_key_item_stops_the_drain_and_the_counter(env_run):
    result, frames, events, _ = env_run
    pick = [f for f, e in events if e == AEV_ABILITY]
    assert len(pick) == 1, events                                                                              # the Item canteen grants the Ability Canteen (the key of the drain)
    after = play_frames(frames)[-250:]
    assert len({f["health"] for f in after}) == 1 and {f["env_t"] for f in after} == {0}, after[:3]
    assert [f for f, e in events if e == AEV_DAMAGE][-1] < pick[0]
@emulator
def test_env_frame_runs_once_in_every_gameplay_frame_and_never_in_a_fade_frame(env_run):
    _, frames, _, _ = env_run
    arrival = [b for a, b in zip(frames, frames[1:]) if a["tf"] != 0 and b["tf"] == 0]                          # the frame that ends a Transition_Scroll (the arrival) is not a gameplay frame either
    assert len(arrival) == 1 and arrival[0]["calls"] == 0, arrival
    message = [f for f in frames if f["phase"] == 0 and f["tf"] == 0 and f["state"] == ST_FROZEN]               # task 14.2 part A: the canteen's Ability message (message.c runs its own frames, game_play does not run)
    assert len(message) >= 180 and all(f["calls"] == 0 for f in message) and len({(f["env_t"], f["health"], f["inv"]) for f in message}) == 1, message[:2]
    gameplay = [f for f in frames if f["phase"] == 0 and f["tf"] == 0 and f is not arrival[0] and f["state"] != ST_FROZEN]
    assert len(gameplay) > 600 and all(f["calls"] == 1 for f in gameplay), [f for f in gameplay if f["calls"] != 1][:3]      # the first Playfield frame after the New Game's fade included (game.c calls it from game_play)
    assert all(f["calls"] == 0 for f in frames if f["phase"] != 0 or f["tf"] != 0), [f for f in frames if (f["phase"] != 0 or f["tf"] != 0) and f["calls"]][:3]    # no call in a fade frame or a Transition_Scroll frame
    scroll = [f for f in frames if f["tf"] != 0]
    assert len(scroll) >= 40 and len({(f["env_t"], f["health"], f["inv"]) for f in scroll}) == 1, scroll[:2]       # the whole scroll was seen, and the drain counter, Health and the invincibility stood still in it
@emulator
def test_the_player_standing_on_a_belt_is_carried_at_its_speed_in_the_game_rom(env_run):
    _, frames, _, _ = env_run
    run, best = 0, 0
    for a, b in zip(frames, frames[1:]):
        if a["phase"] == 0 and b["phase"] == 0 and a["state"] == 0 and b["state"] == 0 and a["drift"] == 1 and b["drift"] == 1 and a["tf"] == 0 and b["tf"] == 0:
            assert b["x24"] - a["x24"] == DRIFT_STEP, (a, b)                                                    # exactly 0.5 pixel a frame, standing with no input
            run += 1
            best = max(best, run)
        else:
            run = 0
    assert best >= 100, best                                                                                   # the 120 frames of standing on the belt
@emulator
def test_env_frame_cycles_in_the_game_rom_stay_inside_the_row_of_the_cpu_budget(env_run):
    _, frames, _, _ = env_run
    called = [(a, b) for a, b in zip(frames, frames[1:]) if b["calls"] == 1 and b["phase"] == 0]
    loss = [b["envcyc"] for a, b in called if b["health"] < a["health"]]
    quiet = [b["envcyc"] for a, b in called if b["health"] == a["health"]]
    assert len(loss) >= 8 and len(quiet) > 600, (len(loss), len(quiet))
    print("env_frame cycles: quiet max", max(quiet), "mean", sum(quiet) // len(quiet), "loss max", max(loss))
    assert max(quiet) <= 540 and max(loss) <= 750, (max(quiet), max(loss))                                    # the first-frame palette write is not in this route (the Area has no dark Environment); key_world's row: quiet 640, loss 767

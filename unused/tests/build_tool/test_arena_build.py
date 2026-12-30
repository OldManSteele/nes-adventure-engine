"""Task 10.7 part B1: the arena ROM (`nesbuild build games/arena --arena`: the tour loop with the combat code; tour_run, playtest.c and spawn.s in code bank 6, decision 6 of
docs/spec-proposals/combat-10-7.md). Checks: the ROM builds, two builds are byte-identical and match the pin, the combat code and the three frame calls are linked, the banks, the fixed bank
and the RAM stay inside their areas, and the ROMs that the arena build must not change (the combined ROM, the world probe, the template view-only and PLAYTEST ROMs) keep their pins.
No emulator. Long tests: none."""
from __future__ import annotations
import hashlib
import io
import re
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.rom import ARENA_FIXED_CODE_BYTES
from nesbuild.tools import REPO_ROOT
from test_combat_world_build import COMBAT_WORLD_SHA256_PREFIX, WORLD_PROBE_SHA256_PREFIX
from test_tour_build import PLAYTEST_SHA256, TEMPLATE_SHA256
ARENA_BANK6_MAX = 7935 + 8   # task 13.3 part F1: 7,935 bytes (257 free of 8,192: the OAM builder in, enemy_draw, the box and the bank 6 proj_draw out, its cold part in bank 0); 13.1 part H: 8,034; a growth beyond this needs a decision
ARENA_RAM_FREE_MIN = 5      # was 8 (decision 11: room for the pickups and the weapon HUD field of parts C and D2, both built long ago); task 13.4 part D1 spends 3 of them on the sound event state (snd_req, snd_rpri, snd_pri of sound.inc, one stream, no jingles); needs the user's approval
PROJECT = REPO_ROOT / "games" / "arena"
COMBAT_WORLD = REPO_ROOT / "games" / "combat_world"
TEMPLATE = REPO_ROOT / "games" / "template"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the arena ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
ARENA_SHA256_PREFIX = "d13f040a"      # task 15A.3 part A3 (oam_build.s shot_kind: the same behaviour in fewer cycles; the arena builds the OAM builder): was 89ba4c5f; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 6d3315f9; task 13A.12 part C2 (the redesigned HUD: weapon icon, two digit meter, PLAYER and BOSS labels, key icons; Engine parts B1 to B3, hud_table and hud.yaml of part A): was 7495e406, now 6d3315f9; task 13A.11 (the HUD message line removed from the Engine and the hud table): was d722e866, now 7495e406; task 13A.7 (the pickaxe, the flare, the sword and the spear removed, rapid_fire counts rounds, a melee start Main_Weapon; weapon_table, temp_weapon_table, Ability and text rows): was 601768f0, now d722e866; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was 13353308, now 601768f0; task 13A.3 part C (the lasso rope: oam_build.s, chr.s Tile $5E, the sprite_budget table): was 68657a10, now 13353308; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was fc84512b, now 68657a10; task 13A.1 (the Camera follows the Player on the centre, world.s): was ab1c2d64, now fc84512b; task 13.8 part C (set_area_banks in rload.c): was 65cf941f, now ab1c2d64; part B (area_chr_table in the fixed bank, nothing else changed): was 8daadea8, now 65cf941f; Player flip in place after 13.5 (oam_build.s: the Player's left-facing Sprites at x + K - dx, decision 11): now 8daadea8; was 8101605e. task 13.4 part D1 (the arena has -D SOUND_EVENTS: the SOUND_EVENT hooks of weapon.s, physics.s and grapple.s, the event half of sound.inc, the real events in audio.yaml and the effect files of make_arena.py; tour.c lost its ad hoc effect requests): was 373d3a52; task 13.3 part F2 (the OAM builder also draws the Swing, the pickups, the Grapple_Point rings and the explosion: the old draws of arena_draw_a.s, pickup_a.s and explode_a.s are gone, the flicker state covers all 6 categories, oam_build takes the blast_t, ex_r is in the fixed bank, the Sprite_Budget rows are the real use, sum 41): was 4de85b37, now 373d3a52; task 13.3 part F1b (speed, same behaviour: the hazard test pt_touching_hazard in assembler, a shorter call_bank under -D ARENA, the Enemy x of the builder, the pickup fill and the empty Grapple_Point hide without loops; the shoot frame 29,277): was 06367764, now 4de85b37; task 13.3 part F1 (the OAM builder oam_build.s draws the Player, the projectiles and the Enemies from the sprite_table; R2 maps the Shared_Sprite_Bank; the stand-in Tiles of the Swing, rings and explosion moved to $5B to $5D; the Sprite_Budget of physics.yaml; the R27.2 check of the Enemy shots, ep_check): was 3c4429c0, now 06367764; task 13.3 part E1 (SPRITE_BUDGET_ENEMIES in spawn.s; the arena has no Enemy projectile budget check until part F): was 5b5fc78e, now 3c4429c0; Charger and Chaser removed: was 33ac38ab, now 5b5fc78e; saves removed: no battery, no PRG-RAM (and the hud table name bytes are 0): was 2874a9e2, now 33ac38ab; Minibosses and homing removed: was 75619487, now 2874a9e2; crawl and water removed: was 081b3b2b, now 75619487; task 13.1 part H (decision 3 of docs/spec-proposals/hud-13-1.md: the weapon field of the status line is replaced by the Weapon_Meter of hud_a.s, hud.yaml weapon_meter, the stripes of the --hud ROM, weapon.s calls the flash hook; was c95266db); earlier: engine fix list item 15 (task 10.8a, decision 42, R29.1, R29.32: Spawn_Grace, default 25 frames: the `enemy_grace` counter byte, `grace_tick` and the grace table; was 80e27ea8); earlier: engine fix list item 14 arrival safety (task 10.8a, the user's decision: no Enemy can touch or shoot the Player in the first 60 frames at an arrival point; the yard walker at x 170, the cellar gunner at x 232 and first wave at x 60; map data only, no engine change; was da204804); earlier: engine fix list item 14 follow-up (task 10.8a, decisions 41 and 43, R29.20, R29.24, R29.31: the entry wave spawns in the Room load in one pass, enemy.c room_enter_enemies, sp_entry removed; the Room load clears the Enemy projectiles: an engine change on purpose; was c9e395e4); earlier: engine fix list item 14 (task 10.8a, decision 41, R29.8, R29.31: spawn.s spawns a placement only outside the Camera_View after the entry wave, sp_entry in enemy.c: an engine change on purpose; was 15a4b601); earlier: task 10.8 wrap-up (Max_Active_Enemies 4 in the arena; combat.s loops over enemy_pool_last, enemy_pool_size: engine changes on purpose; was 004ab409); earlier: explode_frame in assembler (explode_a.s, bank 2; was 44a3e624, every pass hashes the same); earlier: task 10.8 (shared spawn.s, enemy_a.s, enemy.c, proj.s, eproj.s changed on purpose; was 364b77e4); earlier: engine fix list item 13 (explode_frame without goto: cc65 put data words at its start, a BRK on every shot; the grenade thrown further, the explosion drawn by explode.c, pool_has_free moved to bank 2) changed it on purpose; was a417d2a7 ; engine fix list items 8 to 12 (the spear drawn longer and touching the Player, the pause holds the whole game, the Lasso reaches only points above the feet, the five sound effects, a shot pattern that does not fit the free slots is refused and the buckshot limits) changed it on purpose; was 8b38259b ; engine fix list item 7 (the grapple reaches a point only within 16 px in x, GP_REACH_X in grapple.s; Grapple_Points on ledge edges with a computed landing) and the lasso Room (L2 at columns 10 to 12, the points on the left ends of L1 and L2, the flare at 184, 72) changed it on purpose; was a3ba31d0 ; engine fix list item 6 (the Grapple_Point rings: grapple_draw in arena_draw_a.s, with the early exit for a Room without points, OAM 48 to 55, Tile $07 of chr.s, tx_oam_count 48 in tour.c) changed it on purpose; was d29be35e ; engine fix list item 5 (wisp_pair removed; the pickup letters: 8 byte pickup records, Tiles $41 to $5A of chr.s, pickup_frame draws byte 7) changed it on purpose; was 123641c5 ; engine fix list item 4 (the tower zapper on the plank of row 23; the spear 24 by 4 at offset 8, -2; the bar Tile $06 of chr.s and swing_tiles under ARENA) changed it on purpose; was 8bd89145 ; engine fix list item 3 (one-way platforms for Enemies: SOLIDY kinds, scolp, the crossing test in solid_y) changed it on purpose; was cef6f889 ; engine fix list item 2 (the Sine_Flyer flies its own way and turns at the Room ends, enemy_sine_h) changed it on purpose; was 7ddb2d6a ; engine fix list item 1 (2 by 2 projectiles: the dot Tile $05 of chr.s and PROJ_STANDIN_TILE in proj.s under ARENA, the spark hitbox 2 by 2) was 7a170c56 ; task 10.7 fix pass H1 (was 73071dc8): the arena loop draws the Player and Enemy projectiles (and sets the other axis of cam_x, vcam_y to 0), the Enemies use the 8 by 16 `figure` Sprite (2 OAM entries each, ENEMY_SPRITE_BUDGET_STUB 10 under ARENA), placements moved, tx_oam 8 to 47. Part G1b (was 891736dd): tour.c calls wpn_death in the arena loop on the frame the Player is DEAD and a Temporary_Weapon or Swing is live (decision 25, R23.31). Part G0 (was c85fa2cc): pickup_collect calls ability_grant(p[6]) for a Special_Item, p[6] the Ability id from the pickups.txt value column (decision 24). Part D3 (was 3a5fe891 in part F): enemy_draw, pickup_frame, the Swing tile loop and the Player box in assembler (arena_draw_a.s, pickup_a.s, bank 6), the weapon field in two looks (name, count) and one HUD entry a frame, the spawn scan every 4th frame while a pool entry is free (tour.c). Part F (was fa944699 in part E2): the music is Mars only: audio.yaml has the tracks meadow (Mars, both Areas) and intro (the jingle cut from Mars), no Theme or Blip; Canyon music is meadow. Part E2 (was b539ee0c in part E1): the arena enemies.yaml (walker, wave, gunner, zapper) and Enemy placements in every Room but armory (cellar: 7). Part E1 (was 919a905e in part D2): the arena's own six Rooms (yard, range, tower, armory, cellar, lasso), their connections, starting_state and pickups.txt. Part D2: the weapon field of the status line (playtest.c hud_weapon_text, every 4th frame, generated weapon_names.h) and the SELECT call in tour.c. Part D1 (was 95314f08 in part C): arena_draw.c (enemy_draw, swing_draw, bank 6), their two calls and the outgoing OAM range 24/24 in tour.c. Part C: pickup.c (pickup_frame, bank 6), the generated pickup table, the call and the outgoing OAM range in tour.c; before: B2b seeded Enemy_Random from physics.yaml random_seed
def segment_sizes(map_file) -> dict:
    text = map_file.read_text()
    return {m.group(1): int(m.group(4), 16) for m in re.finditer(r"^(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+\d+$", text, re.M)}
def labels(lbl_file) -> set:
    return set(re.findall(r"^al [0-9A-F]+ \.(\w+)$", lbl_file.read_text(), re.M))
def sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, arena=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "arena-arena", root / "b" / "arena-arena"
def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b = built
    assert sha(a / "arena-arena.nes") == sha(b / "arena-arena.nes")
    assert sha(a / "arena-arena.nes").startswith(ARENA_SHA256_PREFIX)
def test_the_combat_code_and_the_tour_loop_are_linked(built):
    names = labels(built[0] / "arena-arena.lbl")
    assert {"_enemy_frame", "_spawn_frame", "_combat_frame", "_tour_run", "_transition_frame", "_wpn_frame"} <= names
    assert {"_wp_frz", "_wp_op", "_cp_op"}.isdisjoint(names)            # no probe is linked
def test_the_loop_and_playtest_code_are_in_bank_6_next_to_spawn_s(built):
    text = (built[0] / "arena-arena.map").read_text()
    mods = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"^(\w+\.o):", line)
        if m:
            cur = mods.setdefault(m.group(1), {})
        elif cur is not None and (m := re.match(r"^\s+(\w+)\s+Offs=\w+\s+Size=([0-9A-F]+)", line)):
            cur[m.group(1)] = int(m.group(2), 16)
    assert mods["tour.o"].get("BANK6", 0) > 0 and mods["playtest.o"].get("BANK6", 0) > 0 and mods["spawn.o"].get("BANK6", 0) > 0
    assert "BANK4" not in mods["tour.o"] and "BANK4" not in mods["playtest.o"]
def test_the_banks_the_fixed_bank_and_ram_stay_inside_their_areas(built):
    s = segment_sizes(built[0] / "arena-arena.map")
    for bank in ("BANK0", "BANK2", "BANK4", "BANK6"):
        assert 0 < s[bank] <= 8192, bank
    assert s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= ARENA_FIXED_CODE_BYTES
    assert s["GDFIX"] + s["FIXTBL"] + s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= 0x2000
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= 1152 - ARENA_RAM_FREE_MIN
    assert s["ZEROPAGE"] + s["TESTZP"] <= 256
def test_the_other_roms_keep_their_pins(tmp_path):
    assert build_project(COMBAT_WORLD, tmp_path, combat_world=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "combat_world-combatworld" / "combat_world-combatworld.nes").startswith(COMBAT_WORLD_SHA256_PREFIX)
    assert build_project(TEMPLATE, tmp_path, world=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "template-world" / "template-world.nes").startswith(WORLD_PROBE_SHA256_PREFIX)
    assert build_project(TEMPLATE, tmp_path, out=io.StringIO(), err=io.StringIO()) == 0
    assert build_project(TEMPLATE, tmp_path, playtest=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "template" / "template.nes") == TEMPLATE_SHA256
    assert sha(tmp_path / "template-playtest" / "template-playtest.nes") == PLAYTEST_SHA256

def symbols(lbl_file) -> dict:
    return {m.group(2): int(m.group(1), 16) for m in re.finditer(r"^al ([0-9A-F]+) \.(\w+)$", lbl_file.read_text(), re.M)}
def test_wpn_main_is_a_constant_and_proj_active_is_proj_count(built):
    """Part B2: no RAM byte for wpn_main (weapon.s reads START_MAIN_WEAPON of config_generated.inc), proj_active is the address of proj_count."""
    sym = symbols(built[0] / "arena-arena.lbl")
    assert "_wpn_main" not in sym
    assert sym["_proj_active"] == sym["_proj_count"]
    assert (built[0] / "generated" / "config_generated.inc").read_text().splitlines()[1] == "START_MAIN_WEAPON = 1"      # thin_blade, the melee Main_Weapon of the Starting_State (pistol is row 0, a ranged row that no Starting_State names)
    assert re.search(r"#define START_MAIN_WEAPON\s+1\b", (built[0] / "generated" / "config_generated.h").read_text())
def test_the_status_line_has_no_x_and_y_and_the_ram_has_room_for_the_next_parts(built):
    s = segment_sizes(built[0] / "arena-arena.map")
    assert 1152 - (s["DATA"] + s["BSS"] + s["TESTBSS"]) >= ARENA_RAM_FREE_MIN
def test_the_enemy_seed_is_the_physics_random_seed_and_the_default_is_44257(built, tmp_path):
    """Part B2b (decision 13): enemy.c uses CFG_RANDOM_SEED under ARENA; it equals physics.yaml random_seed, 44257 when absent, and a changed value changes the ROM."""
    import shutil
    import yaml
    from nesbuild.codegen import config_constants
    seed = yaml.safe_load((PROJECT / "config" / "physics.yaml").read_text()).get("random_seed")
    expect = 44257 if seed is None else seed
    header = (built[0] / "generated" / "config_generated.h").read_text()
    assert int(re.search(r"#define CFG_RANDOM_SEED\s+(\d+)", header).group(1)) == expect
    assert [k.value for k in config_constants({"physics.yaml": {}}, {})[0] if k.name == "CFG_RANDOM_SEED"] == [44257]
    assert [k.value for k in config_constants({"physics.yaml": {"random_seed": 123}}, {})[0] if k.name == "CFG_RANDOM_SEED"] == [123]
    proj = tmp_path / "arena"
    shutil.copytree(PROJECT, proj)
    text = (proj / "config" / "physics.yaml").read_text()
    (proj / "config" / "physics.yaml").write_text(re.sub(r"(?m)^random_seed:.*\n", "", text) + "random_seed: 123\n")
    assert build_project(proj, tmp_path / "out", arena=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert int(re.search(r"#define CFG_RANDOM_SEED\s+(\d+)", (tmp_path / "out" / "arena-arena" / "generated" / "config_generated.h").read_text()).group(1)) == 123
    assert sha(tmp_path / "out" / "arena-arena" / "arena-arena.nes") != sha(built[0] / "arena-arena.nes")

# ---- task 10.7 part C: the pickup table (decision 1) and its code
def _pickups(models_dir=PROJECT):
    from nesbuild import pickups
    import yaml
    weapons = yaml.safe_load((models_dir / "config" / "weapons.yaml").read_text())
    rooms = [r for a in yaml.safe_load((models_dir / "config" / "areas.yaml").read_text())["areas"] for r in a["rooms"]]
    return pickups, weapons, rooms
def _models(weapons):
    import yaml
    return {"weapons.yaml": weapons, "abilities.yaml": yaml.safe_load((PROJECT / "config" / "abilities.yaml").read_text())}
def test_a_special_item_pickup_carries_the_ability_id_of_its_weapon_in_the_value_column():
    """Decision 24: the 7th byte of a Special_Item record is the abilities.yaml id of the weapon's `ability` (dynamite_blast 3, lasso 4, melee_special 7, zap_special 8; 5 and 6 stay reserved); a Temporary_Weapon keeps its amount.
    The Lasso's id is the one the Grapple_Points of the lasso Room name."""
    pickups, weapons, rooms = _pickups()
    import yaml
    ids = {a["name"]: a["id"] for a in yaml.safe_load((PROJECT / "config" / "abilities.yaml").read_text())["abilities"]}
    want = {"dynamite_blast": ids["Dynamite"], "melee_special": ids["Melee_Skill"], "lasso": ids["Lasso"], "zap_special": ids["Zap_Skill"]}
    assert want == {"dynamite_blast": 3, "melee_special": 7, "lasso": 4, "zap_special": 8}
    mains = len(weapons["main_weapons"])
    got = {}
    for p in pickups.read_pickups(PROJECT / pickups.FILE_NAME, rooms, _models(weapons)):
        if p.kind & pickups.SPECIAL:
            got[weapons["special_items"][(p.kind & 0x7F) - mains]["name"]] = p.value
        else:
            assert 1 <= p.value <= 255
    assert got == want
    rec = pickups.encode(pickups.read_pickups(PROJECT / pickups.FILE_NAME, rooms, _models(weapons)))
    assert len(rec) == 7 * pickups.RECORD + 1 and pickups.RECORD == 8               # 7 pickups (Minibosses and homing removed: wisp was the 8th), the letter Tile is byte 7
    letters = {"rapid_fire": "R", "buckshot": "B", "timed_burst": "T", "dynamite_blast": "D", "melee_special": "M", "lasso": "L", "zap_special": "Z"}
    names = [l.split("#", 1)[0].split()[4] for l in (PROJECT / pickups.FILE_NAME).read_text().splitlines() if l.split("#", 1)[0].split()]
    got = sorted(pickups.read_pickups(PROJECT / pickups.FILE_NAME, rooms, _models(weapons)), key=lambda p: (p.room, p.x, p.y))
    assert sorted(chr(p.tile) for p in got) == sorted(letters[n] for n in names)        # each pickup carries its weapon's letter
def test_the_pickup_table_in_the_rom_is_the_table_of_pickups_txt(built):
    """Round trip: pickups.txt -> read_pickups -> encode -> the bytes in the ROM -> decode gives the same pickups; the symbols exist, bank 6 holds pickup_frame, RAM grew by 3 bytes only."""
    pickups, weapons, rooms = _pickups()
    models = _models(weapons)
    want = pickups.read_pickups(PROJECT / pickups.FILE_NAME, rooms, models)
    assert want and pickups.decode(pickups.encode(want)) == want
    rom = (built[0] / "arena-arena.nes").read_bytes()
    blob = pickups.encode(want)
    assert rom.count(blob) == 1 and pickups.decode(rom[rom.find(blob):]) == want
    sym = symbols(built[0] / "arena-arena.lbl")
    assert {"_pickup_table", "_pickup_frame", "_pk_mask", "_pk_loads", "_pk_room"} <= set(sym)
    assert 0x8000 <= sym["_pickup_frame"] < 0xA000
    assert all(sum(1 for p in want if p.room == r) <= pickups.MAX_PER_ROOM for r in {p.room for p in want})
def test_the_table_covers_every_weapon_kind_of_tasks_10_1_and_10_6(built):
    """straight, spread, arc, detonation, full-screen radius, melee Swing, hybrid swing projectile, use-limited, time-limited, Item_Ammo Special_Item and the Lasso."""
    pickups, weapons, rooms = _pickups()
    import yaml
    motion = {p["name"]: p for p in yaml.safe_load((PROJECT / "config" / "projectiles.yaml").read_text())["projectiles"]}
    mains = sorted(weapons["main_weapons"], key=lambda w: w["name"])
    temps = sorted(weapons["temporary_weapons"], key=lambda w: w["name"])
    specials = weapons["special_items"]
    kinds = set()
    for p in pickups.read_pickups(PROJECT / pickups.FILE_NAME, rooms, _models(weapons)):
        if p.kind & pickups.SPECIAL:
            s = specials[(p.kind & 0x7F) - len(mains)]
            w = s.get("weapon")
            kinds.add("lasso" if s.get("action") == "utility" and s["name"] == "lasso" else "item_ammo")
            if s.get("action") == "utility":
                continue
        else:
            w = temps[p.kind]
            kinds.add("time_limited" if w.get("seconds") else "use_limited")
        if w["kind"] == "melee":
            kinds.add("swing_projectile" if w.get("swing_projectile") else "melee_swing")
            continue
        proj = motion[w["projectile"]]
        kinds.add(proj["motion"])
        if (w.get("shot_pattern") or {}).get("count", 1) > 1:
            kinds.add("spread")
        det = proj.get("detonation")
        if det:
            kinds.add("detonation")
            if det["radius"] == "screen":
                kinds.add("full_screen_radius")
    import yaml as _yaml
    start = _yaml.safe_load((PROJECT / "config" / "starting_state.yaml").read_text())["main_weapon"]
    if next(w for w in weapons["main_weapons"] if w["name"] == start)["kind"] == "melee":
        kinds.add("melee_swing")                                       # task 13A.7: the Swing is the Main_Weapon of the Starting_State (no melee pickup is left)
    assert kinds >= {"straight", "spread", "arc", "detonation", "full_screen_radius", "melee_swing", "swing_projectile", "use_limited", "time_limited", "item_ammo", "lasso"}, kinds
def test_a_bad_pickup_file_is_a_build_error(tmp_path):
    from nesbuild import pickups
    from nesbuild.spike import BuildError
    _, weapons, rooms = _pickups()
    models = _models(weapons)
    for text in ("nowhere 1 2 temp buckshot 5", "yard 1 2 temp nothing 5", "yard 1 2 temp buckshot 0", "yard 1 2 temp buckshot 999", "yard 1 2 special buckshot", "yard 1 2 gift buckshot 1", "yard a 2 special lasso"):
        (tmp_path / "p.txt").write_text(text + "\n")
        with pytest.raises(BuildError):
            pickups.read_pickups(tmp_path / "p.txt", rooms, models)
    (tmp_path / "p.txt").write_text("yard 1 2 special lasso\n" * 9)
    with pytest.raises(BuildError, match="more than 8"):
        pickups.read_pickups(tmp_path / "p.txt", rooms, models)
def test_the_pickup_ram_is_three_bytes_and_the_pickup_code_is_in_bank_6(built):
    text = (built[0] / "arena-arena.map").read_text()
    m = re.search(r"^pickup\.o:\n((?:\s+\w+\s+Offs=\w+\s+Size=\w+.*\n)+)", text, re.M)
    seg = {a: int(b, 16) for a, b in re.findall(r"^\s+(\w+)\s+Offs=\w+\s+Size=([0-9A-F]+)", m.group(1), re.M)}
    assert seg["TESTBSS"] == 3 and seg["BANK6"] > 0 and "BANK4" not in seg and "BANK0" not in seg
def test_the_draw_stand_ins_are_in_bank_6_and_use_no_ram(built):
    """Task 10.7 part D1: the Enemy and Swing stand-ins (enemy_draw, swing_draw) are code of bank 6 only, no RAM of their own, and the symbols exist. Since task 10.8 part 4 both are in
    arena_draw_a.s (swing_draw was C in arena_draw.c, which has no code left: no segment of its own in the map)."""
    text = (built[0] / "arena-arena.map").read_text()
    m = re.search(r"^arena_draw_a\.o:\n((?:\s+\w+\s+Offs=\w+\s+Size=\w+.*\n)+)", text, re.M)
    seg = {a: int(b, 16) for a, b in re.findall(r"^\s+(\w+)\s+Offs=\w+\s+Size=([0-9A-F]+)", m.group(1), re.M)}
    assert seg["BANK6"] > 0 and set(seg) == {"BANK6"}
    assert re.search(r"^arena_draw\.o:\n\s+\w+\s+Offs=", text, re.M) is None
    assert "_swing_draw (arena_draw_a.o)" in text
    lbl = (built[0] / "arena-arena.lbl").read_text()
    assert " ._swing_draw\n" in lbl
    assert " ._enemy_draw\n" not in lbl                                 # task 13.3 part F1: the OAM builder (oam_build.s) draws the Enemies from the sprite_table
def test_the_fast_draws_and_status_line_are_in_bank_6_and_bank_0_keeps_no_arena_draw(built):
    """Task 10.8 part 4: the arena's pt_draw_hud (and the queue and the digits; the weapon field is gone since task 13.1 part H) is assembler of arena_draw_a.s, and proj_draw and proj_draw_enemy are the bank 6 versions of
    proj.s (a plain call from tour_run, not the call_bank trampoline); the bank 0 draw of proj.s is not in the arena ROM, the other ROMs keep it."""
    text = (built[0] / "arena-arena.map").read_text()
    for sym in ("_pt_draw_hud", "_hud_send", "_hud_hp", "_hud_velocity", "_hud_state"):
        assert f"{sym} (arena_draw_a.o)" in text, sym
    lbl = {name: int(addr, 16) for addr, name in re.findall(r"^al ([0-9A-F]{6}) \.(\S+)$", (built[0] / "arena-arena.lbl").read_text(), re.M)}
    start = {m.group(1): int(m.group(2), 16) for m in re.finditer(r"^(\w+)\s+([0-9A-F]{6})\s+[0-9A-F]{6}\s+[0-9A-F]{6}\s+\d+$", text, re.M)}
    def bank6_range(mod):
        m = re.search(rf"^{mod}\.o:\n((?:\s+\w+\s+Offs=\w+\s+Size=\w+.*\n)+)", text, re.M)
        off, size = re.search(r"^\s+BANK6\s+Offs=([0-9A-F]+)\s+Size=([0-9A-F]+)", m.group(1), re.M).groups()
        return start["BANK6"] + int(off, 16), start["BANK6"] + int(off, 16) + int(size, 16)
    assert "_proj_draw" not in lbl and "_proj_draw_enemy" not in lbl        # task 13.3 part F1: no proj_draw in the arena (the OAM builder draws the shots); the other ROMs keep the bank 0 draw
    assert "BANK6" not in re.search(r"^proj\.o:\n((?:\s+\w+\s+Offs=\w+\s+Size=\w+.*\n)+)", text, re.M).group(1)
    lo, hi = bank6_range("oam_build")
    assert lo <= lbl["_oam_build"] < hi                                     # the builder is in bank 6 with tour_run: a plain jsr
    lo, hi = bank6_range("arena_draw_a")
    assert lo <= lbl["_pt_draw_hud"] < hi and lo <= lbl["_swing_draw"] < hi
    src = (REPO_ROOT / "engine" / "src" / "tour.c").read_text()
    assert "oam_build();" in src and "pt_draw_hud();" in src

def test_the_weapon_field_is_gone_and_the_weapon_meter_of_hud_a_is_linked_in_banks_6_and_fixed(built):
    """Task 13.1 part H (was the weapon names test of task 10.7 part D2): the status line has no weapon field and no name table (weapon_names.h is not generated); hud_a.s (the --hud ROM's Weapon_Meter,
    its flash and the seconds table) is linked with the `hud` table of hud.yaml; its meter code is in bank 6 and the fixed bank (the Ammo_Warning hook is called from bank 0, the key and the seconds table
    are fixed), its RAM is 23 bytes and the RAM floor holds."""
    assert not (built[0] / "generated" / "weapon_names.h").exists()
    lbl = (built[0] / "arena-arena.lbl").read_text()
    assert " ._weapon_names\n" not in lbl and " ._hw_no_ammo\n" not in lbl and " ._hud_weapon_name\n" not in lbl and " ._wpn_select\n" in lbl
    for sym in ("_hud_update", "_hud_arena_init", "_hud_warn_hook", "_hud_table", "_hud_mk", "_hud_fcur"):
        assert f" .{sym}\n" in lbl, sym
    text = (built[0] / "arena-arena.map").read_text()
    m = re.search(r"^hud_a\.o:\n((?:\s+\w+\s+Offs=\w+\s+Size=\w+.*\n)+)", text, re.M)
    seg = {a: int(b, 16) for a, b in re.findall(r"^\s+(\w+)\s+Offs=\w+\s+Size=([0-9A-F]+)", m.group(1), re.M)}
    assert set(seg) == {"BANK6", "TESTCODE", "TESTBSS"} and seg["TESTBSS"] == 22, seg
    rom = (built[0] / "arena-arena.nes").read_bytes()
    hud = __import__("yaml").safe_load((PROJECT / "config" / "hud.yaml").read_text())["elements"]["weapon_meter"]
    from nesbuild import hud as hudlib
    models = {"hud.yaml": __import__("yaml").safe_load((PROJECT / "config" / "hud.yaml").read_text())}
    assert rom.count(hudlib.hud_table(models)) == 1 and hud["x"] == 19 and hud["y"] == 2 and hud["width"] == 2
def test_the_weapon_meter_fits_bank_6_and_leaves_the_ram_floor(built):
    s = segment_sizes(built[0] / "arena-arena.map")
    assert s["BANK6"] <= ARENA_BANK6_MAX                              # 7,642 before task 13.1 part H (the weapon field out, about 420 bytes), 8,034 after it (the Weapon_Meter in: 813 bytes of bank 6)
    assert 1152 - (s["DATA"] + s["BSS"] + s["TESTBSS"]) >= ARENA_RAM_FREE_MIN
# ---- task 10.7 part E1: the arena's Rooms
def _world():
    """The checked World of games/arena (the load stage of the build, then world_from_models)."""
    from nesbuild.build import BuildContext, stage_load
    from nesbuild.rooms import world_from_models
    from nesbuild.schema import load_schemas
    from nesbuild.validate import config_stem
    ctx = BuildContext(PROJECT, PROJECT)
    stage_load(ctx)
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    return ctx, world_from_models(ctx.models, stems, ctx.rooms)
def test_the_rooms_have_all_three_types_doorways_and_one_door_and_every_room_is_reachable():
    from nesbuild.reach import analyse, unreachable_rooms
    from nesbuild.rooms import grapple_points_of
    ctx, world = _world()
    order = world.room_order()
    assert order == ["yard", "range", "tower", "armory", "cellar", "lasso"]                       # the start Room is first, and the Starting_State names it
    assert ctx.models["starting_state.yaml"]["room"] == "yard"
    assert {r.room_type for r in world.rooms.values()} == {"Non_Scrolling", "Horizontal_Scrolling", "Vertical_Scrolling"}
    assert sum(len(r.doorways) for r in world.rooms.values()) == 8 and sum(len(r.doors) for r in world.rooms.values()) == 2      # four Doorway connections and one Door, both ways
    assert len([k for k in world.links if k.kind == "door"]) == 2
    lasso = world.special_abilities["Lasso"]
    for held in ((), (lasso,)):                                                                    # the starting Abilities, then with the Lasso pickup
        reach = analyse(world, order[0], held)
        assert unreachable_rooms(world, reach) == [] and reach.blocked == ()
    points = {n: grapple_points_of(r, world.special_abilities, world.hitbox) for n, r in world.rooms.items()}
    assert [n for n, g in points.items() if g] == ["lasso"] and 1 <= len(points["lasso"]) <= 8 and {g.ability for g in points["lasso"]} == {lasso}
def test_every_pickup_rests_on_a_standable_cell_and_the_lasso_and_special_items_are_outside_the_door_room():
    """The 8 by 8 box lies on empty Metatiles and a solid or one-way Metatile is under both of its bottom corners. The Door leads to the cellar, which holds no pickup, so a walk that skips
    the Door misses nothing; the Lasso lies in the armory, before the lasso Room's Grapple_Points, and zap_special (on the plank that only the second pull reaches) in the lasso Room."""
    from nesbuild import pickups
    ctx, world = _world()
    order = world.room_order()
    collision = [m.get("collision", "empty") for m in ctx.models["metatiles.yaml"]["metatiles"]]
    found = pickups.read_pickups(PROJECT / pickups.FILE_NAME, order, {"weapons.yaml": ctx.models["weapons.yaml"], "abilities.yaml": ctx.models["abilities.yaml"]})
    assert len(found) == 7                                                              # Minibosses and homing removed: wisp was the 8th (was 9 before engine fix list item 5)
    for p in found:
        room = world.rooms[order[p.room]]
        def cell(x, y):
            assert 0 <= x < 16 * room.width and 0 <= y < 16 * room.height, (p, x, y)
            return collision[room.metatiles[(y // 16) * room.width + x // 16]]
        for x, y in ((p.x, p.y), (p.x + 7, p.y), (p.x, p.y + 7), (p.x + 7, p.y + 7)):
            assert cell(x, y) == "empty", (order[p.room], p)
        for x in (p.x, p.x + 7):
            assert cell(x, p.y + 8) in ("solid", "platform"), (order[p.room], p)
    per_room = {}
    for p in found:
        per_room[order[p.room]] = per_room.get(order[p.room], 0) + 1
    assert per_room == {"armory": 3, "range": 1, "tower": 2, "lasso": 1}
    special = {(order[p.room], p.kind & 0x7F) for p in found if p.kind & pickups.SPECIAL}
    assert {r for r, _ in special} == {"armory", "range", "tower", "lasso"} and len(special) == 4
# ---- task 10.7 part E2: the arena's Enemies
ENEMY_PLACEMENTS = {"yard": ["walker"], "range": ["gunner", "wave", "walker"], "tower": ["wave", "zapper"], "armory": [], "lasso": ["zapper"],
                    "cellar": ["walker", "walker", "wave", "gunner", "walker", "zapper", "wave"]}
def test_the_enemy_table_has_a_patrol_a_shooter_and_a_sine_flyer_and_every_weapon_kills_one_in_a_few_hits():
    """enemies.yaml: the three Archetypes of the task, none armored or invulnerable; every weapon of weapons.yaml (Main, Temporary, and the Special_Items that shoot or swing) kills at least
    one definition in at most 3 hits of its damage (a spread or pair counts one pellet)."""
    import yaml
    enemies = yaml.safe_load((PROJECT / "config" / "enemies.yaml").read_text())["enemies"]
    assert {e["archetype"] for e in enemies} == {"Patrol", "Shooter", "Sine_Flyer"}
    assert not any(e.get("armor") or e.get("invulnerable") for e in enemies)
    weapons = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())
    every = weapons["main_weapons"] + weapons["temporary_weapons"] + [s["weapon"] for s in weapons["special_items"] if s.get("weapon")]
    assert len(every) == 8                                                              # Minibosses and homing removed: wisp was the 9th (was 10 before engine fix list item 5)
    for w in every:
        assert min(-(-e["health"] // w["damage"]) for e in enemies) <= 3, w
def test_the_placements_per_room_and_the_cap_room_has_more_than_the_pool_holds():
    ctx, world = _world()
    assert {k: [p.name for p in r.placements if p.kind == "Enemy"] for k, r in world.rooms.items()} == ENEMY_PLACEMENTS
    assert (ctx.models["physics.yaml"].get("max_active_enemies") or 4) == 4                      # the arena cap is 4 (the default is 4 since decision 40); make_arena.py writes it
    assert len(ENEMY_PLACEMENTS["cellar"]) > 4 and max(len(v) for k, v in ENEMY_PLACEMENTS.items() if k != "cellar") <= 3
def test_the_placement_sections_are_in_the_room_blobs_of_the_rom(built):
    from nesbuild.enemies import emit_enemy_placements, enemy_names
    ctx, world = _world()
    index = {n: i for i, n in enumerate(enemy_names(ctx.models))}
    for name, room in world.rooms.items():
        section = emit_enemy_placements(room, index)
        assert len(section) == 5 * len(ENEMY_PLACEMENTS[name])
        assert section in (built[0] / "data" / f"room_{name}.bin").read_bytes(), name
def test_every_enemy_hitbox_is_on_empty_cells_and_a_ground_enemy_stands_on_a_floor_or_plank():
    """Each Enemy's hitbox (fix pass H1: the `figure` Sprite, 8 by 16 at offset 0, 0; it was `spark`, 4 by 4) lies on empty Metatiles (corners and every 8 px of its height); a Patrol or Shooter
    has a solid or one-way Metatile under both bottom corners, so it stands on the floor or a plank."""
    ctx, world = _world()
    collision = [m.get("collision", "empty") for m in ctx.models["metatiles.yaml"]["metatiles"]]
    kinds = {e["name"]: e["archetype"] for e in ctx.models["enemies.yaml"]["enemies"]}
    sprite = {e["name"]: e["sprite"] for e in ctx.models["enemies.yaml"]["enemies"]}
    boxes = {s["name"]: s["hitbox"] for s in ctx.models["sprites.yaml"]["sprites"]}
    assert set(sprite.values()) == {"figure"} and boxes["figure"] == {"width": 8, "height": 16, "offset_x": 0, "offset_y": 0}
    for name, room in world.rooms.items():
        def cell(x, y):
            return collision[room.metatiles[(y // 16) * room.width + x // 16]]
        for p in (q for q in room.placements if q.kind == "Enemy"):
            hb = boxes[sprite[p.name]]
            x0, y0, w, h = p.x + hb["offset_x"], p.y + hb["offset_y"], hb["width"], hb["height"]
            assert all(cell(x, y) == "empty" for x in (x0, x0 + w - 1) for y in (*range(y0, y0 + h - 1, 8), y0 + h - 1)), (name, p.name)
            if kinds[p.name] != "Sine_Flyer":
                assert all(cell(x, y0 + h) in ("solid", "platform") for x in (x0, x0 + w - 1)), (name, p.name)
def _arrivals(ctx, world):
    """The Player's arrival points per Room, from the map data: the Starting_State, the entry of every Doorway and Door that leads into the Room (a Direct_Load respawn is at the Starting_State or at
    the entry of an Area, which is the entry of the Doorway that leads into it), and the Room's own entry_x and entry_y (the Tiled map properties)."""
    start = ctx.models["starting_state.yaml"]
    arrivals = {start["room"]: [("start", start["entry_x"], start["entry_y"])]}
    for link in world.links:
        room = world.rooms[link.room]
        src = next(d for d in (room.doorways if link.kind == "doorway" else room.doors) if d.id == link.name)
        arrivals.setdefault(link.to_room, []).append((f"{link.room}.{link.name}", src.entry_x, src.entry_y))
    for name, room in world.rooms.items():
        arrivals.setdefault(name, []).append(("room entry", room.entry_x, room.entry_y))
    return arrivals
ARRIVAL_FRAMES = 60                  # item 14 (task 10.8a): the frames after an arrival in which no Enemy may touch or shoot the Player
ARRIVAL_MIN_GAP = 8                  # pixels between the Player_Hitbox at the arrival point and the nearest hitbox an Enemy can have in those frames (or the shooter's range)
def arrival_audit(ctx, world) -> list[dict]:
    """For every Enemy placement and every arrival point of its Room: the least gap (pixels, the larger of the x and y gaps of the two boxes) between the Player_Hitbox standing at the arrival
    point and the Enemy hitbox over the first ARRIVAL_FRAMES frames of the Enemy's life (the entry wave spawns it in the Room load), and whether it can fire. The Enemy moves as the engine
    moves it, one pixel of tolerance on each side: a Patrol (and a Shooter with patrol) starts toward the left at speed/16 px a frame and turns at a wall or a missing support (R25.2, R25.3);
    a Sine_Flyer may go either way for speed/16 px a frame (R25.11, up to the Room ends) and swings amplitude + 1 up and down; a standing Shooter stays. A Shooter can fire from the frame of
    its fire interval on (the timer starts at the interval, enemy_a.s; the Spawn_Grace only adds) when the Player_Hitbox rows overlap its rows and the centres are within range * 8 px."""
    collision = [m.get("collision", "empty") for m in ctx.models["metatiles.yaml"]["metatiles"]]
    defs = {e["name"]: e for e in ctx.models["enemies.yaml"]["enemies"]}
    boxes = {s["name"]: s["hitbox"] for s in ctx.models["sprites.yaml"]["sprites"]}
    hero = boxes[ctx.models["game.yaml"]["player_sprite"]]
    arrivals = _arrivals(ctx, world)
    rows = []
    for name, room in world.rooms.items():
        def cell(x, y):
            if x < 0 or y < 0 or x >= room.width * 16 or y >= room.height * 16:
                return "solid"
            return collision[room.metatiles[(y // 16) * room.width + x // 16]]
        for p in (q for q in room.placements if q.kind == "Enemy"):
            d = defs[p.name]
            hb = boxes[d["sprite"]]
            w, h = hb["width"], hb["height"]
            speed = d.get("speed", 0)
            params = d.get("params") or {}
            arch = d["archetype"]
            walks = arch == "Patrol" or (arch == "Shooter" and params.get("patrol"))
            positions = []                                              # (frame, x0, y0) of the Enemy hitbox, in 1/16 px for x
            x16, left = (p.x + hb["offset_x"]) * 16, True
            for f in range(ARRIVAL_FRAMES):
                if walks:
                    nx = x16 + (-speed if left else speed)
                    px0 = nx // 16
                    lead = px0 if left else px0 + w - 1
                    y0 = p.y + hb["offset_y"]
                    wall = any(cell(lead, y) != "empty" and cell(lead, y) != "platform" for y in (y0, y0 + h // 2, y0 + h - 1))
                    if wall:
                        left = not left
                    elif cell(lead, y0 + h) not in ("solid", "platform"):
                        left = not left
                    else:
                        x16 = nx
                positions.append((f, x16 // 16, p.y + hb["offset_y"]))
            for what, ax, ay in arrivals.get(name, []):
                bx0, bx1, by0, by1 = ax + hero["offset_x"], ax + hero["offset_x"] + hero["width"], ay + hero["offset_y"], ay + hero["offset_y"] + hero["height"]
                def gap(x0, x1, y0, y1):
                    return max(bx0 - x1, x0 - bx1, by0 - y1, y0 - by1)       # negative or 0: the boxes touch or overlap
                if arch == "Sine_Flyer":
                    reach = speed * ARRIVAL_FRAMES // 16 + 1
                    amp = params.get("amplitude", 16) + 1
                    x0, x1 = max(0, p.x - reach), min(room.width * 16, p.x + w + reach)
                    least = gap(x0, x1, p.y - amp, p.y + h + amp)
                else:
                    least = min(gap(x - 1, x + w + 1, y, y + h) for _, x, y in positions)
                shot = None
                if arch == "Shooter":
                    reach_x = params.get("range", 8) * 8
                    for f, x, y in positions:
                        if f >= params.get("fire_interval", 60) and by0 < y + h and y < by1 and abs((x + w / 2) - ((bx0 + bx1) / 2)) <= reach_x + 1:
                            shot = f
                            break
                rows.append({"room": name, "arrival": what, "at": (ax, ay), "enemy": p.name, "placed": (p.x, p.y), "gap": least, "shot_frame": shot})
    return rows
def test_no_enemy_is_placed_near_an_arrival_point():
    """Fix pass H1: the Player's arrival points are the Starting_State and the entry of every Doorway and Door that leads into the Room. No Enemy's hitbox centre is within 48 px
    (the larger of the x and y distances) of the Player's hitbox centre at an arrival point, except the yard walker at the Door's arrival (x 192: 26 px; item 14 of task 10.8a moved it from x 32 to x 170,
    where it cannot touch any arrival in 60 frames, see the next test; no floor spot of the yard is both 48 px from every arrival and clear of every arrival in 60 frames)."""
    ctx, world = _world()
    start = ctx.models["starting_state.yaml"]
    arrivals = {start["room"]: [("start", start["entry_x"], start["entry_y"])]}
    for link in world.links:
        room = world.rooms[link.room]
        src = next(d for d in (room.doorways if link.kind == "doorway" else room.doors) if d.id == link.name)
        arrivals.setdefault(link.to_room, []).append((f"{link.room}.{link.name}", src.entry_x, src.entry_y))
    assert sum(len(v) for v in arrivals.values()) == 11
    for name, room in world.rooms.items():
        for p in (q for q in room.placements if q.kind == "Enemy"):
            centre = (p.x + 4, p.y + 8)
            for what, ax, ay in arrivals.get(name, []):
                d = max(abs(centre[0] - (ax + 8)), abs(centre[1] - (ay + 13)))
                if (name, p.name, what) == ("yard", "walker", "cellar.gate"):
                    assert d >= 24, (name, p.name, what, d)
                    continue
                assert d >= 48, (name, p.name, what, d)
def test_no_enemy_can_touch_or_shoot_the_player_on_the_first_60_frames_at_any_arrival_point():
    """Item 14 (task 10.8a, the user's decision): the entry wave spawns during the Room load, so every placement is live on the arrival frame. At every arrival point of every Room (derived from the
    map data: the Starting_State, every Doorway and Door that leads in, the Room's own entry) no Enemy hitbox can overlap or come within ARRIVAL_MIN_GAP pixels of the Player_Hitbox in the first
    60 frames, and no Shooter can fire in them (arrival_audit above models the movement as the engine runs it)."""
    ctx, world = _world()
    rows = arrival_audit(ctx, world)
    assert len(rows) == 32 and {r["room"] for r in rows} == {"yard", "range", "tower", "cellar", "lasso"}      # the armory has no Enemy
    bad = [r for r in rows if r["gap"] < ARRIVAL_MIN_GAP or r["shot_frame"] is not None]
    assert not bad, bad
    cellar = [r for r in rows if r["room"] == "cellar"]
    assert len(world.rooms["cellar"].placements) >= 7 and len({r["placed"] for r in cellar}) == 7          # the cap fight keeps its 7 placements (4 live, 3 queued)
def test_the_arrival_audit_sees_a_walker_beside_the_range_doorway_and_a_gunner_in_range():
    """The audit is not blind: the old yard walker (x 32, y 160) touches the range Doorway's arrival point (x 16) and the old cellar gunner (x 176) fires at the Door's arrival (x 112)."""
    ctx, world = _world()
    yard, cellar = world.rooms["yard"], world.rooms["cellar"]
    saved = [(q, q.x) for q in (*yard.placements, *cellar.placements) if q.kind == "Enemy" and q.name in ("walker", "gunner")]
    try:
        for q in yard.placements:
            if q.kind == "Enemy":
                object.__setattr__(q, "x", 32)
        for q in cellar.placements:
            if q.kind == "Enemy" and q.name == "gunner":
                object.__setattr__(q, "x", 176)
        rows = arrival_audit(ctx, world)
    finally:
        for q, x in saved:
            object.__setattr__(q, "x", x)
    assert any(r["room"] == "yard" and r["arrival"] == "range.east" and r["gap"] < 0 for r in rows)
    assert any(r["room"] == "cellar" and r["enemy"] == "gunner" and r["shot_frame"] is not None for r in rows)
def test_the_enemy_build_has_no_config_error_and_only_the_known_warning_kinds(tmp_path):
    out, err = io.StringIO(), io.StringIO()
    assert build_project(PROJECT, tmp_path, arena=True, out=out, err=err) == 0
    lines = [l for l in err.getvalue().splitlines() if l.startswith("warning")]
    assert not any("error" in l.lower() or "Action_Safe" in l or "overlap" in l for l in lines), lines
    kinds = {l.split(": ", 2)[2].split(":")[0] for l in lines}
    assert kinds <= {"sprites per scanline", "tracks[meadow]", "tracks[intro]"}          # the two tracks[...] lines are DR9 "not measured" (the Build_Tool runs no emulator; test_arena_audio measures), kinds

def test_the_audio_folder_holds_only_mars_derived_music_and_a_source_file_with_the_four_fields():
    audio = PROJECT / "audio"
    sounds = ["death.txt", "hurt.txt", "lasso_hit.txt", "lasso_miss.txt", "no_ammo.txt", "shot.txt", "swing.txt"]      # engine fix list items 11 and 12, task 13.4 part D1: the project's own sound effects (CC0)
    assert sorted(f.name for f in audio.iterdir()) == sorted(["SOURCE.md", "intro.txt", "meadow.txt"] + sounds)          # no canyon.txt, no Theme or Blip, no Mercury
    sys.path.insert(0, str(REPO_ROOT / "build_tool" / "scripts"))
    import make_arena
    assert {n: (audio / n).read_text() for n in sounds} == make_arena.sound_files()      # written by make_arena.py, nothing third-party
    mars = (REPO_ROOT / "test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/mars-2a03-nodpcm.txt").read_bytes()
    assert (audio / "meadow.txt").read_bytes() == mars
    source = (audio / "SOURCE.md").read_text()
    for field, value in (("Title", "Mars"), ("Author", "SketchyLogic"), ("URL", "https://opengameart.org/content/nes-shooter-music-5-tracks-3-jingles"), ("License", "CC0 1.0")):
        assert re.search(rf"^\| {field} \| .*{re.escape(value)}", source, re.M), field
    assert re.search(r"^\| Derivation \| .*strip_expansion.*2026-12-03", source, re.M)
    assert "cut_intro" in source and "rows 0 to 31" in source                  # the excerpt method
    for banned in ("Theme", "Blip", "spike_sample", "Mercury"):
        assert banned not in source.replace("never Theme or Blip of `spike_sample.txt`, no Mercury", "")
def test_every_area_plays_mars_and_the_jingle_is_the_excerpt_cut_from_it():
    import sys
    import yaml
    sys.path.insert(0, str(REPO_ROOT / "build_tool" / "scripts"))
    import make_arena
    cfg = yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())
    assert [(t["name"], t["file"]) for t in cfg["tracks"]] == [("meadow", "audio/meadow.txt"), ("intro", "audio/intro.txt")] and cfg["area_intro_jingle"] == "intro"
    assert {a["music"] for a in yaml.safe_load((PROJECT / "config" / "areas.yaml").read_text())["areas"]} == {"meadow"}
    mars = (PROJECT / "audio" / "meadow.txt").read_text()
    intro = (PROJECT / "audio" / "intro.txt").read_text()
    assert intro == make_arena.cut_intro(mars)                                  # the stored file is what the script makes
    assert 'Length="1"' in intro and 'PatternLength="32"' in intro and "Theme" not in intro and "Blip" not in intro
    notes = lambda text: {ln.strip() for ln in text.split("\n") if ln.strip().startswith("Note ")}
    assert notes(intro) and all(re.search(r'Time="(\d+)"', n) and int(re.search(r'Time="(\d+)"', n).group(1)) < 32 for n in notes(intro))
    assert {re.sub(r' Duration="\d+"', "", n) for n in notes(intro)} <= {re.sub(r' Duration="\d+"', "", n) for n in notes(mars)}      # every note is Mars's own
def test_the_only_dr9_lines_of_the_build_are_the_two_not_measured_tracks_and_the_measurement_is_the_harness_test(tmp_path):
    err = io.StringIO()
    assert build_project(PROJECT, tmp_path, arena=True, out=io.StringIO(), err=err) == 0
    dr9 = [l for l in err.getvalue().splitlines() if "DR9" in l]
    assert len(dr9) == 2 and all("not measured" in l for l in dr9) and {"tracks[meadow]", "tracks[intro]"} == {re.search(r"tracks\[\w+\]", l).group(0) for l in dr9}, dr9
    assert "SONG_LIMIT" in (REPO_ROOT / "test_harness" / "tests" / "test_arena_audio.py").read_text()          # the 3,700 cycle check of the two tracks runs there
def test_the_assembler_draw_and_pickup_code_is_in_bank_6_only_and_uses_no_ram(built):
    """Task 10.7 part D3: arena_draw_a.s (swing_tiles; enemy_draw and the Player box until task 13.3 part F1, which draws them with the OAM builder) and pickup_a.s (pickup_frame) are code of bank 6 only, with no
    RAM of their own; the C pickup_frame and enemy_draw are gone (pickup.c keeps pk_mask, pk_loads, pk_room and pickup_collect); bank 6 is inside its limit and the RAM floor holds."""
    text = (built[0] / "arena-arena.map").read_text()
    for mod in ("arena_draw_a", "pickup_a"):
        m = re.search(rf"^{mod}\.o:\n((?:\s+\w+\s+Offs=\w+\s+Size=\w+.*\n)+)", text, re.M)
        seg = {a: int(b, 16) for a, b in re.findall(r"^\s+(\w+)\s+Offs=\w+\s+Size=([0-9A-F]+)", m.group(1), re.M)}
        assert seg["BANK6"] > 0 and set(seg) == {"BANK6"}, (mod, seg)
    assert "_pickup_frame (pickup_a.o)" in text and "_enemy_draw" not in text and "_pt_draw_box_at" not in text
    assert "_pickup_collect (pickup.o)" in text
    s = segment_sizes(built[0] / "arena-arena.map")
    assert s["BANK6"] <= ARENA_BANK6_MAX                          # task 10.8 parts 1 and 2: spawn.s grew by 216 bytes (7,355 after 10.8a item 13, 7,571 before item 15); task 13.1 part H: the Weapon_Meter
    assert 1152 - (s["DATA"] + s["BSS"] + s["TESTBSS"]) >= ARENA_RAM_FREE_MIN
def test_the_spawn_scan_runs_every_fourth_frame_off_the_weapon_field_look():
    """Task 10.7 part D3 (decision 15): tour.c calls spawn_frame when playtest_frames & 3 is ARENA_SPAWN_PHASE (not 0, the frame of the weapon field look in playtest.c) and a pool entry is free."""
    src = (REPO_ROOT / "engine" / "src" / "tour.c").read_text()
    mask = int(re.search(r"#define ARENA_SPAWN_MASK\s+(\d+)", src).group(1))
    phase = int(re.search(r"#define ARENA_SPAWN_PHASE\s+(\d+)", src).group(1))
    assert mask == 3 and 0 < phase <= mask
    assert "(playtest_frames & ARENA_SPAWN_MASK) == ARENA_SPAWN_PHASE && pool_has_free()" in src
def test_the_pickup_letter_tiles_are_in_the_stand_in_sprite_bank(built):
    """Engine fix list item 5: CHR bank 4 (the sprite pattern table at $1000, R2 = 4) holds at Tile $41 + k the letter chr(65 + k): bit plane 0 all ones (the box, colour 1) and bit plane 1
    the glyph of the game's HUD font (colour 3), so the letter of a pickup is its ASCII code."""
    from nesbuild import pickups
    rom = (built[0] / "arena-arena.nes").read_bytes()
    chr_rom = rom[16 + rom[4] * 16384:]
    hud = (built[0] / "data" / "hud_chr.bin").read_bytes()
    assert chr_rom[4 * 1024 + 0x41 * 16:4 * 1024 + 0x5B * 16] == pickups.letter_chr(hud)
    r = chr_rom[4 * 1024 + ord("R") * 16:4 * 1024 + ord("R") * 16 + 16]
    assert r[:8] == bytes([0xFF] * 8) and any(r[8:]) and r[8:] != bytes([0xFF] * 8)          # a real glyph, not a blank or solid Tile

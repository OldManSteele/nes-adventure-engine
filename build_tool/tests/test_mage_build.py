"""Task 29.1, and spell 1 of task 29 (the arcane missile): the Game_Project games/mage builds (`nesbuild build games/mage` and `--game`) with no Config_Errors, twice with the same bytes, with a pin for each ROM.
The project starts as a copy of games/template (one Area, three Rooms, the Player sprite hero) with its own id and title; the mage content comes in 29.2 to 29.4. No Engine or Build_Tool file changed.
Checks: the project files, the build reports, the pins, the RAM and bank limits of the budgets of 28.10, and that no task-28 feature is on yet. No emulator. Long tests: none."""
from __future__ import annotations
import io
import re
import pytest
import nesbuild.rom as romlib
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import decode_weapon_table
from build_helpers import sha, segment_sizes
PROJECT = REPO_ROOT / "games" / "mage"
MAGE_SHA256_PREFIX = "42e195f8"          # 2026-12 (the pyromancer's ranged attack: the pyro_bolt projectile and the phase attacks of config/bosses.yaml: the content forces a new pin); before: 790ec386 task 31.5 follow-up 3 (the straight sheet bottom across the whole band: the content forces a new pin); before: b1ca7466 task 31.5 follow-up 2 (5 pixel bars, parchment labels: the content forces a new pin); before: c32eb290 task 31.5 follow-up (the bars labelled HP, MP, LEV with font Tiles, the bars at columns 5 to 14, the feather and the divider removed: the content forces a new pin); before: fc51e180 task 31.5 (the Mage bars: the HUD art without hearts and gems, partial_fill Health and Mana bars, the levitate_bar, Levitate frames default 120: the content forces a new pin); before: 72636248 task 31.3 (the Levitate_Charge in physics.s: a charge byte and the PH_HOVER flag, a refill in the GROUNDED step, ph_lev_full from flow.c, save.c; the Engine change forces a new pin); before: 01fc5357 R65 (moving platforms, 2026-12: Room lava_lifts and its two lifts, the tome room's east Doorway, the Sprite_Definitions renamed for the OAM cache slots: fire_warlock, gantry_lift, lava_shot, and `spark` removed: the tomes and the lightning use arcane): the content forces a new pin; before: e672d2b8 task 29.4 (the first mage Boss: the pyromancer, Rooms boss_fire and tome_room, the sprite ablaze_mage, the cave's east Doorway): the content forces a new pin; before: 7eadb16b 2026-12: the 16 x 32 mage (Sprite_Definition fire_wizard, was hero; hero.png, 11 frames, origin_y 8), sprite palette 0 [2, 34, 54], the arcane missile in palette 3, the Slide Ability: the content forces a new pin; before: a3cd9992 task 29.3 (the two study rooms, each the last Room of its Area, the room palette set study_wood and -D ROOM_PALETTES, R10.32); before: b6439cf4 (the first draft with an Area Study: seven Rooms; Tiles 57 to 109, 20 Metatiles, Doors in hub and cave): the content forces a new pin; before: 0a16f881 task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: e4b88608; 2026-12: the death poof of the gnome, the book and the goblin (death Animations); before: 5df407fd the arcane missile pulses (3 frames, played 0, 1, 2, 1); before: 6127aff9 task 30 (the 48-pixel HUD_Band, 12-row Rooms, the scroll HUD: the Engine change forces a new pin); before: e04ca1fd 2026-12: the castle art, the hall, the adornments and the parchment HUD; before: d48969a5 spell 4: its own icon (hud.png Tiles 72, 73, 88, 89) and the effects Sprite budget 8; before: 677a2b35 (spell 4, the lightning strike; before: 7d5b338c (fireball range 84 pixels (on screen from the middle); before: 91f4b608 (all spells and levitate from the start (starting_state, Ability Levitate); before: 45563983 (spell 3 part C (the cracked wall in Room start); before: 648342dd (spell 3 part A, the fireball), 73981ba6 (task 29.2 part D (the lava pit and the fireball); before: b476f9b5 (spell 2), f8f6587f (spell 1, a quarter screen), c1af9b8b (half screen), task 29.1 ce491c78
MAGE_GAME_SHA256_PREFIX = "2fc0584b"  # 2026-12 (task 31.8, popup.c: the open draws a whole Tile row a frame: the Engine change forces a new pin); before: 8b60ce04 2026-12 (enemy_fire priority 3 and boss_hit priority 4 in audio.yaml); before: 71f6a003; 2026-12 (the event enemy_fire and its hook in enemy_a.s eproj_spawn, the sound enemy_fire.txt: the Engine change and the content force a new pin); before: 310f0f1f 2026-12 (the real Boss sounds: boss_hit, boss_death and the boss_defeat fanfare, audio data only: the content forces a new pin); before: 1ae76624 2026-12 (the pyromancer's ranged attack: the pyro_bolt projectile and the phase attacks of config/bosses.yaml, tables only, no Engine change: the content forces a new pin); before: 066ad1d1 2026-12 (-D PLATFORM: eproj_update, eproj_hit and fireball_update in code bank 11, PRG bank 4 was 8,099 bytes, now 6,543: the Engine change forces a new pin); before: e1b51c0a 2026-12 (oam_build.s span, -D ARENA: one walk of the Sprite list for x and y with biased compares, the lag frame of the mage Boss card closing: the Engine change forces a new pin); before: bb107804 task 31.7 (enemy_a.s patrol_wall, -D PATROL_TURN: a Patrol with an asymmetric hitbox keeps its mirrored box flush with the wall at a turn: the Engine change forces a new pin); before: 1eaccced task 31.5 follow-up 3 (the straight sheet bottom across the whole band: the content forces a new pin); before: 028746b7 task 31.5 follow-up 2 (5 pixel bars, parchment labels: the content forces a new pin); before: 220262d9 #task31.5follow-up(thebarslabelledHP,MP,LEVwithfontTiles,thebarsatcolumns5to14,thefeatherandthedividerremoved:thecontentforcesanewpin);before:27e84444task31.5(the Mage bars: HUD art, partial_fill bars and the levitate_bar with HUD_FILL and LEVITATE_BAR, Levitate 120 frames: the content forces a new pin); before: f423afd8 task 31.3 (the Levitate_Charge in physics.s: a charge byte and the PH_HOVER flag, a refill in the GROUNDED step, ph_lev_full from flow.c, save.c; the Engine change forces a new pin); before: 498db13b R65 (moving platforms, 2026-12): -D PLATFORM (platform_a.s and freeze_a.s in code bank 11, sp_hit back in code bank 7), the content above: the Engine change and the content force a new pin; before: a8d46696 task 29.4: the Boss's contact damage (boss_touch of boss_a.s and game_boss_contact of game.c in code bank 7, called at the end of boss_frame while a Boss is live, only in a game ROM with a Boss): the Engine change forces a new pin; before: cea0ec43 task 29.4 (the first mage Boss) and the gate patch of stream.s in code bank 6 with -D STUDIES (bank 7 was 99.5 percent full with the Boss and the tome): the content and the Engine change force a new pin; before: f9cf0f57 2026-12: the climb Animation goes on in a Transition_Scroll that a climbing Player left (oam_build.s, -D LADDER): the Engine change forces a new pin; before: 246d2dec 2026-12: the 16 x 32 mage (fire_wizard) and its Animations, the Slide (-D SLIDE, game.c ph_slide_ok), -D NOMELEE (combat.s without the Melee_Hitbox, for room in code bank 0) and -D CAST_POSE (oam_build.s): the content and the Engine build flags force a new pin; before: bc58b0a0 2026-12 (task 29.3): R59.4 amended, a teleport that changes the Area shows the Area_Intro (game.c desk_use); before: bd7a209b 2026-12 (task 29.3): popup.c, a Message_Popup in a Non_Scrolling Room writes 32 cells and 8 Attribute_Table bytes, not 33 and 9 (the extra cell and byte went into the other nametable and were never restored): the Engine change forces a new pin; before: 510d62b3; task 29.3 (each study the last Room of its Area, the room palette set study_wood, -D ROOM_PALETTES, R10.32); before: 03d07f41 (the first draft: the two study rooms in an Area Study, -D STUDIES, sp_hit in the fixed bank with -D SPLASH: the content and the Engine build flag force a new pin); before: b583baf8 task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: 6716b9ed; task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1) and task 29.2 sounds (the events and the per-spell fire and hit sounds, -D GAME_SOUNDS: the Engine hooks of combat.s, weapon.s, physics.s, enemy_a.s and game_sound.s): the Engine changes force a new pin; before: 5a1f1c4e 2026-12: the death poof, no hit-stop on a kill (combat.s), the ladder hooks in the $C000 code area (LADDER_FIXED_EXTRA), the area bank load of fade.c in assembler; before: e07ee93b the arcane missile pulses (3 frames, played 0, 1, 2, 1); before: fc5e58d8 the cave fireball rises from below the screen (placement y 192, rise 176, gravity 2); before: d10f6771 task 30 (the 48-pixel HUD_Band, 12-row Rooms, the scroll HUD: the Engine change forces a new pin); before: 75634230 2026-12: the castle art, the hall and walk-behind, the parchment HUD and spell bar, Mars, the game-ROM Engine changes (call_bank, hazard turn, freeze rule, explosion fix, explosion in bank 8); before: 25175f22 the stun fix (a spell stun holds the Enemy in place; an invulnerable Enemy is not stunned); before: 4ddb01bb spell 4: the icon, the ring and the screen flash; before: 918da49c (spell 4, the lightning strike (-D STUN); before: c552c49e (fireball range 84 pixels; before: 28cdc0b9 (all spells and levitate from the start; before: 06e84bdc (spell 3 part C (weak walls, -D WEAK); before: fc29380d (spell 3 part B, splash), e339aac6 (unlimited Mana for play-testing (max 255, regen 1); before: 37415bbe (spell 3 part A, the fireball), 4c0e2986 (task 29.2 part D (the lava pit and the fireball); before: c76c7401 (Mana), 9fe2289e (spell 2), f01a735b (spell 1, a quarter screen), ae7f60fa (half screen), task 29.1 c6949214
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_project")
    mp = pytest.MonkeyPatch()
    flags: list[dict] = []
    real = romlib.compile_all
    def spy(*a, **kw):
        flags.append(kw)
        return real(*a, **kw)
    mp.setattr(romlib, "compile_all", spy)
    result: dict = {}
    try:
        for name, game in (("plain_a", False), ("plain_b", False), ("game_a", True), ("game_b", True)):
            out, err = io.StringIO(), io.StringIO()
            assert build_project(PROJECT, root / name, game=game, out=out, err=err) == 0, err.getvalue()
            assert "Config_Error" not in err.getvalue() and "error" not in err.getvalue().lower(), err.getvalue()
            result[name] = out.getvalue()
        result["flags"] = flags[-1]
    finally:
        mp.undo()
    result["root"] = root
    return result
def test_the_project_has_the_folders_and_the_identity_of_a_game_project():
    for d in ("config", "maps", "graphics", "audio", "hooks"):
        assert (PROJECT / d).is_dir(), d
    game = (PROJECT / "config" / "game.yaml").read_text()
    assert re.search(r"^id: mage$", game, re.M) and re.search(r"^title: Mage$", game, re.M)
    assert "template" not in game.replace("copy of games/template", "")
def test_the_plain_rom_is_the_same_in_two_builds_and_matches_the_pin(built):
    a, b = (built["root"] / n / "mage" / "mage.nes" for n in ("plain_a", "plain_b"))
    assert sha(a) == sha(b)
    assert sha(a).startswith(MAGE_SHA256_PREFIX)
def test_the_game_rom_is_the_same_in_two_builds_and_matches_the_pin(built):
    a, b = (built["root"] / n / "mage-game" / "mage-game.nes" for n in ("game_a", "game_b"))
    assert sha(a) == sha(b)
    assert sha(a).startswith(MAGE_GAME_SHA256_PREFIX)
def test_the_ram_leaves_12_bytes_and_zero_page_leaves_2(built):
    """The floor was 16 bytes (the budgets of 28.10); 2026-12 the user lowered it to 12: the slide's state (ph_slide_ok, ph_slide_t, ph_sby, ph_sbh in physics.s) takes 4 bytes."""
    report = built["game_a"]
    ram = re.search(r"Linker free RAM \$0300-\$077F \(bytes\)\s+(\d+) /", report)
    zp = re.search(r"Linker free zero page \(bytes\)\s+(\d+) /", report)
    assert ram and int(ram.group(1)) >= 12, ram and ram.group(0)
    assert zp and int(zp.group(1)) >= 2, zp and zp.group(0)
    s = segment_sizes(built["root"] / "game_a" / "mage-game" / "mage-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= 1152 - 12
def test_no_prg_bank_is_more_than_98_percent_full(built):
    for name in ("plain_a", "game_a"):
        banks = re.findall(r"PRG bank (\d+)(?: \([^)]*\))?: (\d+) used, (\d+) free", built[name])
        assert len(banks) == 16, name
        for n, used, free in banks:
            assert int(used) <= 0.98 * (int(used) + int(free)), (name, n, used, free)
def test_mana_is_on_and_the_other_task_28_features_are_not_yet(built):
    flags = built["flags"]
    assert flags.get("game") and flags.get("mana"), flags                     # task 29.2: mana {max: 30}, the frost bolt costs 2
    assert flags.get("studies") and flags.get("levitate"), flags      # levitate is on (the mage starts with it); task 29.3: the two studies (Desks) are on
    assert flags.get("fireball") and flags.get("freeze"), flags             # task 29.2 part D: the fireball of the lava pit, frozen by the frost bolt
    assert re.search(r"^mana: \{max: 255, regen_frames: 1\}", (PROJECT / "config" / "game.yaml").read_text(), re.M)   # play-testing: unlimited (the Mana tests of the harness build a copy with max 30)
def test_the_mage_starts_with_every_spell_and_levitate_of_120_frames_and_no_extra_jump(built):
    """Messages: msg.levitate (HOVER) and msg.lightning (BOLT) are short because PRG bank 7 holds the message text and stands at 8,026 of 8,192 bytes (the 98 percent limit is 8,028)."""
    state = (PROJECT / "config" / "starting_state.yaml").read_text()
    assert re.search(r"^abilities: \[Frost, Fire, Lightning, Levitate, Slide\]", state, re.M)       # 2026-12: the slide from the start too
    abilities = (PROJECT / "config" / "abilities.yaml").read_text()
    assert re.search(r"name: Levitate, id: 5, effect: levitate, message", abilities)
    assert "frames" not in re.search(r"name: Levitate.*", abilities).group(0).split("#")[0]       # task 31.5: the default of 120 frames
    assert "extra_jump" not in abilities
    assert "Levitate of Levitate: hovers for up to 120 frames" in built["game_a"]
def test_the_rooms_are_in_the_report(built):
    for room in ("start", "climb", "hub"):
        assert f"  {room}:" in built["game_a"]
def test_the_arcane_missile_is_the_ranged_main_weapon_with_1_damage_and_2_on_screen(built):
    rows = decode_weapon_table((built["root"] / "game_a" / "mage-game" / "data" / "weapon_table.bin").read_bytes())
    assert len(rows) == 4                                   # the arcane missile, the frost bolt, the fireball and the lightning strike: no melee in the mage game
    w = rows[0]
    assert w.kind == 0 and w.damage == 1 and w.max_projectiles == 2, w
    state = (PROJECT / "config" / "starting_state.yaml").read_text()
    assert re.search(r"^main_weapon: arcane_missile$", state, re.M)
def test_the_arcane_missile_has_a_spell_icon(built):
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    assert re.search(r"^  - \{weapon: arcane_missile, tile: \d+, x: \d+\}", hud, re.M)            # its icon on the spell bar (2026-12)
def test_the_frost_bolt_is_a_ranged_spell_with_2_damage_a_larger_sprite_and_the_whole_screen(built):
    rows = decode_weapon_table((built["root"] / "game_a" / "mage-game" / "data" / "weapon_table.bin").read_bytes())
    w = rows[1]
    assert w.kind == 0 and w.damage == 2, w
    import yaml
    sprites = {s["name"]: s for s in yaml.safe_load((PROJECT / "config" / "sprites.yaml").read_text())["sprites"]}
    assert sprites["frost"]["frame_width"] * sprites["frost"]["frame_height"] > sprites["arcane"]["frame_width"] * sprites["arcane"]["frame_height"]      # the 8 x 8 missile (the spark placeholder was removed, R65)
    proj = {p["name"]: p for p in yaml.safe_load((PROJECT / "config" / "projectiles.yaml").read_text())["projectiles"]}
    assert proj["frost_bolt"]["sprite"] == "frost" and proj["frost_bolt"]["speed"] * (proj["frost_bolt"]["lifetime"] - 2) // 16 == 256
def test_the_frost_bolt_has_a_spell_icon(built):
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    assert re.search(r"^  - \{weapon: frost_bolt, tile: \d+, x: \d+\}", hud, re.M)            # its icon on the spell bar (2026-12)
def test_the_frost_bolt_freezes_and_the_fireball_is_frozen_for_10_seconds():
    import yaml
    weapons = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())
    assert weapons["special_items"][0]["weapon"]["freezes"] is True
    fb = next(e for e in yaml.safe_load((PROJECT / "config" / "enemies.yaml").read_text())["enemies"] if e["name"] == "fireball")
    assert fb["archetype"] == "Fireball" and fb["freeze"]["seconds"] == 10
def test_the_fireball_is_a_ranged_spell_with_3_damage_4_mana_and_an_arc_that_detonates(built):
    """Spell 3, part A (docs/spec-proposals/mage-spell-3-fireball.md): damage 3, 4 Mana, 1 on screen; the arc of about 30 degrees up that lands about 84 pixels away (on screen from the middle of the screen, both ways); it detonates on impact."""
    import math
    import yaml
    rows = decode_weapon_table((built["root"] / "game_a" / "mage-game" / "data" / "weapon_table.bin").read_bytes())
    w = rows[2]
    assert w.kind == 0 and w.damage == 3 and w.max_projectiles == 1, w
    item = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())["special_items"][1]
    assert item["weapon"]["projectile"] == "fireball" and item["pool"] == "mana" and item["cost"] == 4, item
    proj = {p["name"]: p for p in yaml.safe_load((PROJECT / "config" / "projectiles.yaml").read_text())["projectiles"]}["fireball"]
    assert proj["motion"] == "arc" and proj["detonation"]["radius"] >= 1, proj
    assert 29 <= math.degrees(math.atan2(proj["lift"], proj["speed"])) <= 31, proj
    t = 2 * proj["lift"] / proj["gravity"]                       # frames to fall back to the launch height
    assert 75 <= proj["speed"] / 16 * t <= 95, proj             # level-ground range in pixels: under 110 so that a shot from the middle of the 256 pixel screen lands on screen
def test_the_fireball_has_a_spell_icon_and_the_mage_starts_with_it(built):
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    assert re.search(r"^  - \{weapon: fireball, tile: \d+, x: \d+\}", hud, re.M)            # its icon on the spell bar (2026-12)
    assert re.search(r"^abilities: \[.*\bFire\b.*\]", (PROJECT / "config" / "starting_state.yaml").read_text(), re.M)      # 2026-12: no tomes in Room start, the mage starts with every spell
def test_the_fireball_splash_does_2_and_hurts_the_mage(built):
    """Spell 3, part B (R62): the detonation sets splash_damage 2 (the direct hit keeps the Weapon's 3) and hurts_player; the game ROM links the splash code."""
    import yaml
    proj = {p["name"]: p for p in yaml.safe_load((PROJECT / "config" / "projectiles.yaml").read_text())["projectiles"]}["fireball"]
    assert proj["detonation"]["splash_damage"] == 2 and proj["detonation"]["hurts_player"] is True, proj
    assert built["flags"].get("splash"), built["flags"]
def test_the_lightning_strike_is_a_stun_spell_of_5_mana_with_a_burst_of_radius_3(built):
    """Spell 4 (docs/spec-proposals/mage-spell-4-lightning.md, R64): damage 0, stuns 90 frames, a Boss is not stunned, 5 Mana, a burst projectile that detonates one frame after the cast in a square of radius 3 Metatiles."""
    import yaml
    rows = decode_weapon_table((built["root"] / "game_a" / "mage-game" / "data" / "weapon_table.bin").read_bytes())
    w = rows[3]
    assert w.kind == 0 and w.damage == 0 and w.max_projectiles == 1 and w.extra == (0, 5), w
    item = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())["special_items"][2]
    assert item["name"] == "lightning_strike" and item["pool"] == "mana" and item["cost"] == 5, item
    assert item["weapon"]["stuns"] == 90 and item["weapon"]["stuns_bosses"] is False, item
    proj = {p["name"]: p for p in yaml.safe_load((PROJECT / "config" / "projectiles.yaml").read_text())["projectiles"]}["lightning"]
    assert proj["motion"] == "burst" and proj["detonation"] == {"fuse": 1, "radius": 3}, proj
    assert built["flags"].get("stun") is True, built["flags"]
def test_the_lightning_strike_has_an_icon_an_ability_and_the_mage_starts_with_it(built):
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    assert re.search(r"^  - \{weapon: lightning_strike, tile: \d+, x: \d+\}", hud, re.M)            # its icon on the spell bar (2026-12)
    assert "name: lightning_tome" in (PROJECT / "config" / "items.yaml").read_text()
    assert "name: Lightning, id: 6, effect: weapon_unlock" in (PROJECT / "config" / "abilities.yaml").read_text()
    assert re.search(r"^abilities: \[.*\bLightning\b.*\]", (PROJECT / "config" / "starting_state.yaml").read_text(), re.M)      # 2026-12: no tomes in Room start, the mage starts with every spell
def test_the_game_rom_has_the_sound_hooks_and_the_plain_rom_has_none(built):
    """Task 29.2 sounds (R46.13): -D GAME_SOUNDS and game_sound.s only in the --game ROM, whose audio.yaml names the new events and whose four spells have a fire sound."""
    assert built["flags"]["game_sounds"] is True
    game = (built["root"] / "game_a" / "mage-game" / "mage-game.lbl").read_text()
    for name in ("gs_wfire", "gs_det", "gs_hit_defl", "gs_dmg", "gs_kill", "gs_bhit", "gs_bkill", "gs_levitate", "_weapon_sound_table"):
        assert f" .{name}\n" in game, name
    plain = (built["root"] / "plain_a" / "mage" / "mage.lbl").read_text()
    assert "gs_wfire" not in plain and "weapon_sound_table" not in plain
def test_the_weapon_sound_table_has_two_bytes_for_each_of_the_four_spells(built):
    from nesbuild import audio_events as ae
    from nesbuild.build import BuildContext, stage_load
    ctx = BuildContext(project=PROJECT, out_dir=built["root"] / "tbl")
    stage_load(ctx)
    t = ae.event_tables(ctx.models)
    names = [s["name"] for s in ctx.models["audio.yaml"]["sounds"]]
    sounds = {n: k for k, n in enumerate(names)}
    rows = ae.emit_weapon_sound_table(ctx.models)
    assert len(rows) == 8
    # Weapon ids: arcane_missile (the Main_Weapon), then frost_bolt, fireball, lightning_strike (Special_Items in file order)
    fire = [t["effect"][rows[2 * i]] for i in range(4)]
    assert fire == [sounds["player_arcane_fire"], sounds["player_frost_fire"], sounds["player_fireball_fire"], sounds["player_lightning_fire"]]
    hit = [t["effect"][rows[2 * i + 1]] if rows[2 * i + 1] != ae.NONE else None for i in range(4)]
    assert hit == [sounds["arcane_hit_enemy"], sounds["frost_hit_enemy"], sounds["fireball_hit_enemy"], None]
    assert len(t["effect"]) == 20 + 7                                    # the 20 events and one row for each of the 7 Weapon sounds

# ---------------------------------------------------------------------------------------------- task 29.3: the two study rooms
import json
import yaml
def _yaml(name):
    return yaml.safe_load((PROJECT / "config" / name).read_text())
def _map(room):
    return json.loads((PROJECT / "maps" / f"{room}.json").read_text())
def _objects(room):
    return _map(room)["layers"][1]["objects"]
def test_each_study_is_the_last_room_of_its_area_until_the_boss_rooms():
    areas = _yaml("areas.yaml")["areas"]
    assert [a["name"] for a in areas] == ["Castle", "Fire"]                  # each study belongs to its Area: no Area of its own, no Area_Intro
    rooms = [r for a in areas for r in a["rooms"]]
    assert rooms == ["start", "climb", "hub", "hall", "study_castle", "cave", "study_fire", "boss_fire", "tome_room", "lava_lifts"]     # R65: lava_lifts (Room 9) the moving platforms     # the castle study is last of the Castle: the cave moved from Room 4 to Room 5; task 29.4: the boss room and the tome room follow the fire study (Room 7 and 8), so the Room indices of the cave and the studies stay
def test_the_castle_and_the_fire_areas_do_not_save_on_enter_so_the_desks_are_the_only_saves():
    for a in _yaml("areas.yaml")["areas"]:
        assert a.get("save_on_enter") is False, a["name"]
def test_the_studies_are_listed_with_their_teleport_names():
    assert _yaml("game.yaml")["studies"] == [{"room": "study_castle", "name": "CASTLE STUDY"}, {"room": "study_fire", "name": "FIRE STUDY"}]
    assert set(_yaml("text.yaml")["areas"]) == {"Castle", "Fire"}
@pytest.mark.parametrize("room,door,back_room,back_door", (("study_castle", "hub_door", "hub", "study_door"), ("study_fire", "cave_door", "cave", "study_door")))
def test_each_study_has_one_desk_and_a_door_that_leads_back(room, door, back_room, back_door):
    objs = _objects(room)
    desks = [o for o in objs if o["class"] == "Desk"]
    assert len(desks) == 1 and (desks[0]["x"], desks[0]["y"]) == (128, 136)
    doors = {o["name"]: o for o in objs if o["class"] == "Door"}
    assert set(doors) == {door} and (doors[door]["width"], doors[door]["height"]) == (16, 32)
    assert {o["name"] for o in _objects(back_room) if o["class"] == "Door"} >= {back_door}
    assert {"room": room, "door": door, "to_room": back_room, "to_door": back_door} in _yaml("connections.yaml")["doors"]
def test_the_study_art_is_appended_after_the_old_metatiles_and_uses_the_free_tiles():
    metas = _yaml("metatiles.yaml")["metatiles"]
    names = [m["name"] for m in metas]
    first = names.index("study_floor")
    assert first == 34 and all(n.startswith("study_") for n in names[first:]) and len(names) - first == 20      # the 34 older Metatiles keep their indices
    used = {t for m in metas[first:] for t in m["tiles"] if t}
    assert min(used) >= 53 and max(used) <= 127, (min(used), max(used))        # the old Tiles are 0 to 52; 128 and up are the torch animation
    assert {m["palette"] for m in metas[first:] if "palette" in m} == {0, 1, 2}
def test_the_studies_use_the_room_palette_set_study_wood_and_the_report_lists_the_doors(built):
    sets = _yaml("areas.yaml")["room_palettes"]
    assert [p["name"] for p in sets] == ["study_wood"] and "sprite_palettes" not in sets[0]
    assert sets[0]["background_palettes"] == [[7, 23, 39], [23, 22, 26], [23, 33, 40]]
    for room in ("study_castle", "study_fire"):
        props = {p["name"]: p["value"] for p in _map(room)["properties"]}
        assert props["palette"] == "study_wood"
    flags = built["flags"]
    assert flags.get("room_palettes"), flags
    report = built["game_a"]
    for room in ("study_castle", "study_fire"):
        assert f"  {room}:" in report
    assert "hub.study_door to study_castle" in report and "cave.study_door to study_fire" in report
def test_sp_hit_is_in_code_bank_7_with_platforms_and_the_plain_rom_has_no_study_code(built):
    """Task 29.3 put sp_hit in the fixed bank (code bank 7 was full with the studies); R65 (2026-12) moves freeze_a.s to code bank 11 with the Platforms, so sp_hit is back in code bank 7 ($8000 window)
    and the fixed bank keeps the 228 bytes for the tables (no -D SPLASH_FIXED)."""
    game = (built["root"] / "game_a" / "mage-game" / "mage-game.lbl").read_text()
    m = re.search(r"al ([0-9A-F]{6}) \.sp_hit\n", game)
    assert m and 0x8000 <= int(m.group(1), 16) < 0xA000, m and m.group(1)
    assert built["flags"].get("platform") and built["flags"].get("studies") and built["flags"].get("splash"), built["flags"]      # the three switches that decide where sp_hit goes
    plain = (built["root"] / "plain_a" / "mage" / "mage.lbl").read_text()
    assert "desk_open" not in plain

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
from test_hud_build import sha, segment_sizes
PROJECT = REPO_ROOT / "games" / "mage"
MAGE_SHA256_PREFIX = "d48969a5"          # spell 4: its own icon (hud.png Tiles 72, 73, 88, 89) and the effects Sprite budget 8; before: 677a2b35 (spell 4, the lightning strike; before: 7d5b338c (fireball range 84 pixels (on screen from the middle); before: 91f4b608 (all spells and levitate from the start (starting_state, Ability Levitate); before: 45563983 (spell 3 part C (the cracked wall in Room start); before: 648342dd (spell 3 part A, the fireball), 73981ba6 (task 29.2 part D (the lava pit and the fireball); before: b476f9b5 (spell 2), f8f6587f (spell 1, a quarter screen), c1af9b8b (half screen), task 29.1 ce491c78
MAGE_GAME_SHA256_PREFIX = "25175f22"     # the stun fix (a spell stun holds the Enemy in place; an invulnerable Enemy is not stunned); before: 4ddb01bb spell 4: the icon, the ring and the screen flash; before: 918da49c (spell 4, the lightning strike (-D STUN); before: c552c49e (fireball range 84 pixels; before: 28cdc0b9 (all spells and levitate from the start; before: 06e84bdc (spell 3 part C (weak walls, -D WEAK); before: fc29380d (spell 3 part B, splash), e339aac6 (unlimited Mana for play-testing (max 255, regen 1); before: 37415bbe (spell 3 part A, the fireball), 4c0e2986 (task 29.2 part D (the lava pit and the fireball); before: c76c7401 (Mana), 9fe2289e (spell 2), f01a735b (spell 1, a quarter screen), ae7f60fa (half screen), task 29.1 c6949214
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
def test_the_ram_leaves_16_bytes_and_zero_page_leaves_2(built):
    report = built["game_a"]
    ram = re.search(r"Linker free RAM \$0300-\$077F \(bytes\)\s+(\d+) /", report)
    zp = re.search(r"Linker free zero page \(bytes\)\s+(\d+) /", report)
    assert ram and int(ram.group(1)) >= 16, ram and ram.group(0)
    assert zp and int(zp.group(1)) >= 2, zp and zp.group(0)
    s = segment_sizes(built["root"] / "game_a" / "mage-game" / "mage-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= 1152 - 16
def test_no_prg_bank_is_more_than_98_percent_full(built):
    for name in ("plain_a", "game_a"):
        banks = re.findall(r"PRG bank (\d+)(?: \([^)]*\))?: (\d+) used, (\d+) free", built[name])
        assert len(banks) == 16, name
        for n, used, free in banks:
            assert int(used) <= 0.98 * (int(used) + int(free)), (name, n, used, free)
def test_mana_is_on_and_the_other_task_28_features_are_not_yet(built):
    flags = built["flags"]
    assert flags.get("game") and flags.get("mana"), flags                     # task 29.2: mana {max: 30}, the frost bolt costs 2
    assert not flags.get("studies") and flags.get("levitate"), flags      # levitate is on (the mage starts with it); studies are not yet
    assert flags.get("fireball") and flags.get("freeze"), flags             # task 29.2 part D: the fireball of the lava pit, frozen by the frost bolt
    assert re.search(r"^mana: \{max: 255, regen_frames: 1\}", (PROJECT / "config" / "game.yaml").read_text(), re.M)   # play-testing: unlimited (the Mana tests of the harness build a copy with max 30)
def test_the_mage_starts_with_every_spell_and_levitate_of_90_frames_and_no_extra_jump(built):
    """Messages: msg.levitate (HOVER) and msg.lightning (BOLT) are short because PRG bank 7 holds the message text and stands at 8,026 of 8,192 bytes (the 98 percent limit is 8,028)."""
    state = (PROJECT / "config" / "starting_state.yaml").read_text()
    assert re.search(r"^abilities: \[Frost, Fire, Lightning, Levitate\]", state, re.M)
    abilities = (PROJECT / "config" / "abilities.yaml").read_text()
    assert re.search(r"name: Levitate, id: 5, effect: levitate, params: \{frames: 90\}", abilities)
    assert "extra_jump" not in abilities
    assert "Levitate of Levitate: hovers for up to 90 frames" in built["game_a"]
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
    assert re.search(r"^  - \{weapon: arcane_missile, tile: \d+\}", hud, re.M)
def test_the_frost_bolt_is_a_ranged_spell_with_2_damage_a_larger_sprite_and_the_whole_screen(built):
    rows = decode_weapon_table((built["root"] / "game_a" / "mage-game" / "data" / "weapon_table.bin").read_bytes())
    w = rows[1]
    assert w.kind == 0 and w.damage == 2, w
    import yaml
    sprites = {s["name"]: s for s in yaml.safe_load((PROJECT / "config" / "sprites.yaml").read_text())["sprites"]}
    assert sprites["frost"]["frame_width"] * sprites["frost"]["frame_height"] > sprites["spark"]["frame_width"] * sprites["spark"]["frame_height"]
    proj = {p["name"]: p for p in yaml.safe_load((PROJECT / "config" / "projectiles.yaml").read_text())["projectiles"]}
    assert proj["frost_bolt"]["sprite"] == "frost" and proj["frost_bolt"]["speed"] * (proj["frost_bolt"]["lifetime"] - 2) // 16 == 256
def test_the_frost_bolt_has_a_spell_icon(built):
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    assert re.search(r"^  - \{weapon: frost_bolt, tile: \d+\}", hud, re.M)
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
def test_the_fireball_has_a_spell_icon_and_the_fire_tome_is_in_room_start(built):
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    assert re.search(r"^  - \{weapon: fireball, tile: \d+\}", hud, re.M)
    assert '"name": "fire_tome"' in (PROJECT / "maps" / "start.json").read_text()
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
def test_the_lightning_strike_has_an_icon_a_tome_and_an_ability(built):
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    assert re.search(r"^  - \{weapon: lightning_strike, tile: \d+\}", hud, re.M)
    assert "name: lightning_tome" in (PROJECT / "config" / "items.yaml").read_text()
    assert "name: Lightning, id: 6, effect: weapon_unlock" in (PROJECT / "config" / "abilities.yaml").read_text()
    assert '"name": "lightning_tome"' in (PROJECT / "maps" / "start.json").read_text()

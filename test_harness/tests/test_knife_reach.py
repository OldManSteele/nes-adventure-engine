"""Task 13A.3 part B: the reach of a melee Main_Weapon, the upgrade, the swing in the air, the swing while climbing, two fixture projects with other names, the name search and the HUD.
The ROM is the Boss test ROM (`nesbuild build <copy of games/boss_probe> --boss-probe`: the combat probe, the Boss and the Items code) of a copy of games/boss_probe whose weapons.yaml, items.yaml and
starting_state.yaml come from an overlay of test_harness/fixtures/knife_projects/<name>/ (two projects: western_knives = pocketknife start and bowie_knife upgrade; dagger_pair = dagger start, long_dagger upgrade; the
fixtures have melee Main_Weapons only). The probe ops: 1 wpn_new_game(row) (what flow.c does with START_MAIN_WEAPON), 2 wpn_death, 52 item_apply(id) (the real Item effect of part A), 23 one frame of the main loop
(wpn_frame, the attack press, swing_step). Targets are the probe's pool Enemies of 1 by 1 pixel; the expected boxes come from the Weapons' own rows of the overlay (Melee_Hitbox offset from the center of the
Player_Hitbox, R23.10 to R23.12; the box starts at center + offset_x facing right and mirrors facing left). A Continue does not run wpn_new_game (flow.c choice), so the Main_Weapon of a Continue is the byte after a
death: the flow ROM test of part A (test_upgrade_weapon.py) covers the real Game Over and CONTINUE, this file covers the reach after the death.
Long tests: none (a few hundred probe steps a project; each ROM build about 20 s)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols
from nesbuild.build import build_project
from nesbuild import hud as hudlib
import test_combat as tc
from test_combat import DScript, Step, TF_ACTIVE, play
REPO = tc.REPO
BASE = REPO / "games" / "boss_probe"
OVERLAYS = REPO / "test_harness" / "fixtures" / "knife_projects"
PROJECTS = ["western_knives", "dagger_pair"]
emulator = pytest.mark.emulator
OP_NEW, OP_DEATH, OP_APPLY, OP_DFRAME = 1, 2, 52, 23
GROUNDED, AIRBORNE, CLIMBING = 0, 1, 3
FACING_LEFT = 0x02
NONE, SWING = 0, 2
UPGRADE_ITEM = 6                                    # the item_table row of `upgrade_knife` (the Items of games/boss_probe in name order, then the fixture's: ammo_box 0 ... rapid_pack 5, upgrade_knife 6)
PX, PY = 40, 40                                     # as test_combat.py; the air swing is tried 30 pixels higher
SOURCE_ROOTS = [REPO / "engine", REPO / "build_tool" / "nesbuild"]
SOURCE_SUFFIXES = {".c", ".h", ".s", ".inc", ".py", ".yaml", ".yml", ".md", ".txt", ".cfg", ".json", ".lua"}
class Fixture:
    """One overlay project: its Weapons, the start row, the upgrade row, the hero's hitbox and the ROM."""
    def __init__(self, name, root):
        self.name = name
        game = root / "boss_probe"
        shutil.copytree(BASE, game)
        for f in ("weapons.yaml", "items.yaml", "starting_state.yaml"):
            shutil.copyfile(OVERLAYS / name / f, game / "config" / f)
        self.game = game
        weapons = yaml.safe_load((game / "config" / "weapons.yaml").read_text())
        self.mains = sorted(weapons["main_weapons"], key=lambda w: w["name"])
        self.cfg = {w["name"]: w for w in self.mains}
        self.row = {w["name"]: i for i, w in enumerate(self.mains)}
        self.start = yaml.safe_load((game / "config" / "starting_state.yaml").read_text())["main_weapon"]
        self.upgrade = next(i for i in yaml.safe_load((game / "config" / "items.yaml").read_text())["items"] if i["effect"] == "upgrade_main_weapon")["main_weapon"]
        hero = next(s for s in yaml.safe_load((game / "config" / "sprites.yaml").read_text())["sprites"] if s["name"] == "hero")["hitbox"]
        self.hero = hero
        assert build_project(game, root / "build", boss=True) == 0
        out = root / "build" / "boss_probe-boss"
        self.out = out
        self.rom, self.sym = out / "boss_probe-boss.nes", load_symbols(out / "boss_probe-boss.lbl")
        header = self.rom.read_bytes()[:16]
        self.table_prg = (header[4] * 2 - 2) * 8192 + (self.sym["enemy_table"] - 0xC000)
    def box(self, name, left=False, px=PX, py=PY):
        """The Melee_Hitbox in pixels (x0, y0, x1, y1), inclusive."""
        h, b = self.hero, self.cfg[name]["melee_hitbox"]
        cx, cy = px + h["offset_x"] + h["width"] // 2, py + h["offset_y"] + h["height"] // 2
        x0 = cx - b["offset_x"] - b["width"] if left else cx + b["offset_x"]
        y0 = cy + b["offset_y"]
        return x0, y0, x0 + b["width"] - 1, y0 + b["height"] - 1
    def cycle(self, name):
        c = self.cfg[name]
        return c["startup_frames"] + c["active_frames"] + c["recovery_frames"]
    def player(self, left=False, state=GROUNDED, py=PY):
        h = self.hero
        return [("ph_x", 0, PX << 8, 3), ("ph_y", 0, py << 8, 3), ("ph_hbx", 0, h["offset_x"], 1), ("ph_hby", 0, h["offset_y"], 1), ("ph_hbw", 0, h["width"], 1),
                ("ph_hbh", 0, h["height"], 1), ("ph_flags", 0, FACING_LEFT if left else 0, 1), ("ph_state", 0, state, 1)]
@pytest.fixture(scope="module", params=PROJECTS)
def fx(request, tmp_path_factory):
    return Fixture(request.param, tmp_path_factory.mktemp(request.param))
def new_game(s, fx, row, **pl):
    return s.add(OP_NEW, row, w=fx.player(**pl) + [("ability_mask", 0, 0, 2)])
def trial(s, fx, name, x, y, left=False, state=GROUNDED, py=PY, press=True):
    """A target of 1 by 1 pixel at (x, y), then one attack press on the first frame and the frames of the whole cycle of the Weapon `name` (the Swing ends before the next trial): the index of the last step."""
    s.target(0, x, y, 1, 1, health=50)
    idx = [s.dframe(0, press and k == 0, w=fx.player(left=left, state=state, py=py) if k == 0 else ()) for k in range(fx.cycle(name) + 2)]
    return idx[-1]
def hit(recs, i):
    return recs[i]["tgt_health"][0] < 50
@pytest.fixture(scope="module")
def run(fx):
    s, k = DScript(), {}
    s.room(fx)
    start = fx.row[fx.start]
    k["new"] = new_game(s, fx, start)
    def reach_trials(tag, name):
        for left in (False, True):
            x0, y0, x1, y1 = fx.box(name, left)
            edge, beyond = (x0, x0 - 1) if left else (x1, x1 + 1)
            yy = y0 + 1
            if tag == "start":
                new_game(s, fx, start, left=left)
            k[f"{tag}_{left}_edge"] = trial(s, fx, name, edge, yy, left=left)
            k[f"{tag}_{left}_beyond"] = trial(s, fx, name, beyond, yy, left=left)
    reach_trials("start", fx.start)
    # the upgrade Item (the real item_apply): the reach of the upgrade, tried on the far side of the start Weapon's reach
    k["before_apply"] = s.add(0)
    k["apply"] = s.add(OP_APPLY, UPGRADE_ITEM)
    reach_trials("upgrade", fx.upgrade)
    # the pocket start reach no longer hits where only the upgrade reaches
    sx0, sy0, sx1, sy1 = fx.box(fx.start)
    ux0, uy0, ux1, uy1 = fx.box(fx.upgrade)
    k["between"] = trial(s, fx, fx.upgrade, sx1 + 1, sy0 + 1)                     # beyond the start reach, inside the upgrade's: hit now
    # the upgrade survives a death (wpn_death): the same reach
    k["death"] = s.add(OP_DEATH)
    k["after_death_edge"] = trial(s, fx, fx.upgrade, ux1, uy0 + 1)
    k["after_death_beyond"] = trial(s, fx, fx.upgrade, ux1 + 1, uy0 + 1)
    # a New Game puts the start Weapon back (flow.c START_MAIN_WEAPON) and the short reach with it
    k["new2"] = new_game(s, fx, start)
    k["new2_between"] = trial(s, fx, fx.start, sx1 + 1, sy0 + 1)
    # the swing in the air: the Player 30 pixels higher, a target at the height that the ground box does not reach (it is above the ground box's top row), at the horizontal edge
    new_game(s, fx, start)
    air_y = sy0 - 30
    k["ground_miss"] = trial(s, fx, fx.start, sx1, air_y)                          # on the ground: the target is above the box
    new_game(s, fx, start)
    k["air_hit"] = trial(s, fx, fx.start, sx1, air_y, state=AIRBORNE, py=PY - 30)
    # the press itself in the air: the result of the first frame is a Swing
    new_game(s, fx, start)
    s.target(0, 200, 10, 1, 1, health=50)
    k["air_first"] = s.dframe(0, True, w=fx.player(state=AIRBORNE, py=PY - 30))
    # climbing: no Swing even with a target in the box, the press is ignored, and a ground press right after swings
    new_game(s, fx, start)
    s.target(0, sx1, sy0 + 1, 1, 1, health=50)
    k["climb"] = [s.dframe(0, True, w=fx.player(state=CLIMBING) if j == 0 else ()) for j in range(fx.cycle(fx.start) + 2)]
    k["ground_after_climb"] = s.dframe(0, True, w=fx.player(state=GROUNDED))
    return k, play(fx, s.steps), s
@emulator
def test_the_player_starts_with_the_starting_states_main_weapon(fx, run):
    k, recs, _ = run
    assert fx.row[fx.start] != fx.row[fx.upgrade]
    assert recs[k["new"]]["wpn_main"] == fx.row[fx.start]
    gen = (fx.out / "generated" / "config_generated.inc")
    text = gen.read_text() if gen.exists() else next(fx.out.rglob("config_generated.inc")).read_text()
    assert int(re.search(r"START_MAIN_WEAPON\s*=\s*(\d+)", text).group(1)) == fx.row[fx.start]
@emulator
def test_the_start_swing_hits_at_its_reach_and_not_one_pixel_beyond_both_facings(fx, run):
    k, recs, _ = run
    for left in (False, True):
        assert hit(recs, k[f"start_{left}_edge"]), left
        assert not hit(recs, k[f"start_{left}_beyond"]), left
@emulator
def test_collecting_the_upgrade_item_changes_the_equipped_row_and_the_swing_reaches_further(fx, run):
    k, recs, _ = run
    assert recs[k["before_apply"]]["wpn_main"] == fx.row[fx.start]
    assert recs[k["apply"]]["wpn_main"] == fx.row[fx.upgrade]
    for left in (False, True):
        assert hit(recs, k[f"upgrade_{left}_edge"]), left
        assert not hit(recs, k[f"upgrade_{left}_beyond"]), left
    assert hit(recs, k["between"])                              # one pixel beyond the start reach: the upgrade hits it
    assert fx.box(fx.upgrade)[2] > fx.box(fx.start)[2]
@emulator
def test_the_upgrade_survives_a_death_and_a_new_game_restores_the_start_weapon(fx, run):
    k, recs, _ = run
    assert recs[k["death"]]["wpn_main"] == fx.row[fx.upgrade]
    assert hit(recs, k["after_death_edge"]) and not hit(recs, k["after_death_beyond"])
    assert recs[k["new2"]]["wpn_main"] == fx.row[fx.start]
    assert not hit(recs, k["new2_between"])
@emulator
def test_a_swing_in_the_air_reaches_a_higher_target_than_a_ground_swing(fx, run):
    k, recs, _ = run
    assert not hit(recs, k["ground_miss"])
    assert hit(recs, k["air_hit"])
    assert recs[k["air_first"]]["cp_r"] == SWING                 # the press in the air starts a Swing
@emulator
def test_a_swing_is_blocked_while_climbing_and_allowed_again_after(fx, run):
    k, recs, _ = run
    for i in k["climb"]:
        assert recs[i]["cp_r"] == NONE and recs[i]["wpn_swing_phase"] == 0 and recs[i]["tgt_health"][0] == 50
    assert recs[k["ground_after_climb"]]["cp_r"] == SWING
# ---- the HUD, the Build_Tool and the name search
def test_the_hud_of_a_melee_main_weapon_project_has_no_weapon_meter(fx):
    models = {"hud.yaml": yaml.safe_load((fx.game / "config" / "hud.yaml").read_text())}
    assert "weapon_meter" not in models["hud.yaml"]["elements"]
    table = hudlib.hud_table(models)
    assert (table[0] >> 2) & 1 == 0                              # flags bit 2: the Weapon_Meter is not defined
def source_files():
    for root in SOURCE_ROOTS:
        for p in root.rglob("*"):
            if p.is_file() and p.suffix in SOURCE_SUFFIXES and "__pycache__" not in p.parts:
                yield p
NAMES = ["pocketknife", "pocket_knife", "pocket knife", "bowie_knife", "bowie knife", "bowieknife", "bowie", "dagger", "sword"]
def test_no_weapon_name_of_either_fixture_project_is_in_the_engine_or_the_build_tool_sources():
    words = []
    for name in PROJECTS:
        weapons = yaml.safe_load((OVERLAYS / name / "weapons.yaml").read_text())["main_weapons"]
        words += [w["name"] for w in weapons]
    needles = sorted({*NAMES, *words})
    found = []
    files = list(source_files())
    assert len(files) > 100
    for p in files:
        text = p.read_text(errors="replace").lower()
        for n in needles:
            if re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", text):
                found.append((str(p.relative_to(REPO)), n))
    assert found == []
def test_the_two_fixture_projects_have_other_names_and_a_different_start():
    a, b = ({w["name"] for w in yaml.safe_load((OVERLAYS / n / "weapons.yaml").read_text())["main_weapons"]} for n in PROJECTS)
    assert a.isdisjoint(b)
    starts = [yaml.safe_load((OVERLAYS / n / "starting_state.yaml").read_text())["main_weapon"] for n in PROJECTS]
    assert starts == ["pocketknife", "dagger"]

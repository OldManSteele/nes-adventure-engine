"""Task 13A.4 part C (R23.44, R52.9; tasks.md "Carried from 13A.3"): the Main_Weapon upgrade survives a save and a load.
The ROM is test_save_engine.py's (`nesbuild build <copy of games/checkpoint_world> --flow`) with an overlay: the melee Main_Weapons of test_harness/fixtures/knife_projects/dagger_pair (dagger start, long_dagger upgrade),
the Starting_State's Main_Weapon dagger and the one Item `heart` (upgrade_main_weapon, replacement long_dagger), as test_upgrade_weapon.py. Steps: a New Game (wpn_main = dagger), the real item_apply of the Item
(wpn_main = long_dagger), save_write, a second New Game (wpn_new_game(START_MAIN_WEAPON): dagger again), save_load: wpn_main is the long_dagger again.
The --flow ROM runs no swing (its probe has no combat operations; the Engine cannot be changed here), so the reach is read from the weapon_table row of the ROM that wpn_main selects after the load: the Melee_Hitbox
bytes (width, offset_x) of that row are the long_dagger's, and its reach (offset_x + width) is longer than the dagger's. That a swing reaches as far as the row says (and one pixel more misses) is test_knife_reach.py.
Long tests: none (a few hundred probe frames)."""
from __future__ import annotations
import io
import shutil
import pytest
import yaml
from harness import load_symbols
from nesbuild import save
from nesbuild.build import BuildContext, build_project, stage_load
from test_combat_world_probe import emulator
from test_flow import START, START_POS, Run
from test_save_engine import LOAD, WRITE, SLOT, call, run, junk
from test_world import REPO, Step
OVERLAY = REPO / "test_harness" / "fixtures" / "knife_projects" / "dagger_pair"
W_ROW, W_WIDTH, W_OFFSET_X = 20, 8, 10                       # weapon_table row size and the byte offsets of weapons.py (the table starts with a count byte)
DAGGER, LONG_DAGGER, UPGRADE_ITEM = 0, 1, 0
class Built:
    def __init__(self, root):
        game = root / "checkpoint_world"
        shutil.copytree(REPO / "games" / "checkpoint_world", game)
        shutil.copyfile(OVERLAY / "weapons.yaml", game / "config" / "weapons.yaml")
        (game / "config" / "starting_state.yaml").write_text("room: start\nentry_x: 24\nentry_y: 168\nmax_health: 50\nmain_weapon: dagger\n")
        (game / "config" / "items.yaml").write_text("items:\n  - name: heart\n    effect: upgrade_main_weapon\n    main_weapon: long_dagger\n    sprite: spark\n")
        err = io.StringIO()
        assert build_project(game, root / "build", flow=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
        out = root / "build" / "checkpoint_world-flow"
        self.rom, self.sym = out / "checkpoint_world-flow.nes", load_symbols(out / "checkpoint_world-flow.lbl")
        ctx = BuildContext(project=game.resolve(), out_dir=root)
        stage_load(ctx)
        self.layout = save.layout_of(ctx.models, ctx.rooms)
        self.maxima = tuple(save.special_ammo_maxima(ctx.models))
        self.sym = {**self.sym, "sv_slot": SLOT}
        self.weapons = {w["name"]: w for w in yaml.safe_load((game / "config" / "weapons.yaml").read_text())["main_weapons"]}
        data = self.rom.read_bytes()
        self.table = 16 + (data[4] * 2 - 2) * 8192 + (self.sym["weapon_table"] - 0xC000)
        self.data = data
        hb = next(x for x in yaml.safe_load((game / "config" / "sprites.yaml").read_text())["sprites"] if x["name"] == "hero")["hitbox"]
        self.hitbox = (hb["offset_x"], hb["offset_y"], hb["width"], hb["height"])
    def row(self, i):
        o = self.table + 1 + W_ROW * i
        return self.data[o + W_WIDTH], self.data[o + W_OFFSET_X]
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("saveupgrade"))
@emulator
def test_the_main_weapon_upgrade_survives_a_save_and_a_load_and_reaches_further(built):
    b = built
    s = Run(b)
    s.load(START, *START_POS)
    s.new_game(START, *START_POS)
    started = len(s.steps) - 1
    s.add(Step(31, [("wp_a", 0, UPGRADE_ITEM, 1)]))
    upgraded = len(s.steps) - 1
    written = call(s, WRITE)
    s.new_game(START, *START_POS)                               # a new game: wpn_new_game(START_MAIN_WEAPON)
    fresh = len(s.steps) - 1
    junk(s, b)                                                  # (its other values; the Main_Weapon is the one of the New Game)
    s.write(("wpn_main", 0, DAGGER, 1))
    loaded = call(s, LOAD)
    recs, _cyc, _log = run(b, s.steps)
    assert recs[started]["wpn_main"] == DAGGER and recs[upgraded]["wpn_main"] == LONG_DAGGER
    assert recs[written]["wpn_main"] == LONG_DAGGER
    assert recs[fresh]["wpn_main"] == DAGGER
    assert recs[loaded]["wp_result"] == 1 and recs[loaded]["wpn_main"] == LONG_DAGGER
    for name in ("dagger", "long_dagger"):                            # the ROM rows are the fixture's Melee_Hitboxes
        box = b.weapons[name]["melee_hitbox"]
        assert b.row({"dagger": DAGGER, "long_dagger": LONG_DAGGER}[name]) == (box["width"], box["offset_x"] & 0xFF), name
    width, off = b.row(recs[loaded]["wpn_main"])
    short_w, short_off = b.row(DAGGER)
    assert off + width > short_off + short_w                    # the loaded Main_Weapon reaches further than the start Weapon
    assert off + width == 6 + 26 and short_off + short_w == 6 + 12

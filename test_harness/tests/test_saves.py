"""Task 15F.4: optional saves and Save_Points in the ROM (R52.1, R52.5, R52.11, R52.12, R51.2; docs/spec-proposals/configured-game-flow.md section 4).
Two kinds of run, both in the emulator:
1. The Save_Point kinds (`scenario`, the probe ROM of test_save_points.py and test_save_boss.py: `nesbuild build <copy of games/checkpoint_world> --flow`, an erased PRG-RAM). One run for each variant of the project:
   every Save_Point on (what the project is), the Checkpoint without `save`, the Area without `save_on_enter`, the Boss without `save_on_defeat`. Each run plays a Boss defeat (the real boss_frame path of
   test_save_boss.py), a Room Checkpoint (hub) and an Area-change entry (test_save_points.py), and records the steps in which a Save_Record was written. With every Save_Point on each of the three writes one
   record, as before this task; with one Save_Point off exactly that one writes nothing and the other two still write.
2. The game ROM of a copy of games/mana_world (`game_runs`, lua/saves_points.lua): a New Game, the Item with `save_on_collect` and the Item without it, then a power cycle. Variants: saves on with
   `save_on_collect` on mana_potion (no record at the New Game, as before; one when the potion is collected; none for the other Item; the title after the power cycle has a valid record), and `saves: false`
   (no save_write in the ROM, no record at all, the title has no record after the power cycle).
The header of a `saves: false` ROM (no battery bit, no PRG-RAM) is checked by test_saves_build.py. Long tests: none (about 1 minute: six builds, six runs)."""
from __future__ import annotations
import io
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild import save
from nesbuild.build import BuildContext, build_project, stage_load
from test_combat_world_probe import emulator
import test_flow
from test_flow import Built, Run, START, START_POS, HUB, NEW_GAME, ERASED_SLOT
from test_save_engine import EXTRA, SLOT, reads as engine_reads
from test_save_boss import BOSS_FRAMES, CARD_FRAMES, DEFEAT_FRAMES, LC_DYING, LC_SHIFT
from test_save_points import FD_AREA_ENTRY, ENTRY
from test_world import Step, lua_steps, parse_records
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
def drop(path, pattern):
    text = path.read_text()
    assert re.search(pattern, text, re.M), pattern
    path.write_text(re.sub(pattern, "", text, flags=re.M))
def checkpoint_off(game):
    import json
    for f in (game / "maps").glob("*.json"):
        doc = json.loads(f.read_text())
        for layer in doc["layers"]:
            for o in layer.get("objects", ()) if layer["type"] == "objectgroup" else ():
                if o.get("class") == "Checkpoint":
                    o.pop("properties", None)
        f.write_text(json.dumps(doc, indent=1) + "\n")
def area_off(game):
    drop(game / "config" / "areas.yaml", r"^    save_on_enter: true\n")
def boss_off(game):
    drop(game / "config" / "bosses.yaml", r"^    save_on_defeat: true\n")
VARIANTS = {"all_on": lambda game: None, "checkpoint_off": checkpoint_off, "area_off": area_off, "boss_off": boss_off}
def reads(b):
    return [*engine_reads(b.layout), ("sv_req", 0, 1), ("fl_phase", 0, 1), ("fd_phase", 0, 1), ("boss_state", 0, 1), ("tr_sealed", 0, 1)]
def build_variant(root, edit):
    variant = root / "variant"
    shutil.copytree(test_flow.PROJECT, variant)
    edit(variant)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(test_flow, "PROJECT", variant)
        b = Built(root)
    ctx = BuildContext(project=(root / "checkpoint_world").resolve(), out_dir=root)
    stage_load(ctx)
    b.layout = save.layout_of(ctx.models, ctx.rooms)
    b.maxima = tuple(save.special_ammo_maxima(ctx.models))
    b.sym = {**b.sym, "sv_slot": SLOT}
    return b
def play(b):
    s, k = Run(b), {}
    s.load(START, *START_POS)
    k["new"] = s.new_game(START, *START_POS)[1][-1]                                     # a New Game in the Boss Room: the Boss spawns
    k["boss_from"] = len(s.steps)
    for _ in range(CARD_FRAMES):
        s.add(Step(31, [("wp_a", 0, BOSS_FRAMES, 1)]))
    s.write(("boss_state", 0, LC_DYING << LC_SHIFT, 1))
    for _ in range(DEFEAT_FRAMES):
        s.add(Step(31, [("wp_a", 0, BOSS_FRAMES, 1)]))
    s.add(Step(31, [("wp_a", 0, BOSS_FRAMES, 1)]))
    s.frames(4)
    k["boss_to"] = len(s.steps) - 1
    k["hub_from"] = s.load(HUB, 120, 152)                                               # the Room Checkpoint of hub is recorded when the Room opens
    s.frames(4)
    k["hub_to"] = len(s.steps) - 1
    s.write(("rs_room", 0, START, 1), ("rs_x", 0, START_POS[0], 2), ("rs_y", 0, START_POS[1], 2), ("ph_state", 0, 0, 1), ("wp_a", 0, 0xFF, 1))
    s.add(Step(31))                                                                     # an Area-change entry: a New Game's fade whose flags and entry the harness changes
    s.write(("fd_flags", 0, FD_AREA_ENTRY, 1), ("fd_ex", 0, ENTRY[0], 2), ("fd_ey", 0, ENTRY[1], 2))
    k["area_from"] = len(s.steps)
    s.frames(NEW_GAME)
    k["area_to"] = len(s.steps) - 1
    script = lua_steps(s.steps, reads(b)).replace("local out = {}\n", "local out = {}\n" + EXTRA, 1)
    res = run_rom(b.rom, b.sym, script, timeout_s=300, allow_lag=True, save_ram=ERASED_SLOT)
    assert res.ok, (res.failed, res.output[-800:])
    log = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(e.split(":"))) for e in res.info["save_log"].split(",") if e]
    steps = sorted({step for step, _a, _v in log})
    return {name: sum(1 for st in steps if k[f"{name}_from"] <= st <= k[f"{name}_to"]) for name in ("boss", "hub", "area")}, parse_records(res.info["records"], reads(b)), k
@pytest.fixture(scope="module")
def scenario(tmp_path_factory):
    return {name: play(build_variant(tmp_path_factory.mktemp(f"saves_{name}"), edit)) for name, edit in VARIANTS.items()}
@emulator
def test_with_every_save_point_on_the_boss_the_checkpoint_and_the_area_entry_each_write_one_record(scenario):
    assert scenario["all_on"][0] == {"boss": 1, "hub": 1, "area": 1}
@emulator
def test_a_checkpoint_without_save_writes_no_record_and_the_other_save_points_still_do(scenario):
    assert scenario["checkpoint_off"][0] == {"boss": 1, "hub": 0, "area": 1}
@emulator
def test_an_area_without_save_on_enter_writes_no_record_on_entry(scenario):
    assert scenario["area_off"][0] == {"boss": 1, "hub": 1, "area": 0}
@emulator
def test_a_boss_without_save_on_defeat_writes_no_record_and_the_defeat_still_sets_its_flag(scenario):
    counts, recs, k = scenario["boss_off"]
    assert counts == {"boss": 0, "hub": 1, "area": 1}
    assert recs[k["boss_to"]]["defeated_flags"] & 1                                       # the Boss was defeated: its Defeated_Flag is set, only the record is not written
# ------------------------------------------------------------------------------------------------ the game ROM: the Area entry, the Item and the title
ITEM_BIG, ITEM_POTION = 0, 4                                # big_potion, mana_potion: the Item ids of games/mana_world (sorted names)
def game_variant(root, name, edit):
    dst = root / "mana_world"
    shutil.copytree(REPO / "games" / "mana_world", dst)
    edit(dst)
    err = io.StringIO()
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
    built = root / "build" / "mana_world-game"
    script = f"ITEM_BIG, ITEM_POTION = {ITEM_BIG}, {ITEM_POTION}\nBAR_X, BAR_Y, BAR_W = 12, 3, 10\nMAX_FRAMES = 4000\n" + (HARNESS_DIR / "lua" / "saves_points.lua").read_text()
    result = run_rom(built / "mana_world-game.nes", load_symbols(built / "mana_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items() if re.fullmatch(r"(w_\w+|title_rec_\d|tsel1|potion_taken|big_taken|lag)", k)}
def item_on(game):
    p = game / "config" / "items.yaml"
    p.write_text(p.read_text().replace("  - name: mana_potion\n", "  - name: mana_potion\n    save_on_collect: true\n", 1))
def no_saves(game):
    drop(game / "config" / "game.yaml", r"^saves: true\n")
    area_off(game)
@pytest.fixture(scope="module")
def game_runs(tmp_path_factory):
    out = {}
    for name, edit in (("on", item_on), ("saves_off", no_saves)):
        out[name] = game_variant(tmp_path_factory.mktemp(f"saves_game_{name}"), name, edit)
    return out
@emulator
def test_a_game_with_saves_writes_at_the_area_entry_and_at_the_item_with_save_on_collect_only(game_runs):
    r = game_runs["on"]
    assert r["potion_taken"] == 1 and r["big_taken"] == 1
    assert (r["w_start"], r["w_potion"], r["w_big"]) == (0, 1, 1)           # a New Game writes none (R52.7, as before); the potion (save_on_collect) writes one; the big potion (no key) none
    assert (r["title_rec_0"], r["title_rec_1"]) == (0, 1)                   # no record at power on; a valid one after the power cycle (CONTINUE is offered)
    assert r["lag"] == 0
@emulator
def test_a_game_without_saves_writes_no_record_and_the_title_offers_no_continue(game_runs):
    r = game_runs["saves_off"]
    assert r["potion_taken"] == 1 and r["big_taken"] == 1
    assert (r["w_start"], r["w_potion"], r["w_big"], r["w_total"]) == (0, 0, 0, 0)
    assert (r["title_rec_0"], r["title_rec_1"]) == (0, 0)                   # no CONTINUE after the power cycle (R52.11)
    assert r["lag"] == 0

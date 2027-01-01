"""Task 28.6: the shared Mana pool in the game ROM (R56, R57.5; games/mana_world, `nesbuild build games/mana_world --game`; lua/mana_world.lua). The fixture has mana {max 50, start 30}, the Main_Weapon
arcane_blast (melee) and three spells that spend from the pool (firebolt 5, frost_nova 12, thunder 20), the Items mana_potion (+20), big_potion (+255) and mana_crystal (maximum +10), the Ability Levitate
(30 frames) and a mana_bar of 10 Tiles (segment 6) in the HUD. Every run starts at the title, takes START and plays in the real game loop (the Items are put into the Items pool at the Player and collected by
item_frame, the Save_Record is written by flow_frame and read by CONTINUE after emu.reset()).
  spells run   each spell spends its cost; the Main_Weapon spends none; a cast with too little Mana gives the Ammo_Warning, fires nothing and equips the Main_Weapon; Items: refill, cap at the maximum, the
               raise of the maximum; a levitate hover leaves the Mana byte unchanged (R57.5); the Save_Record holds the Mana and its maximum and no selected spell; CONTINUE restores both and equips the Main_Weapon;
               the Mana bar Tiles; the HUD cost and lag frames
  regen run    regen_frames 30, start 0: +1 every 30 gameplay frames, nothing on the title, in the fade, in a pause or in a Transition_Scroll, no regeneration above the maximum
  property     300 random steps (SELECT, fire, three Items) against a model of the rules, and 0 <= Mana <= maximum in every frame (R56.9)
Long tests: none (about 1 minute: three builds, three runs)."""
from __future__ import annotations
import random
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "mana_world"
pytestmark = pytest.mark.emulator
ITEM_BIG, ITEM_CRYSTAL, ITEM_POTION = 0, 3, 4              # big_potion, mana_crystal, mana_potion: the Item ids (sorted names)
BAR_X, BAR_Y, BAR_W, FULL, EMPTY = 12, 3, 10, 60, 61
COST = {0: 0, 1: 5, 2: 12, 3: 20}                          # by wpn_sel: arcane_blast, firebolt, frost_nova, thunder


def build(tmp_path_factory, name, edit=None, no_bar=False):
    root = tmp_path_factory.mktemp(name)
    dst = root / "mana_world"
    shutil.copytree(PROJECT, dst)
    if no_bar:
        h = dst / "config" / "hud.yaml"
        h.write_text(re.sub(r"  mana_bar: .*\n", "", h.read_text()))
    if edit:
        g = dst / "config" / "game.yaml"
        g.write_text(g.read_text().replace("mana: {max: 50, start: 30}", edit))
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "mana_world-game"


def constants(built):
    return {k: int(v) for k, v in re.findall(r"#define (SAVE_\w+)\s+(\d+)", (built / "generated" / "save_record.h").read_text())}


def run(built, mode, frames, steps=()):
    c = constants(built)
    prelude = (f"STEPS = {{{','.join(map(str, steps))}}}\nMODE = '{mode}'\nSLOT_SIZE = {c['SAVE_SLOT_SIZE']}\nITEM_BIG, ITEM_CRYSTAL, ITEM_POTION = {ITEM_BIG}, {ITEM_CRYSTAL}, {ITEM_POTION}\n"
               f"BAR_X, BAR_Y, BAR_W = {BAR_X}, {BAR_Y}, {BAR_W}\nMAX_FRAMES = {frames}\n")
    script = prelude + (HARNESS_DIR / "lua" / "mana_world.lua").read_text()
    result = run_rom(built / "mana_world-game.nes", load_symbols(built / "mana_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: v for k, v in result.info.items()}


@pytest.fixture(scope="module")
def spells_build(tmp_path_factory):
    return build(tmp_path_factory, "mana_spells")


@pytest.fixture(scope="module")
def spells(spells_build):
    return run(spells_build, "spells", 6000)


@pytest.fixture(scope="module")
def regen(tmp_path_factory):
    return run(build(tmp_path_factory, "mana_regen", "mana: {max: 50, start: 0, regen_frames: 30}"), "regen", 5000)


def bar_of(text):
    return [int(v) for v in text.split(",")]


def expected_bar(mana, mx, seg=6, width=BAR_W):
    nseg = min(-(-mx // seg), width)
    full = min(-(-mana // seg), nseg)
    return [FULL] * full + [EMPTY] * (nseg - full) + [0] * (width - nseg)


# ------------------------------------------------------------------------------------------------ R56.1, R56.3: the start and the spells
def test_the_mana_starts_at_its_start_value_with_its_maximum(spells):
    assert (int(spells["mana0"]), int(spells["max0"])) == (30, 50)
    assert bar_of(spells["bar0"]) == expected_bar(30, 50) == [FULL] * 5 + [EMPTY] * 4 + [0]


def test_each_spell_spends_its_cost(spells):
    for label, sel, before, after in (("f1", 1, 30, 25), ("f2", 1, 25, 20), ("f3", 2, 20, 8)):
        assert int(spells[label + "_sel"]) == sel and (int(spells[label + "_before"]), int(spells[label + "_after"])) == (before, after), label
        assert int(spells[label + "_since"]) <= 3, label + ": a shot was fired"
        assert int(spells[label + "_warn"]) == 0, label


def test_arcane_blast_the_main_weapon_spends_none(spells):
    assert int(spells["arc_before"]) == int(spells["arc_after"]) == 30
    assert int(spells["arc_sel"]) == 0 and int(spells["arc_swing"]) != 0, "the Swing began with no Mana spent"


def test_a_cast_with_too_little_mana_is_refused_with_the_ammo_warning_and_the_main_weapon_equipped(spells):
    assert int(spells["sel3"]) == 3                                          # thunder (20) is selected with 8 Mana
    assert (int(spells["f4_before"]), int(spells["f4_after"])) == (8, 8)       # nothing spent
    assert int(spells["f4_since"]) >= 30                                       # wpn_since_shot not reset: no projectile
    assert int(spells["f4_warn"]) > 0                                          # the Ammo_Warning (wpn_warn counts down from 30)
    assert int(spells["f4_sel"]) == 0 and int(spells["after_refusal_sel"]) == 0    # the Main_Weapon is equipped (R23.13)


def test_the_hud_queues_nothing_while_the_mana_is_unchanged(spells):
    assert int(spells["idle_units"]) == 0


def test_the_mana_bar_follows_the_mana_one_tile_a_segment(spells):
    for label, mana, mx in (("f1", 25, 50), ("f2", 20, 50), ("f3", 8, 50), ("f4", 8, 50), ("potion", 28, 50), ("big", 50, 50), ("crystal", 50, 60), ("big2", 60, 60), ("f5", 48, 60)):
        assert bar_of(spells[label + "_bar"]) == expected_bar(mana, mx), label


# ------------------------------------------------------------------------------------------------ R56.6: the Items
def test_the_mana_item_refills_and_is_capped_at_the_maximum(spells):
    assert spells["potion_taken"] == "1" and int(spells["potion_mana"]) == 28
    assert spells["big_taken"] == "1" and int(spells["big_mana"]) == 50 and int(spells["big_max"]) == 50


def test_the_maximum_rises_with_the_item_and_the_mana_is_capped_at_the_new_maximum(spells):
    assert spells["crystal_taken"] == "1" and (int(spells["crystal_mana"]), int(spells["crystal_max"])) == (50, 60)
    assert spells["big2_taken"] == "1" and int(spells["big2_mana"]) == 60


# ------------------------------------------------------------------------------------------------ R57.5: the hover
def test_a_levitate_hover_leaves_the_mana_byte_unchanged(spells):
    assert int(spells["hover_steps"]) >= 20 and int(spells["hover_max_t"]) >= 20, "the hover ran"
    assert int(spells["hover_changes"]) == 0 and int(spells["hover_base"]) == int(spells["hover_after"]) == 60


# ------------------------------------------------------------------------------------------------ R56.2, R56.8: the save and CONTINUE
def test_continue_gives_a_full_levitate_charge(spells):
    """Task 31.3 (R57.9): the charge was 3 when the game was saved and the console reset; after CONTINUE it is the 30 frames of the Ability (at most 20 steps of refill could not reach it)."""
    assert int(spells["cont_charge"]) == 30
def test_the_save_record_holds_the_mana_and_its_maximum_and_no_selected_spell(spells, spells_build):
    c = constants(spells_build)
    rec = bytes.fromhex(spells["slot"])
    n = c["SAVE_RECORD_SIZE"]
    assert len(rec) == 2 * n
    new = max((rec[:n], rec[n:]), key=lambda r: int.from_bytes(r[:2], "little"))
    assert (new[c["SAVE_OFF_MANA"]], new[c["SAVE_OFF_MANA_MAX"]]) == (48, 60)
    assert int(spells["pre_sel2"]) == 3, "a spell was selected when the record was written"
    fields = (c["SAVE_SIZE_SEQ"], c["SAVE_SIZE_FLAGS"], c["SAVE_SIZE_ABILITIES"], c["SAVE_SIZE_AMMO"], c["SAVE_SIZE_MAX_HEALTH"], c["SAVE_SIZE_MAX_AMMO"], c["SAVE_SIZE_MANA"],
              c["SAVE_SIZE_MANA_MAX"], c["SAVE_SIZE_WPN_MAIN"], c["SAVE_SIZE_RS_ROOM"], c["SAVE_SIZE_RS_X"], c["SAVE_SIZE_RS_Y"], c["SAVE_SIZE_CHECKSUM"])
    assert sum(fields) == n, "every byte of the record is a named field and none is a selection"


def test_continue_restores_the_mana_and_its_maximum_and_equips_the_main_weapon(spells):
    assert spells["title_rec_1"] != "0"
    assert (int(spells["cont_mana"]), int(spells["cont_max"])) == (48, 60)
    assert int(spells["pre_sel2"]) == 3 and int(spells["cont_sel"]) == 0 and int(spells["cont_main"]) == 0
    assert bar_of(spells["cont_bar"]) == bar_of(spells["cont_bar2"]) == expected_bar(48, 60)


def test_the_spells_run_has_no_lag_frame_and_the_hud_cost_is_recorded(spells):
    assert int(spells["lag"]) == 0 and int(spells["viol"]) == 0
    passes = [(c[-1], int(c.split("@")[0][:-1])) for c in (x.split("@")[0] for x in spells["hud_costs"].split(","))]
    whole = sorted(v for k, v in passes if k == "W")
    part = sorted(v for k, v in passes if k == "P")
    print(f"\nhud_update passes that queued the Mana bar (the HUD row is 800 cycles): partial redraws {part}, whole bar {whole}")
    assert part and max(part) <= 700 and whole and max(whole) <= 950


# ------------------------------------------------------------------------------------------------ R56.5: the regeneration
def test_the_mana_regenerates_one_every_regen_frames_in_gameplay_only(regen):
    rows = [tuple(int(v) for v in r.split(",")) for r in regen["trace"].split(";")]       # fl_phase, fd_phase, tf_mode, paused, mana
    start = int(regen["gameplay_start_frame"])
    assert all(r[4] == 0 for r in rows[:start]), "no regeneration on the title or in the fade of a New Game"
    gameplay = lambda r: r[0] == 0 and r[1] == 0 and r[2] == 0 and r[3] == 0               # noqa: E731
    ups = [i for i in range(1, len(rows)) if rows[i][4] == rows[i - 1][4] + 1]
    pokes = {i for i in range(1, len(rows)) if abs(rows[i][4] - rows[i - 1][4]) > 1}
    assert len(ups) >= 10 and not any(not gameplay(rows[i]) for i in ups), "every +1 is a gameplay frame"
    paused = [i for i, r in enumerate(rows) if r[3] == 1]
    assert len(paused) >= 60 and len({rows[i][4] for i in paused}) == 1, "the Mana holds while paused"
    transition = [i for i, r in enumerate(rows) if r[2] != 0]
    assert len(transition) >= 20 and len({rows[i][4] for i in transition}) == 1, "the Mana holds in a Room_Transition"
    # between two increments without a poke or a pause in between: exactly 30 frames
    run_gaps = [b - a for a, b in zip(ups, ups[1:]) if not any(a < p <= b for p in pokes) and not any(rows[k][3] for k in range(a, b))]
    assert len(run_gaps) >= 8 and set(run_gaps) == {30}, run_gaps


def test_the_regeneration_stops_at_the_maximum(regen):
    assert int(regen["cap_poke"]) == 48 and int(regen["cap_mana"]) == 50
    rows = [tuple(int(v) for v in r.split(",")) for r in regen["trace"].split(";")]
    assert max(r[4] for r in rows) <= 50 and int(regen["viol"]) == 0


def test_the_walk_took_a_room_transition(regen):
    assert int(regen["walk_room"]) == 2 and int(regen["lag"]) == 0


def test_a_game_with_mana_and_no_mana_bar_draws_no_bar_and_keeps_the_rules(tmp_path_factory):
    built = build(tmp_path_factory, "mana_nobar", no_bar=True)
    steps = [0, 1, 1, 2, 0, 1, 4, 3, 0, 1, 0, 0, 1, 0, 1, 2, 3, 4, 0, 1]
    r = run(built, "property", 12000, steps)
    assert [tuple(int(v) for v in s.split(",")) for s in r["prop"].split(";")] == model(steps)
    assert FULL not in bar_of(r["prop_bar"]) and EMPTY not in bar_of(r["prop_bar"]) and int(r["lag"]) == 0 and int(r["viol"]) == 0


# ------------------------------------------------------------------------------------------------ R56.9: the invariant
def model(steps):
    mana, mx, sel, out = 30, 50, 0, []
    model.refusals = 0
    for k in steps:
        if k == 0:
            sel = (sel + 1) % 4
        elif k == 1:
            if sel and COST[sel] > mana:
                sel = 0
                model.refusals += 1
            else:
                mana -= COST[sel]
        elif k == 2:
            mana = min(mana + 20, mx)
        elif k == 3:
            mana = mx
        else:
            mx = min(mx + 10, 255)
        out.append((mana, mx, sel))
    return out


def test_property_the_mana_stays_between_0_and_its_maximum_over_random_sequences(spells_build):
    rnd = random.Random(56)
    steps = [rnd.choices([0, 1, 2, 3, 4], [30, 40, 10, 8, 12])[0] for _ in range(300)]
    r = run(spells_build, "property", 40000, steps)
    got = [tuple(int(v) for v in s.split(",")) for s in r["prop"].split(";")]
    assert got == model(steps) and model.refusals >= 5, model.refusals
    assert int(r["viol"]) == 0 and int(r["max_top"]) == 255 and int(r["mana_top"]) <= 255
    assert any(m < 20 for m, _x, _s in got) and max(x for _m, x, _s in got) == 255, "the run reaches low Mana and the cap of the maximum"
    assert bar_of(r["prop_bar"]) == expected_bar(got[-1][0], got[-1][1])

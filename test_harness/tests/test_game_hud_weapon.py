"""Task 15 part B3: a weapon change in the slice game ROM (`nesbuild build games/dust_and_iron --game`) with 4 Enemies on screen. The measurement of task 15 part A (15-measurements.md section 4) found
one hud_update pass of 835 cycles (and 815 and 851 in the same family) against the 800 of the HUD row of design 3.4: the look-up of the selected Special_Item (hud_sel_lookup) and a ring entry (the meter or
the icon) were in one pass. Now (hud_a.s, `-D GAME` only) a pass that does the look-up queues nothing more: the meter, then the icon, follow on the next passes. One emulator run
(lua/game_hud_weapon.lua) changes wpn_sel and the Temporary_Weapon in 11 steps, with 4 Enemies poked into the pool, and records the cycles of every hud_update call (the NMIs inside it taken out, the rts
included), the nametable tiles of the weapon icon and of the Weapon_Meter after every frame, and whether the Player was hurt (a Health redraw would add a pass). Checks: every pass is at most 800; the
tiles are the right ones for the icon (hud.yaml weapon_icons) and the meter (Item_Ammo, uses, blank) when the change is done; the change is done within 3 passes (the look-up pass, the meter, the icon).
The Boss bar (1,249) and the item icon grant (1,239) are recorded in 15-measurements.md section 4 and are not changed. Long tests: none (about 2 minutes with the build)."""
from __future__ import annotations
import re
import pytest
import yaml
from pathlib import Path
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "dust_and_iron"
emulator = pytest.mark.emulator
ROW = 800                                   # design 3.4, the HUD row
TMP_ROW = 2
# scenario -> (wpn_sel after it, a Temporary_Weapon held, the Special_Item's name or None, meter tiles); the meter of Item_Ammo 3 is the digit 3 and a blank, uses 20 is "20", blank is two blanks
DIGIT0 = 62
STEPS = {
    "quiet": (0, False, None, (0, 0)),
    "change": (1, False, "dynamite_blast", (DIGIT0 + 3, 0)),
    "back": (0, False, None, (0, 0)),
    "again": (2, False, "lasso", (0, 0)),
    "home": (0, False, None, (0, 0)),
    "tmp_on": (0, True, None, (DIGIT0 + 2, DIGIT0)),
    "tmp_change": (1, True, "dynamite_blast", (DIGIT0 + 3, 0)),
    "tmp_back": (0, True, None, (DIGIT0 + 2, DIGIT0)),
    "tmp_lasso": (2, True, "lasso", (0, 0)),
    "tmp_off": (0, False, None, (0, 0)),
}
def icon_tile(sel_name, tmp):
    conf = yaml.safe_load((PROJECT / "config" / "hud.yaml").read_text())["weapon_icons"]
    icons = {i["weapon"]: i["tile"] for i in conf}
    if sel_name:
        return icons[sel_name]
    if tmp:
        return icons[sorted(w["name"] for w in yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())["temporary_weapons"])[TMP_ROW]]
    return icons["pocketknife"]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_hud_weapon")
    assert build_project(PROJECT, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    lbl = {m.group(2): int(m.group(1), 16) for m in (re.match(r"^al ([0-9A-F]{6}) \.(\S+)$", ln) for ln in (out / "dust_and_iron-game.lbl").read_text().splitlines()) if m}
    pre = f"HU_ENTRY = {lbl['_hud_update']}\nHU_END = {lbl['_hud_update_end']}\nHU_BANK = 8\nTMP_ROW = {TMP_ROW}\n"       # hud_update is in code bank 8 of the game ROM (GAME_CODE_BANKS)
    r = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), pre + (HARNESS_DIR / "lua" / "game_hud_weapon.lua").read_text(), save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert r.exit_code == 0 and not r.failed, (r.failed, r.output[-1500:])
    return r.info
def ints(s):
    return [int(v) for v in s.split(",")]
@emulator
def test_no_pass_of_a_weapon_change_is_over_the_hud_row(run):
    worst = {}
    for name in STEPS:
        costs = ints(run[f"c_{name}"])
        assert len(costs) == 8, (name, costs)                         # one hud_update call a frame, every frame measured
        worst[name] = max(costs)
        assert max(costs) <= ROW, (name, costs)
    assert int(run["hurt"]) == 0, run["hurt"]                         # no Health redraw in these windows
    # the cost of the change: the passes of the old code (835, 815, 851) are 3 passes now, each at most 700
    assert max(worst[n] for n in ("change", "again", "tmp_change", "tmp_lasso")) <= 700, worst
@emulator
def test_the_hud_shows_the_right_tiles_when_the_change_is_done(run):
    for name, (sel, tmp, special, meter) in STEPS.items():
        first = icon_tile(special, tmp)
        want = (first, first + 1, first + 16, first + 17) + meter
        frames = [tuple(ints(f)) for f in run[f"f_{name}"].split(";")]
        assert frames[-1] == want, (name, frames[-1], want)
        assert ints(run[f"t_{name}"]) == list(want), name
        w = ints(run[f"w_{name}"])
        assert w[0] == sel and w[-1] == 4, (name, w)                  # the selection, and 4 Enemies in the pool
        done = next(i for i, f in enumerate(frames) if f == want)       # the first frame (0-based) of a snapshot that is right; the ring is flushed in the NMI after the pass
        if frames[0] != want:
            assert done <= 3, (name, done, frames)                    # look-up pass, meter pass, icon pass, then the NMI flush: the 4th snapshot at the latest
        assert all(f == want for f in frames[done:]), (name, frames)  # and it stays
@emulator
def test_a_look_up_pass_queues_nothing_and_the_meter_or_icon_follow(run):
    for name in ("change", "again", "tmp_change", "tmp_lasso"):
        costs, units = ints(run[f"c_{name}"]), ints(run[f"u_{name}"])
        assert units[0] == 40, (name, units)                          # the look-up pass zeroes the budget: hud_units reads the whole 40, nothing was queued
        assert units[1] in (8, 16) and units[1] < 40, (name, units)   # the next pass is one ring entry (the meter, 8 units) or the icon (2 rows, 16)
        assert all(u == 0 for u in units[3:]), (name, units)          # the change ends within 3 passes
        assert costs[0] < costs[1] + 100, (name, costs)               # a look-up pass is the cheap one

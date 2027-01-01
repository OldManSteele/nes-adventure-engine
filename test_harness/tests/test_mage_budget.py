"""Task 28.10 part B2: the CPU and PPU budgets of the --game ROM of games/mage_budget (every task-28 feature in one ROM) along the scripted worst-case routes of test_harness/measure_mage_budget.py (lua/mage_budget.lua):
`field` (Horizontal, Patrol + Sine_Flyer, the Player walks the width back and forth, jumps, hovers, fires the eight spells, Mana changes and refills, the maximum changes so the whole mana_bar is redrawn), `climb` (Vertical,
the Player is moved up and down by writing ph_y, the engine has no ladder), `cellar` (unlit Horizontal) and `desk` (a Desk menu opened, cancelled, SAVE, TELEPORT, between two Studies). At least 7,000 loaded frames in each
of the three Room kinds. The starting budgets are asserted as they are (task 28.10 part B): spare of the worst frame at least 1,500, worst NMI at most 6,600, generic PPU buffer units at an NMI at most 40, no lag frame but
the first frame of the boot (test_studies.py does the same). A budget that is not met fails here; it is not loosened.
Long tests (user's full run): the four module fixtures take about 50 s each for the three Room kinds and about 20 s for the Desk run, plus a build each: about 4 minutes in all."""
from __future__ import annotations
import sys
from pathlib import Path
import pytest
HARNESS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS_DIR))
import measure_mage_budget as tool          # noqa: E402
pytestmark = pytest.mark.emulator
SPARE_MIN, NMI_MAX, UNITS_MAX, LOADED_MIN = 1500, 6600, 40, 7000
def report(name, f):
    out = sys.__stdout__
    print(f"\n[{name}] " + ", ".join(f"{k}={v}" for k, v in f.items() if not k.startswith("r_") and k not in ("worst", "trace")), file=out, flush=True)
    print(f"[{name}] worst frame: {f['worst']}", file=out, flush=True)
    print(f"[{name}] routines (worst call, mean, calls, worst pass sum): " + "; ".join(f"{k[2:]}={v}" for k, v in f.items() if k.startswith("r_") and v[2] > 0), file=out, flush=True)
def run_mode(mode, rounds=3):
    info = tool.run(mode, rounds=rounds)
    assert info["_exit"] == 0 and not info["_failed"], (info["_failed"], info["_output"])
    f = tool.figures(info)
    report(mode, f)
    return f
@pytest.fixture(scope="module")
def field():
    return run_mode("field")
@pytest.fixture(scope="module")
def climb():
    return run_mode("climb")
@pytest.fixture(scope="module")
def cellar():
    return run_mode("cellar")
@pytest.fixture(scope="module")
def desk():
    return run_mode("desk", rounds=4)            # task 31.8: the popup opens faster (26 to 6 draw frames for 1 line), so 3 rounds gave 2,754 loaded frames; 4 rounds keep the floor of 3,000
def boot_lag_only(f):
    """No lag frame at all, the boot included (2026-12: the boot load hands over with one wait_frame; before, the first frame of the boot lagged), and no pass over budget."""
    return f["lag"] == 0 and f["over"] == 0
@pytest.mark.parametrize("name", ["field", "climb", "cellar"])
def test_the_worst_case_walks_have_no_lag_frame_and_stay_in_the_budgets(name, request):
    f = request.getfixturevalue(name)
    assert f["loaded"] >= LOADED_MIN, f["loaded"]
    assert boot_lag_only(f), (f["lag"], f["lagf"], f["over"])
    assert f["spare"] >= SPARE_MIN, (f["spare"], f["worst"])
    assert f["nmi"] <= NMI_MAX, f["nmi"]
    assert f["units_max"] <= UNITS_MAX and f["units_stream"] <= UNITS_MAX, (f["units_max"], f["units_stream"])
@pytest.mark.parametrize("name", ["field", "climb", "cellar"])
def test_the_routes_cast_change_mana_and_redraw_the_whole_mana_bar(name, request):
    f = request.getfixturevalue(name)
    assert " casts " in f["route"] and int(f["route"].split(" casts ")[1].split()[0]) > 100, f["route"]
    assert f["whole_n"] >= 8, f["whole_n"]                             # the first draw, and the maximum changed every 700 frames
    assert f["whole_lag"] == 0 and f["whole_spare"] >= SPARE_MIN, (f["whole_lag"], f["whole_spare"], f["wlist"])
def test_the_scrolling_walks_queue_generic_entries_while_the_stream_is_pending(field, climb):
    assert field["units_n"] > 100 and climb["units_n"] > 100, (field["units_n"], climb["units_n"])      # NMIs with a column / a row in flight
def test_levitate_hover_was_exercised_in_the_horizontal_runs(field, cellar):
    assert field["phys_hover"] > 0 and cellar["phys_hover"] > 0
def test_the_desk_menu_save_and_teleport_run_has_no_lag_frame_and_stays_in_the_budgets(desk):
    assert desk["loaded"] >= 3000, desk["loaded"]
    assert boot_lag_only(desk), (desk["lag"], desk["lagf"], desk["over"])
    assert desk["spare"] >= SPARE_MIN and desk["nmi"] <= NMI_MAX and desk["units_stream"] <= UNITS_MAX, (desk["spare"], desk["nmi"], desk["units_stream"])
    assert desk["units_max"] <= 80, desk["units_max"]                   # a menu redraw has no column beside it: the whole 80-unit flush budget (PPU_FLUSH_BUDGET)
    rooms = desk["route"].split(" rooms ")[1].split(",")
    assert len(rooms) >= 10, rooms                                     # study_a and study_b by Transition_Scroll and by TELEPORT, several times
def test_two_runs_give_equal_figures():
    a = tool.figures(tool.run("field", frames=1500))
    b = tool.figures(tool.run("field", frames=1500))
    assert a == b

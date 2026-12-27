"""Task 28.10 part B2, a MEASUREMENT tool (test_mage_budget.py asserts the budgets): cycles of the --game ROM of games/mage_budget (Mana, eight spells, mana_bar, levitate, the unlit Room, Studies with Desks, a Horizontal
and a Vertical scrolling Room each with a Patrol and a Sine_Flyer) along a scripted route (lua/mage_budget.lua, appended to lua/measure_slice_probe.lua).
Modes: field (Horizontal, the Player walks the width back and forth, jumps, hovers, fires, changes spell), climb (Vertical, up and down the ladder), cellar (unlit Horizontal), desk (the Desk menu, SAVE and TELEPORT).
Figures as in task 28.5: frame = NMI release to frame_end (NMIs included); spare = 29,780 less the worst frame; main = the most cycles of the main loop alone (NMIs taken out).
Usage from the repository root:  .venv/bin/python test_harness/measure_mage_budget.py [--mode field|climb|cellar|desk|all] [--frames 7100] [--rounds 3]"""
import argparse
import io
import re
import shutil
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
import lag_dust_scroll as lds                          # noqa: E402
import measure_slice_walk as msw                       # noqa: E402
from harness import load_symbols, run_rom              # noqa: E402
from nesbuild.build import build_project               # noqa: E402
PROJECT = REPO / "games" / "mage_budget"
LIMIT = 29780
START = {"field": ("field", 24, 152), "cellar": ("cellar", 24, 152), "climb": ("climb", 48, 584), "desk": ("study_a", 24, 152)}
RANGE = {"field": (64, 960), "cellar": (64, 960), "climb": (0, 0), "desk": (0, 0)}
EXTRA = ["ph_lev_hover"]
def project_copy(root: Path, mode: str) -> Path:
    dst = root / "mage_budget"
    shutil.copytree(PROJECT, dst)
    room, x, y = START[mode]
    sp = dst / "config" / "starting_state.yaml"
    text = sp.read_text()
    text = re.sub(r"^room: .*$", f"room: {room}", text, flags=re.M)
    text = re.sub(r"^entry_x: .*$", f"entry_x: {x}", text, flags=re.M)
    text = re.sub(r"^entry_y: .*$", f"entry_y: {y}", text, flags=re.M)
    sp.write_text(text)
    return dst
def build(root: Path, mode: str) -> Path:
    dst = project_copy(root, mode)
    err = io.StringIO()
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
    return root / "build" / "mage_budget-game"
def constants(built: Path) -> dict:
    return {k: int(v) for k, v in re.findall(r"#define (\w+)\s+(-?\d+)", (built / "generated" / "config_generated.h").read_text())}
def run(mode: str, frames: int = 7100, rounds: int = 3, timeout_s: int = 290, trace_every: int = 100) -> dict:
    """Builds a copy that starts in the Room of `mode`, runs the route and returns the raw info keys of the run."""
    root = Path(tempfile.mkdtemp(prefix="mbud"))
    built = build(root, mode)
    gid = "mage_budget"
    ranges, labels = lds.make_labels(built, gid)
    routs = msw.resolve(built, gid, ranges, labels, msw.NAMES + EXTRA)
    c = constants(built)
    lo, hi = RANGE[mode]
    pre = "ROUTINES = {" + ",".join(f"{{'{n}', {ad}, {b}}}" for n, ad, b in routs) + "}\n"
    pre += (f"MODE = '{mode}'\nFRAMES = {frames}\nROUNDS = {rounds}\nLO_X = {lo}\nHI_X = {hi}\nMAX_FRAMES = {frames * 3 + 9000 if mode != 'desk' else 60000}\nTEXT_FIRST = {c['STUDY_TEXT_FIRST']}\n"
            f"TRACE_EVERY = {trace_every}\nMANA_W = 10\nMANA_LO = {3 * 32 + 16}\n")
    probe = (HARNESS_DIR / "lua" / "measure_slice_probe.lua").read_text()
    script = pre + probe + (HARNESS_DIR / "lua" / "mage_budget.lua").read_text()
    res = run_rom(built / f"{gid}-game.nes", load_symbols(built / f"{gid}-game.lbl"), script, save_ram=bytes(8192), timeout_s=timeout_s, allow_lag=True)
    out = dict(res.info)
    out["_exit"], out["_failed"], out["_output"] = res.exit_code, res.failed, res.output[-1500:]
    out["_routines"] = [r[0] for r in routs]
    shutil.rmtree(root, ignore_errors=True)
    return out
def figures(info: dict) -> dict:
    """The numbers of one run as ints."""
    passes, loads = int(info["passes"]), int(info["loads"])
    whole = info["whole"].split(",", 6)
    f = {"passes": passes, "loads": loads, "loaded": passes - loads - 3, "lag": int(info["lag"]), "over": int(info["over"]), "lagf": info.get("lagf", ""),
         "frame": int(info["frame"]), "spare": LIMIT - int(info["frame"]), "main": int(info["main"]), "nmi": int(info["nmi"]), "nmi_mean": int(info["nmi_mean"]),
         "units_max": int(info["units_max"]), "units_stream": int(info["units_stream"]), "units_n": int(info["units_n"]),
         "hud_max": int(info["hud_max"]), "hud_max_spare": int(info["hud_max_spare"]), "hud_max_pass": int(info["hud_max_pass"]), "hud_nowhole": int(info["hud_nowhole"]), "whole_n": int(whole[0]), "whole_min": int(whole[1]), "whole_max": int(whole[2]),
         "whole_frame": int(whole[3]), "whole_spare": int(whole[4]), "whole_lag": int(whole[5]), "whole_at": whole[6],
         "wlist": info["wlist"], "units_max_pass": int(info["units_max_pass"]), "route": info["route"], "trace": info["ptrace"], "phys_hover": int(info["phys_hover"]), "phys_other": int(info["phys_other"]), "worst": info["worst"]}
    for n in info["_routines"]:
        v = info.get("pmax_" + n)
        if v:
            mx, mean, calls, ps = v.split(",")
            f["r_" + n] = (int(mx), int(mean), int(calls), int(ps))
    return f
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="all")
    ap.add_argument("--frames", type=int, default=7100)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--trace", type=int, default=100, help="frames between the position samples of the `trace` line")
    a = ap.parse_args()
    modes = ["field", "climb", "cellar", "desk"] if a.mode == "all" else [a.mode]
    for m in modes:
        info = run(m, a.frames, a.rounds, trace_every=a.trace)
        print("==", m, "exit", info["_exit"], "failed", info["_failed"])
        if "passes" not in info:
            print(info["_output"])
            continue
        f = figures(info)
        for k, v in f.items():
            if not k.startswith("r_"):
                print(f"{k:14}{v}")
        for k, v in f.items():
            if k.startswith("r_"):
                print(f"{k[2:]:20} worst {v[0]:6} mean {v[1]:6} calls {v[2]:6} worst pass sum {v[3]:6}")
if __name__ == "__main__":
    main()

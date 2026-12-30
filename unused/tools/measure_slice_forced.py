"""Task 15 part A, a MEASUREMENT tool (not a test): forced worst cases of the HUD and the controller read in the slice game ROM (`nesbuild build games/dust_and_iron --game`), lua/measure_slice_forced.lua.
Usage from the repository root:  .venv/bin/python test_harness/measure_slice_forced.py [--room street]
Prints the scenarios of the Lua file with hud_update worst call, pad_read_stable worst call and the worst main-loop frame of each window (50 frames)."""
import argparse
import io
import shutil
import sys
import tempfile
from pathlib import Path
import yaml
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
import lag_dust_scroll as lds                          # noqa: E402
import measure_slice_walk as msw                       # noqa: E402
from harness import load_symbols, run_rom              # noqa: E402
from nesbuild.build import build_project               # noqa: E402
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--room", default="street")
    ap.add_argument("--x", type=int, default=24)
    ap.add_argument("--y", type=int, default=144)
    a = ap.parse_args()
    project = REPO / "games" / "dust_and_iron"
    root = Path(tempfile.mkdtemp(prefix="msf"))
    dst = root / "dust_and_iron"
    shutil.copytree(project, dst)
    (dst / "config" / "starting_state.yaml").write_text(f"room: {a.room}\nentry_x: {a.x}\nentry_y: {a.y}\nmax_health: 20\nmain_weapon: pocketknife\n")
    err = io.StringIO()
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
    built = root / "build" / "dust_and_iron-game"
    gid = "dust_and_iron"
    ranges, labels = lds.make_labels(built, gid)
    routs = msw.resolve(built, gid, ranges, labels, ["hud_update", "pad_read_stable", "combat_frame"])
    temps = sorted(w["name"] for w in yaml.safe_load((project / "config" / "weapons.yaml").read_text()).get("temporary_weapons", []))
    pre = "ROUTINES = {" + ",".join(f"{{'{n}', {ad}, {b}}}" for n, ad, b in routs) + "}\n" + f"TMP_ROW = {temps.index('rapid_fire')}\n"
    script = pre + (HARNESS_DIR / "lua" / "measure_slice_probe.lua").read_text() + (HARNESS_DIR / "lua" / "measure_slice_forced.lua").read_text()
    res = run_rom(built / f"{gid}-game.nes", load_symbols(built / f"{gid}-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    print("exit", res.exit_code, "failed", res.failed, res.info.get("stuck"))
    print(f"{'scenario':26}{'hud_update':>12}{'pad_read':>10}{'frame':>8}")
    for k, v in res.info.items():
        if k.startswith("w_"):
            h, p, f, c = v.split(",")
            print(f"{k[2:]:26}{h:>12}{p:>10}{f:>8}{c:>8}")
if __name__ == "__main__":
    main()

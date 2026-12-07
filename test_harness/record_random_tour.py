"""Makes test_harness/recordings/tour_rN.txt (task 9, part B): builds the random tour games/tour_rN, plans the route with test_harness/random_tour_plan.py (every Doorway, every Door and
the Area join in both directions, from Room 0 back to Room 0), runs the driver test_harness/lua/random_tour_record.lua (a closed loop that plays the route with controller input only)
and writes the controller byte of every frame, with `# mark: name` lines. Run it from the repository root:
    .venv/bin/python test_harness/record_random_tour.py N [--out FILE]        (N = 1, 2 or 3)
If a leg cannot be walked the route stops there; the recording then ends at that point, the reason is printed and written to the header, and the exit code is 2.
The recording is then fixed; test_random_tour_session.py replays it open loop. Run this again only when the tour's Rooms or the physics change."""
import argparse
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom          # noqa: E402
from nesbuild.build import build_project           # noqa: E402
from random_tour_plan import Tour, lua_plan        # noqa: E402
from record_tour import line                       # noqa: E402
MAX_LEG = 2400
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int, choices=(1, 2, 3))
    ap.add_argument("--out")
    args = ap.parse_args()
    name = f"tour_r{args.n}"
    out_file = Path(args.out) if args.out else HARNESS_DIR / "recordings" / f"{name}.txt"
    project = REPO / "games" / name
    legs = Tour(project).route()
    with tempfile.TemporaryDirectory() as tmp:
        assert build_project(project, Path(tmp) / "build", tour=True) == 0
        out = Path(tmp) / "build" / f"{name}-tour"
        lua = f"MAX_LEG = {MAX_LEG}\n" + lua_plan(legs) + (HARNESS_DIR / "lua" / "random_tour_record.lua").read_text()
        result = run_rom(out / f"{name}-tour.nes", load_symbols(out / f"{name}-tour.lbl"), lua, timeout_s=280, allow_lag=True)
    if result.exit_code != 0 or result.failed:
        print("FAILED", result.failed, result.output[-1500:])
        return 1
    n = int(result.info["frames"])
    pads = "".join(result.info[f"pads{k}"] for k in range((n - 1) // 200 + 1))
    bytes_ = [int(pads[2 * i:2 * i + 2], 16) for i in range(n)]
    marks = {}
    for item in result.info["marks"].split(";"):
        mname, count = item.split(":")
        marks.setdefault(int(count), []).append(mname)
    failed = result.info.get("failed", "")
    trans = [t.split(":") for t in result.info["trans"].split(";") if t]
    header = [f"# Random tour {args.n} (games/{name}, ROM build/{name}-tour): the walk of every Doorway, every Door and the Area join in both directions, Room 0 to Room 0.",
              "# Made by test_harness/record_random_tour.py (a driver that plays the route with controller input only; no position was ever written to the ROM) and replayed by",
              "# test_harness/tests/test_random_tour_session.py. One line per frame; `# mark: name` names the frame count before it (tNN_room_exit = the frame that ends the transition of leg NN).",
              f"# Legs walked: {len(trans)} of {len(legs)}." + (f" STOPPED: {failed}" if failed else " Every leg passed.")]
    text = header[:]
    for i, b in enumerate(bytes_):
        for m in marks.get(i, []):
            text.append(f"# mark: {m}")
        text.append(line(b))
    for m in marks.get(n, []):
        text.append(f"# mark: {m}")
    out_file.write_text("\n".join(text) + "\n")
    print("wrote", out_file, n, "frames;", len(trans), "of", len(legs), "legs;", "failed:" if failed else "ok", failed)
    print("trans", result.info["trans"])
    if failed:
        print("trace (x,y,state,vy,pad; last frames):", result.info.get("trace", ""))
    return 2 if failed else 0
if __name__ == "__main__":
    sys.exit(main())

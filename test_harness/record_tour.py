"""Makes test_harness/recordings/tour.txt (task 9.6, part 4): builds the tour ROM, runs the driver test_harness/lua/tour_record.lua (a closed loop that plays the route with
controller input only) and writes the controller byte of every frame, with `# mark: name` lines. Run it from the repository root:
    .venv/bin/python test_harness/record_tour.py [--out FILE]
The recording is then fixed; test_tour_session.py replays it open loop. Run this again only when the tour's Rooms or the physics change."""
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

NAMES = [("A", 0x80), ("B", 0x40), ("Select", 0x20), ("Start", 0x10), ("Up", 0x08), ("Down", 0x04), ("Left", 0x02), ("Right", 0x01)]
HEADER = """# Task 9.6, part 4: the recorded session of the tour (build/tour-tour ROM). One line per frame; `# mark: name` lines name the frame count before them, so the state at the
# end of the frame of the line before a mark is the state at the mark. It was made by test_harness/record_tour.py (a driver that plays the route with controller input only; no
# position was ever written to the ROM) and is replayed by test_harness/tests/test_tour_session.py. The route: Room 0 to the hub, death on the hub spikes and SELECT, the hub's
# four planks, the climb by Full_Jumps, the Area change into the Canyon, death on the arrival spikes and SELECT, the corridor, the Door in and out, back to the arrival Room,
# down the climb by drop-throughs, the hub, and Room 0.
"""


def line(b: int) -> str:
    return "+".join(n for n, bit in sorted(NAMES, key=lambda t: -t[1] if t[0] in ("Up", "Down", "Left", "Right") else 0) if b & bit) or "-"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HARNESS_DIR / "recordings" / "tour.txt"))
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        assert build_project(REPO / "games" / "tour", Path(tmp) / "build", tour=True) == 0
        out = Path(tmp) / "build" / "tour-tour"
        result = run_rom(out / "tour-tour.nes", load_symbols(out / "tour-tour.lbl"), (HARNESS_DIR / "lua" / "tour_record.lua").read_text(), timeout_s=270, allow_lag=True)
    if result.exit_code != 0 or result.failed:
        print("FAILED", result.failed, result.output[-1500:])
        return 1
    n = int(result.info["frames"])
    pads = "".join(result.info[f"pads{k}"] for k in range((n - 1) // 200 + 1))
    bytes_ = [int(pads[2 * i:2 * i + 2], 16) for i in range(n)]
    marks = {}
    for item in result.info["marks"].split(";"):
        name, count = item.split(":")
        marks.setdefault(int(count), []).append(name)
    text = [HEADER.rstrip("\n")]
    for i, b in enumerate(bytes_):
        for name in marks.get(i, []):
            text.append(f"# mark: {name}")
        text.append(line(b))
    for name in marks.get(n, []):
        text.append(f"# mark: {name}")
    Path(args.out).write_text("\n".join(text) + "\n")
    print("wrote", args.out, n, "frames; marks:", result.info["marks"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

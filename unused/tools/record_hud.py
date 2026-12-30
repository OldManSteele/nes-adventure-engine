"""Makes test_harness/recordings/hud.txt (task 13.1 part G): builds the --hud ROM of games/hud_demo, runs the driver test_harness/lua/hud_record.lua (a closed loop that plays the session with
controller input only) and writes the controller byte of every frame, with `# mark: name` lines. Run it from the repository root:
    .venv/bin/python test_harness/record_hud.py [--out FILE]
The recording is then fixed; test_hud_session.py replays it open loop. Re-recorded in task 13A.12 part C2 (the redesigned HUD; layout 1 is gone).
Run this again only when the demo's Rooms, the test controls or the physics change."""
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
from record_tour import line                       # noqa: E402
HEADER = """# Task 13.1 part G, re-recorded in task 13A.12 part C2: the recorded session of the --hud ROM (games/hud_demo). One line per frame; `# mark: name` lines name the frame count before them, so the state at the end of
# the frame of the line before a mark is the state at the mark. It was made by test_harness/record_hud.py (a driver, test_harness/lua/hud_record.lua, that plays the session with controller input
# only; no value was ever written to the ROM) and is replayed by test_harness/tests/test_hud_session.py. The session: damage and heal (START steps the test action, B does it), the timed and the
# use-limited Temporary_Weapon, the three Abilities (the test controls grant ids 3, 4 and 9; none has an icon now, the key item icon is not reachable by controller input), a Special_Item with Item_Ammo and one without, SELECT through them, fires down to the Ammo_Warning and to the flash threshold, both
# the Door (Fade_Transition with the Area_Intro) in and out, the east Doorway (Transition_Scroll) to the annex and back, a death at 0 Health and the respawn.
"""
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HARNESS_DIR / "recordings" / "hud.txt"))
    ap.add_argument("--project", default=str(REPO / "games" / "hud_demo"))
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(args.project)
        assert build_project(project, Path(tmp) / "build", hud=True) == 0
        out = Path(tmp) / "build" / f"{project.name}-hud"
        result = run_rom(out / f"{project.name}-hud.nes", load_symbols(out / f"{project.name}-hud.lbl"), (HARNESS_DIR / "lua" / "hud_record.lua").read_text(), timeout_s=270, allow_lag=True)
    if result.exit_code != 0 or result.failed:
        print("FAILED", result.failed, result.info.get("dbg"))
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

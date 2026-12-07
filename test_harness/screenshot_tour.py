"""Save PNG screenshots of the tour's Door screens (build/screens/tour-corridor-door.png, tour-vault-door.png, tour-hub.png, tour-corridor.png, tour-canyon-intro.png): replays tests' recording tour.txt in headless Mesen and
takes a screenshot a few frames after the marks door_out (the corridor, at the Door) and door_in (the vault). Run: .venv/bin/python test_harness/screenshot_tour.py"""
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR)); sys.path.insert(0, str(REPO / "build_tool")); sys.path.insert(0, str(HARNESS_DIR / "tests"))
from harness import load_symbols, run_rom                     # noqa: E402
from nesbuild.build import build_project                      # noqa: E402
from test_tour_session import read_marks                      # noqa: E402
AFTER = 2
def main() -> None:
    frames, marks = read_marks()
    shots = {"tour-vault-door": marks["door_in"] + AFTER, "tour-corridor-door": marks["door_out"] + AFTER,
             "tour-hub": marks["to_hub_2"] + AFTER, "tour-corridor": marks["to_corridor"] + AFTER}
    with tempfile.TemporaryDirectory() as tmp:
        assert build_project(REPO / "games" / "tour", Path(tmp) / "build", tour=True) == 0
        out = Path(tmp) / "build" / "tour-tour"
        run_frames = max(shots.values()) + 3
        lua = "RUN_FRAMES = %d\nlocal shots = {%s}\n" % (run_frames, ",".join("[%d]='%s'" % (f, n) for n, f in shots.items()))
        lua += """local intro_done = false
on_frame(function(f)
  local name = shots[f]
  if not intro_done and rd8('fd_phase') == 2 and rd16('fd_t') == 60 then   -- the middle of the first Area_Intro (CANYON), as tour_session.lua reads it
    intro_done, name = true, 'tour-canyon-intro'
  end
  if name then
    local png = emu.takeScreenshot()
    local hex = {}
    for i = 1, #png do hex[i] = string.format('%02x', png:byte(i)) end
    info('shot_' .. name, table.concat(hex))
  end
  if f == RUN_FRAMES then      -- the run ends here, and the recording below is exactly this long (finish() fails on any other length)
    finish()
    return true
  end
end)
"""
        r = run_rom(out / "tour-tour.nes", load_symbols(out / "tour-tour.lbl"), lua, recording=(frames + [0, 0, 0])[:run_frames], timeout_s=270, allow_lag=True)
        assert r.exit_code == 0 and not r.failed and all(f"shot_{n}" in r.info for n in [*shots, "tour-canyon-intro"]), (r.exit_code, r.failed, r.output[-400:], list(r.info))
    dest = REPO / "build" / "screens"
    dest.mkdir(parents=True, exist_ok=True)
    for n in [*shots, "tour-canyon-intro"]:
        (dest / f"{n}.png").write_bytes(bytes.fromhex(r.info[f"shot_{n}"]))
        print(dest / f"{n}.png")
main()

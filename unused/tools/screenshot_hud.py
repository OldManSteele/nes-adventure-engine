"""Save PNG screenshots of the HUD in the emulator states of the recorded session (task 13.1 part G, changed in task 13A.12 part C2: layout 1 is gone, so one set): build/hud-shots/layout2/<name>.png (games/hud_demo).
The ROM replays test_harness/recordings/hud.txt in headless Mesen twice: the first run records the state of every frame (as test_hud_session.py), the frames of the shots are chosen from that state,
the second run takes the screenshots (emu.takeScreenshot, as screenshot_tour.py). The states: start (the Main_Weapon's icon, a blank meter), damage (Health 40 of 50), timed (the time-limited Temporary_Weapon,
its icon and 20 seconds), uses (the use-limited Temporary_Weapon, 10 uses), dynamite (the Special_Item with Item_Ammo selected), flash (the first frame of the Ammo_Warning flash in the highlight phase),
fade (the Door's Fade_Transition, 8 frames in). No message shot and no highlight shot: the redesigned HUD has neither.
Run: .venv/bin/python test_harness/screenshot_hud.py"""
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR)); sys.path.insert(0, str(REPO / "build_tool")); sys.path.insert(0, str(HARNESS_DIR / "tests"))
import yaml                                                   # noqa: E402
from harness import load_symbols, run_rom                     # noqa: E402
from harness.hud_model import layout_project                  # noqa: E402
from nesbuild.build import build_project                      # noqa: E402
import test_hud_session as hs                                 # noqa: E402
NAMES = ("start", "damage", "timed", "uses", "dynamite", "flash", "fade")
LUA = """on_frame(function(f)
  local name = shots[f]
  if name then
    local png = emu.takeScreenshot()
    local hex = {}
    for i = 1, #png do hex[i] = string.format('%02x', png:byte(i)) end
    info('shot_' .. name, table.concat(hex))
  end
  if f == RUN_FRAMES then
    finish()
    return true
  end
end)
"""
def shot_frames(a, marks, hud):
    """The frame of each shot, chosen from the state of the first replay `a` (a test_hud_session.Session)."""
    meter = hud["elements"]["weapon_meter"]
    flash = next(f for f in range(marks["sel_dynamite"], len(a.rows) + 1) if a.at(f)["pal1"] == meter["highlight_color"] and a.at(f)["fl"] > 0)
    fade = next(f for f in range(marks["at_door"], len(a.rows) + 1) if a.at(f)["tf"] == hs.FADEMODE) + 8
    return {"start": marks["boot"], "damage": marks["damage"], "timed": marks["pick_timed"], "uses": marks["pick_uses"], "dynamite": marks["sel_dynamite"], "flash": flash, "fade": fade}
def main() -> None:
    frames, marks = hs.read_marks()
    for layout, number in sorted(hs.LAYOUTS.items()):
        project = layout_project(number)
        hud = yaml.safe_load((project / "config" / "hud.yaml").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            assert build_project(project, Path(tmp) / "build", hud=True) == 0
            out = Path(tmp) / "build" / f"{project.name}-hud"
            rom, sym = out / f"{project.name}-hud.nes", load_symbols(out / f"{project.name}-hud.lbl")
            shots = shot_frames(hs.play(rom, sym), marks, hud)
            run_frames = max(shots.values()) + 3
            lua = "RUN_FRAMES = %d\nlocal shots = {%s}\n" % (run_frames, ",".join("[%d]='%s'" % (f, n) for n, f in shots.items())) + LUA
            r = run_rom(rom, sym, lua, recording=(frames + [0, 0, 0])[:run_frames], timeout_s=270, allow_lag=True)
            assert r.exit_code == 0 and not r.failed and all(f"shot_{n}" in r.info for n in NAMES), (r.exit_code, r.failed, list(r.info)[:5])
        dest = REPO / "build" / "hud-shots" / layout
        dest.mkdir(parents=True, exist_ok=True)
        for n in NAMES:
            (dest / f"{n}.png").write_bytes(bytes.fromhex(r.info[f"shot_{n}"]))
            print(dest / f"{n}.png", "frame", shots[n])
main()

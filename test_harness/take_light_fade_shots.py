"""Fade experiment, a TOOL (not a test): headless screenshots of games/light_demo (lights.fade on) in the Horizontal_Scrolling Room `start`, the Player's torch on, a fireball standing and while running right.
Writes PNGs to build/fade-shots/ (stand_torch.png, stand_NN.png, run_NN.png; NN = the frame of the flight) and, with --nofade, the same shots of the plain 3 x 3 Light (nofade_*.png) for comparison.
Usage from the repository root:  .venv/bin/python test_harness/take_light_fade_shots.py [--nofade]"""
import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom               # noqa: E402
from nesbuild.build import build_project               # noqa: E402
FRAMES_OF_THE_FLIGHT = (6, 10, 14, 18, 24)
OUT = REPO / "build" / "fade-shots"
def build(fade: bool) -> Path:
    root = Path(tempfile.mkdtemp(prefix="light_fade_shots_"))
    dst = root / "light_demo"
    shutil.copytree(REPO / "games" / "light_demo", dst)
    st = dst / "config" / "starting_state.yaml"
    text = st.read_text()
    for key, val in (("room", "start"), ("entry_x", "24"), ("entry_y", "152")):
        text = re.sub(rf"^{key}: .*$", f"{key}: {val}", text, flags=re.M)
    st.write_text(text)
    if not fade:
        g = dst / "config" / "game.yaml"
        g.write_text(g.read_text().replace(", fade: true", ""))
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "light_demo-game"
def shoot(built: Path, mode: str, prefix: str) -> None:
    shots = "SHOTS = {" + ", ".join(f"[{n}] = true" for n in FRAMES_OF_THE_FLIGHT) + "}\n"
    script = f"MODE = '{mode}'\nTORCH = 1\nEXTRA = {max(FRAMES_OF_THE_FLIGHT) + 2}\nPRE = 0\n" + shots + (HARNESS_DIR / "lua" / "light_fade_shots.lua").read_text()
    r = run_rom(built / "light_demo-game.nes", load_symbols(built / "light_demo-game.lbl"), script, save_ram=bytes(8192), timeout_s=120, allow_lag=True)
    assert r.exit_code == 0 and not r.failed, (r.failed, r.output[-800:])
    OUT.mkdir(parents=True, exist_ok=True)
    if mode == "stand":
        (OUT / f"{prefix}stand_torch.png").write_bytes(bytes.fromhex(r.info["png_torch"]))
    for n in FRAMES_OF_THE_FLIGHT:
        (OUT / f"{prefix}{'stand' if mode == 'stand' else 'run'}_{n:02d}.png").write_bytes(bytes.fromhex(r.info[f"png_{n}"]))
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nofade", action="store_true")
    a = ap.parse_args()
    for fade in ((True, False) if a.nofade else (True,)):
        built = build(fade)
        for mode in ("stand", "right"):
            shoot(built, mode, "" if fade else "nofade_")
    print("written to", OUT)
if __name__ == "__main__":
    main()

"""Task 28.5 part 2B-2, a MEASUREMENT tool (not a test): the worst-case frame of the Lights (R58.8). Builds a copy of games/light_worst (three Lights: the Player's spell and two fireballs of radius 2; Enemies; the Camera
scrolling a column in `start` or a row in `climb`) with `lights.max_bytes_per_frame` N (and optionally `max` / `--extra-config`), plays lua/light_worst.lua for --frames frames and prints the figures of the run:
lag frames (the harness's and the script's), the worst and the mean frame in cycles (frame_begin to the end of the frame, the NMI inside), the spare cycles of the worst frame, the queue use of the generic PPU buffer.
Usage from the repository root:  .venv/bin/python test_harness/measure_light_worst.py [--room start|climb] [--bytes 1] [--frames 2400]"""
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
NMI_INTERVAL = 29780
def baseline(dst: Path) -> None:
    """The same project with no Light code: no `lights` entry, no unlit Environment, no torch, no light_radius (the Enemies, the shots and the scrolling are as in the Light project)."""
    import json
    g = dst / "config" / "game.yaml"
    g.write_text(re.sub(r"^lights:.*\n", "", g.read_text(), flags=re.M))
    a = dst / "config" / "areas.yaml"
    a.write_text(re.sub(r"^environments:\n  - \{name: cellar, kind: unlit\}\n", "", a.read_text(), flags=re.M))
    for room in ("start", "hub", "climb"):
        p = dst / "maps" / f"{room}.json"
        d = json.loads(p.read_text())
        d["properties"] = [q for q in d["properties"] if q["name"] != "environment"]
        p.write_text(json.dumps(d))
    w = dst / "config" / "weapons.yaml"
    t = w.read_text()
    t = re.sub(r"  - name: torch\n(?:    .*\n)+", "", t)
    t = t.replace(", light_radius: 2", "")
    w.write_text(t)
    ab = dst / "config" / "abilities.yaml"
    ab.write_text("\n".join(l for l in ab.read_text().splitlines() if "Torch" not in l) + "\n")
    s = dst / "config" / "starting_state.yaml"
    s.write_text(s.read_text().replace("Pistol, Torch, Fireball", "Pistol, Fireball"))
def run_worst(room: str, bytes_per_frame: int, frames: int, project: Path | None = None, keep: Path | None = None, base: bool = False, pool: int | None = None, nolight: bool = False, probe: bool = False, parts: bool = False, noquiet: bool = False, fade: bool = False):
    """Build and run; returns (RunResult, build dir). `fade`: the fade experiment (lights.fade: the fireball's light_radius 1, the graded Light)."""
    root = keep or Path(tempfile.mkdtemp(prefix="light_worst_"))
    dst = root / "light_worst"
    shutil.copytree(project or REPO / "games" / "light_worst", dst)
    game = dst / "config" / "game.yaml"
    game.write_text(re.sub(r"^lights:.*$", f"lights: {{max: 3, max_bytes_per_frame: {bytes_per_frame}, player_radius: 1{', fade: true' if fade else ''}}}", game.read_text(), flags=re.M))
    if room == "start":
        (dst / "config" / "starting_state.yaml").write_text("room: start\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: short_blade\nabilities: [Pistol, Torch, Fireball]\n")
    if pool is not None:      # the generator writes max_active_enemies 2; --pool replaces it
        ph = dst / "config" / "physics.yaml"
        ph.write_text(re.sub(r"^max_active_enemies:.*$", f"max_active_enemies: {pool}", ph.read_text(), flags=re.M))
    if fade:
        w = dst / "config" / "weapons.yaml"
        w.write_text(w.read_text().replace("light_radius: 2", "light_radius: 1"))
    if base:
        baseline(dst)
    assert build_project(dst, root / "build", game=True) == 0
    built = root / "build" / "light_worst-game"
    pre = ""
    if probe or parts:           # the routines of the worst frame (measure_slice_walk.py's probe)
        import lag_dust_scroll as lds
        from measure_slice_walk import NAMES, resolve
        ranges, labels = lds.make_labels(built, "light_worst")
        routs = resolve(built, "light_worst", ranges, labels, NAMES + ["light_frame", "wpn_try_fire", "hud_update", "proj_frame", "eproj_frame"])
        pre = "ROUTINES = {" + ",".join(f"{{'{n}', {ad}, {b}}}" for n, ad, b in routs) + "}\n"
        pre += (HARNESS_DIR / "lua" / "measure_slice_probe.lua").read_text() if probe else "PARTS = true\n"
    script = pre + f"ROOM = '{room}'\nFRAMES = {frames}\nPOOL = {pool if pool is not None else 2}\n{"NOLIGHT = true" + chr(10) if nolight else ""}{"NOQUIET = true" + chr(10) if noquiet else ""}SEL_TORCH = {2 if base else 2}\nSEL_FIRE = {2 if base else 3}\n" + (HARNESS_DIR / "lua" / "light_worst.lua").read_text()
    result = run_rom(built / "light_worst-game.nes", load_symbols(built / "light_worst-game.lbl"), script, save_ram=bytes(8192), timeout_s=290, allow_lag=True)
    return result, built
def rows_of(info: dict) -> list[list]:
    """The per-frame rows of the window: n, d, lcost, nmi, lag, emits, en, pj, state, cam, slack, sp."""
    rows = []
    k = 0
    while f"rows_{k}" in info:
        for r in info[f"rows_{k}"].split(";"):
            rows.append([int(v) if v.lstrip('-').isdigit() else (v or None) for v in r.split(",")])
        k += 1
    return rows
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--room", default="start")
    ap.add_argument("--bytes", type=int, default=1)
    ap.add_argument("--frames", type=int, default=2400)
    ap.add_argument("--nolight", action="store_true", help="the control run: the same ROM and route with light_frame patched to an RTS (the Lights never move)")
    ap.add_argument("--probe", action="store_true", help="prepend the routine probe of measure_slice_walk.py: the breakdown of the worst frame")
    ap.add_argument("--parts", action="store_true", help="the cycles of each main-loop routine in every frame, in the rows (--rows)")
    ap.add_argument("--noquiet", action="store_true", help="the control run without the quiet frames of part 2B-2 (light_frame patched: every frame may build bytes)")
    ap.add_argument("--rows", default=None, help="write the per-frame rows of the window to this csv")
    ap.add_argument("--pool", type=int, default=None, help="max_active_enemies of physics.yaml")
    ap.add_argument("--fade", action="store_true", help="the fade experiment: lights.fade true and the fireball's light_radius 1")
    ap.add_argument("--baseline", action="store_true", help="the same project with no Light code (the cost of the load alone)")
    a = ap.parse_args()
    result, built = run_worst(a.room, a.bytes, a.frames, base=a.baseline, pool=a.pool, nolight=a.nolight, probe=a.probe, parts=a.parts, noquiet=a.noquiet, fade=a.fade)
    if result.exit_code or result.failed:
        print(result.failed, result.output[-1500:])
    i = result.info
    print(f"room {a.room}, max_bytes_per_frame {a.bytes}, baseline {a.baseline}, exit {result.exit_code}")
    for k in ("n_frames", "lag", "measure_lag_frames", "w_max", "w_mean", "w_over", "slack_min", "streamed", "moved", "quiet_frames", "quiet_emits", "loud_frames", "lcost_max", "lcost_mean", "three", "shots", "flights", "enemies_max", "proj_max", "deaths", "mana_min", "torch", "emits",
              "emit_hist", "q_max", "q_after", "q_hist", "room", "frame", "worst"):
        print(f"  {k} = {i.get(k)}")
    rows = rows_of(i)
    if a.rows:
        Path(a.rows).write_text("n,d,lcost,nmi,lag,emits,en,pj,state,cam,slack,sp,parts\n" + "\n".join(",".join(map(str, r)) for r in rows) + "\n")
    worst = int(i["w_max"])
    print(f"  spare cycles of the worst frame = {NMI_INTERVAL - worst}")
if __name__ == "__main__":
    main()

"""Task 14.2 part C2b finding, a MEASUREMENT tool (not a test): the cycles of the arrival pass of every Transition_Scroll of the slice game ROM (`nesbuild build games/dust_and_iron --game`).
Builds a copy that starts in --room at x 24, walks RIGHT (lua/dust_save.lua MODE 'walk', with lua/dust_arrival_probe.lua prepended) and prints every pass in which the Room changed, tf_mode fell to 0
or the frame was above 29,780 cycles, with the inclusive cycles of each routine measured.
Usage from the repository root:  .venv/bin/python test_harness/lag_dust_arrival.py [--room street] [--target 6] [--frames 900] [--drop NAME[,NAME]]  (--drop removes the named things from every map of the copy: an experiment)"""
import argparse
import io
import json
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
from harness import load_symbols, run_rom              # noqa: E402
from nesbuild.build import build_project               # noqa: E402
NAMES = ["transition_step", "room_enter_enemies", "item_room_unload", "spawn_room_enter", "spawn_frame", "boss_room_load", "item_room_load", "gate_room_open", "gate_update", "hook_fire",
         "physics_step", "camera_update", "enemy_frame", "oam_build", "hud_update", "item_frame", "env_frame", "triggers_test", "transition_frame", "enemy_pool_init", "spawn_room_load"]
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--room", default="street")
    ap.add_argument("--x", type=int, default=24)
    ap.add_argument("--y", type=int, default=144)
    ap.add_argument("--dir", type=int, default=1, help="WALK_DIR pad bits: 1 right, 2 left, 4 down, 8 up")
    ap.add_argument("--target", type=int, default=3)
    ap.add_argument("--frames", type=int, default=900)
    ap.add_argument("--drop", default="")
    a = ap.parse_args()
    project = REPO / "games" / "dust_and_iron"
    root = Path(tempfile.mkdtemp(prefix="lagarr"))
    dst = root / "dust_and_iron"
    shutil.copytree(project, dst)
    (dst / "config" / "starting_state.yaml").write_text(f"room: {a.room}\nentry_x: {a.x}\nentry_y: {a.y}\nmax_health: 20\nmain_weapon: pocketknife\n")
    drop = {d for d in a.drop.split(",") if d}
    if drop:
        for p in (dst / "maps").glob("*.json"):
            d = json.loads(p.read_text())
            for layer in d["layers"]:
                if layer.get("type") == "objectgroup":
                    layer["objects"] = [o for o in layer["objects"] if o.get("name") not in drop]
            p.write_text(json.dumps(d))
    err = io.StringIO()
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
    built = root / "build" / "dust_and_iron-game"
    gid = "dust_and_iron"
    ranges, labels = lds.make_labels(built, gid)
    lds.CTX = NAMES
    routs = lds.routines(built, gid, ranges, labels)
    from nesbuild import save
    from nesbuild.build import BuildContext, stage_load
    ctx = BuildContext(project=project.resolve(), out_dir=root / "ctx")
    stage_load(ctx)
    slot = save.layout_of(ctx.models, ctx.rooms).slot_size
    mains = [w["name"] for w in yaml.safe_load((project / "config" / "weapons.yaml").read_text())["main_weapons"]]
    pre = "ROUTINES = {" + ",".join(f"{{'{n}', {ad}, {b}}}" for n, ad, b in routs) + "}\n"
    pre += f"MODE = 'walk'\nSETTLE = 20\nSLOT_SIZE = {slot}\nBOWIE_ROW = {mains.index('bowie_knife')}\nTARGET = {a.target}\nWALK_FRAMES = {a.frames}\nWALK_DIR = {a.dir}\nUP_DOORS = {{[3] = {{202, 214}}, [6] = {{970, 982}}, [7] = {{458, 470}}, [8] = {{714, 726}}}}\n"
    script = pre + (HARNESS_DIR / "lua" / "dust_arrival_probe.lua").read_text() + (HARNESS_DIR / "lua" / "dust_save.lua").read_text()
    res = run_rom(built / f"{gid}-game.nes", load_symbols(built / f"{gid}-game.lbl"), script, save_ram=bytes(8192), timeout_s=900, allow_lag=True)
    assert res.exit_code == 0 and not res.failed, (res.failed, res.output[-1500:])
    print("rooms", res.info.get("rooms"), "lag frames", res.info.get("lagf"), "max pass", res.info.get("max_pass"), res.info.get("max_pass_n"))
    print("routines measured:", [r[0] for r in routs])
    for rec in res.info["arr"].split(";"):
        p, room, tf, tot, nmi, rest = rec.split("|")
        print(f"pass {p} room {room} tf_mode {tf} frame {tot} (NMI inside {nmi}):", " ".join(x for x in rest.split(",") if not x.endswith("=0x0")))
if __name__ == "__main__":
    main()

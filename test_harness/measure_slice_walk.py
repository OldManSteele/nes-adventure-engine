"""Task 15 part A, a MEASUREMENT tool (not a test): per-call cycles of the main-loop routines of the slice game ROM (`nesbuild build games/dust_and_iron --game`) over a walk or the Boss fight.
Builds a copy that starts in --room at --x, --y, runs lua/measure_slice_probe.lua + lua/dust_save.lua (MODE 'walk': the Player holds --dir with A pulses; MODE 'boss': the Bandit Chief fight of the
Boss Room) and prints, per routine, the worst call, the mean call, the calls and the worst per-pass sum (NMI cycles taken out), and the worst frame with its breakdown.
Usage from the repository root:  .venv/bin/python test_harness/measure_slice_walk.py --room street [--mode walk|boss] [--frames 900] [--dir 1] [--x 24] [--y 144] [--extra NAME,NAME]"""
import argparse
import io
import re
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
NAMES = ["pad_read_stable", "flow_frame", "transition_frame", "transition_step", "physics_step", "camera_update", "gate_update", "triggers_test", "enemy_frame", "spawn_frame", "combat_frame", "wpn_select",
         "boss_frame", "item_frame", "env_hazard_frame", "env_frame", "hazard_frame", "swing_draw", "hud_update", "hook_fire", "oam_build", "game_music", "anim_tick", "stream_build", "stream_build_row",
         "gate_patch", "gate_redraw", "item_room_load", "boss_room_load", "room_enter_enemies", "spawn_room_enter", "spawn_room_load", "gate_room_open", "message_card"]
def bank_of(addr, ranges, labels, name):
    """The BANKn segment that holds `addr` (255 for the fixed bank or the $A000 window)."""
    if addr >= 0xA000:
        return 255
    cands = [(mod, seg) for lo, hi, mod, seg in ranges if lo <= addr < hi and seg.startswith("BANK")]
    if len(cands) == 1:
        return int(cands[0][1][4:])
    for mod, seg in cands:
        if any(n in ("_" + name, name) and a == addr for a, n in labels.get(mod, [])):
            return int(seg[4:])
    for mod, seg in cands:                      # the module whose source defines the name (the label file of an assembler module is coarser than the listing)
        stem = mod[:-2]
        for f in (REPO / "engine" / "src" / f"{stem}.s", REPO / "engine" / "src" / f"{stem}.c"):
            if f.exists() and re.search(rf"^_?{name}\b", f.read_text(), re.M) or (f.exists() and f.suffix == ".c" and re.search(rf"\b{name}\s*\(", f.read_text())):
                return int(seg[4:])
    return int(cands[0][1][4:]) if cands else 255
def resolve(out, gid, ranges, labels, names):
    lbl = {m.group(2): int(m.group(1), 16) for m in (re.match(r"^al ([0-9A-F]{6}) \.(\S+)$", l) for l in (out / f"{gid}-game.lbl").read_text().splitlines()) if m}
    res = []
    for c in names:
        addr = lbl.get("_" + c) or lbl.get(c)
        if addr is None:
            addr = next((a for lst in labels.values() for a, n in lst if n == "_" + c), None)
        if addr is None:
            continue
        res.append((c, addr, bank_of(addr, ranges, labels, c)))
    return res
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="dust_and_iron")
    ap.add_argument("--room", default="street")
    ap.add_argument("--x", type=int, default=24)
    ap.add_argument("--y", type=int, default=144)
    ap.add_argument("--dir", type=int, default=1)
    ap.add_argument("--frames", type=int, default=900)
    ap.add_argument("--mode", default="walk")
    ap.add_argument("--target", type=int, default=-1)
    ap.add_argument("--extra", default="")
    ap.add_argument("--vgate", action="store_true", help="the project copy gets an Ability_Gate (Dynamite) in the Vertical_Scrolling Room `well` (x 96, y 240, 32 x 32): the row path of gate_patch")
    a = ap.parse_args()
    project = REPO / "games" / a.game
    root = Path(tempfile.mkdtemp(prefix="msw"))
    dst = root / a.game
    shutil.copytree(project, dst)
    if a.vgate:
        import json
        wp = dst / "maps" / "well.json"
        wd = json.loads(wp.read_text())
        for layer in wd["layers"]:
            if layer.get("type") == "objectgroup":
                layer["objects"].append({"id": 90, "class": "Ability_Gate", "name": "v_gate", "x": 96, "y": 240, "width": 32, "height": 32, "visible": True, "properties": [{"name": "ability", "type": "string", "value": "Dynamite"}, {"name": "guards", "type": "string", "value": "up"}]})
        wp.write_text(json.dumps(wd))
    (dst / "config" / "starting_state.yaml").write_text(f"room: {a.room}\nentry_x: {a.x}\nentry_y: {a.y}\nmax_health: 20\nmain_weapon: pocketknife\n")
    err = io.StringIO()
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
    built = root / "build" / f"{a.game}-game"
    gid = a.game
    ranges, labels = lds.make_labels(built, gid)
    routs = resolve(built, gid, ranges, labels, NAMES + [e for e in a.extra.split(",") if e])
    from nesbuild import save
    from nesbuild.build import BuildContext, stage_load
    ctx = BuildContext(project=project.resolve(), out_dir=root / "ctx")
    stage_load(ctx)
    slot = save.layout_of(ctx.models, ctx.rooms).slot_size
    mains = [w["name"] for w in yaml.safe_load((project / "config" / "weapons.yaml").read_text())["main_weapons"]]
    pre = "ROUTINES = {" + ",".join(f"{{'{n}', {ad}, {b}}}" for n, ad, b in routs) + "}\n"
    pre += f"MODE = '{a.mode}'\nSETTLE = 20\nSLOT_SIZE = {slot}\nBOWIE_ROW = {mains.index('bowie_knife')}\nTARGET = {a.target}\nWALK_FRAMES = {a.frames}\nWALK_DIR = {a.dir}\nUP_DOORS = {{[3] = {{202, 214}}, [6] = {{970, 982}}, [7] = {{458, 470}}, [8] = {{714, 726}}}}\n"
    script = pre + (HARNESS_DIR / "lua" / "measure_slice_probe.lua").read_text() + (HARNESS_DIR / "lua" / "dust_save.lua").read_text()
    res = run_rom(built / f"{gid}-game.nes", load_symbols(built / f"{gid}-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    print("exit", res.exit_code, "failed", res.failed, "rooms", res.info.get("rooms"), "lag", res.info.get("lag"))
    print("routines measured:", [r[0] for r in routs])
    print(f"{'routine':20}{'worst call':>11}{'mean':>8}{'calls':>7}{'worst pass sum':>16}{'calls tf0':>11}{'calls tf!=0':>13}")
    for n, _, _ in routs:
        v = res.info.get("pmax_" + n)
        if v:
            mx, mean, calls, ps = v.split(",")
            tf0, tfx = res.info["ptf_" + n].split(",")
            print(f"{n:20}{mx:>11}{mean:>8}{calls:>7}{ps:>16}{tf0:>11}{tfx:>13}   worst call at: {res.info.get('pinfo_' + n, '')}")
    for k in ("passes", "passes_tf0", "passes_tfx", "over", "loads", "frame", "main", "nmi", "nmi_mean", "worst", "trace"):
        print(k, res.info.get(k))
if __name__ == "__main__":
    main()

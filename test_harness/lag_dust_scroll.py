"""Task 14.2 part C2a finding, a MEASUREMENT tool (not a test): lag frames while the Camera scrolls and a Player shot is live in the slice game ROM (`nesbuild build games/dust_and_iron --game`).
Runs lua/dust_scroll_lag.lua (the C2a route of lua/dust_items.lua: title, START, settle, then RIGHT held and B pulsed) in Room `stream` and prints, per scenario, the lag frames, the passes over 29,780 cycles,
the worst frame with its cycles per routine (every instruction between the NMI that releases the pass and frame_end is profiled by bank and address, grouped by the nearest label of the link map / the ca65
listing of the compiler output), and the mean cost per routine of the lagging passes against all passes.
Usage from the repository root:  .venv/bin/python test_harness/lag_dust_scroll.py [--room stream] [--game dust_and_iron|template] [--frames 300] [--weapons none,knife,rapid,ap,buckshot] [--no-enemies] [--x 224] [--out FILE.json]
Project copies: the Room starts as in test_dust_items_game.py (starting_state.yaml); --no-enemies removes the Enemy things from the Room map of the copy."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import yaml
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom          # noqa: E402
from nesbuild.build import build_project           # noqa: E402
LIMIT = 29780
CTX = ["physics_step", "camera_update", "gate_update", "triggers_test", "enemy_frame", "spawn_frame", "wpn_select", "combat_frame", "boss_frame", "item_frame", "swing_draw", "env_frame",
       "hud_update", "oam_build", "game_music", "anim_tick", "flow_frame", "transition_frame", "pad_read_stable", "hook_fire_frame"]
LUA = (HARNESS_DIR / "lua" / "dust_scroll_lag.lua").read_text()
def make_labels(out: Path, gid: str):
    """(ranges, labels): ranges = (lo, hi, module, segment) of every module piece in a switchable bank or the fixed bank; labels = {(module): sorted [(address, name)]} from the ca65 listing of the compiler output
    (obj/STEM.s, every `_name:` label, static functions too) or, for assembler modules, from the link's label file."""
    mp = (out / f"{gid}-game.map").read_text()
    head, tail = mp.split("Segment list:")
    mods, cur = [], None
    for line in head.splitlines():
        m = re.match(r"^(\S+\.o):$", line)
        if m:
            cur = m.group(1)
            continue
        m = re.match(r"^\s+(BANK\d+|GD10|CODE|LOWCODE|AUDIO|GDFIX|TESTCODE)\s+Offs=([0-9A-F]+)\s+Size=([0-9A-F]+)", line)
        if m and cur:
            mods.append((cur, m.group(1), int(m.group(2), 16), int(m.group(3), 16)))
    seg_start = {}
    for line in tail.split("Exports list")[0].splitlines():
        m = re.match(r"^(\S+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+[0-9A-F]{6}", line)
        if m:
            seg_start[m.group(1)] = int(m.group(2), 16)
    ranges = [(seg_start[s] + o, seg_start[s] + o + z, mod, s) for mod, s, o, z in mods if s in seg_start and seg_start[s] >= 0x8000]
    labels = {}
    lbl = []
    for line in (out / f"{gid}-game.lbl").read_text().splitlines():
        m = re.match(r"^al ([0-9A-F]{6}) \.(\S+)$", line)
        if m:
            lbl.append((int(m.group(1), 16), m.group(2)))
    asm_defs = ["-D", "VIEWER", "-D", "VIEWER_PRG_UNITS=16", "-D", "VIEWER_CHR_UNITS=3", "-D", "COMBAT", "-D", "SPAWN_BANK6", "-D", "WORLD", "-D", "BOSS", "-D", "ITEMS", "-D", "GATES", "-D", "SOUND_EVENTS",
                "-D", "MESSAGES", "-D", "GAME", "-D", "BOSS_SPRITES", "-D", "HUD", "-D", "DRIFT", "-D", "SLIDE", "-D", "HOOKS"]      # the assembler defines of rom.py for the game ROM (the labels are checked against the link's label file below)
    macro_seg = {"OB_B0": "BANK9", "OB_B4": "BANK9", "OB_B6": "BANK9"}
    def listing(src, extra):
        lst = out / f"lag_{src.stem}.lst"
        r = subprocess.run(["ca65", "-t", "nes", *extra, "-I", str(REPO / "engine" / "lib" / "famistudio"), "-I", str(REPO / "engine" / "src"), "-I", str(out / "generated"), "-l", str(lst), "-o", str(out / f"lag_{src.stem}.o"), str(src)],
                           capture_output=True, text=True)
        return lst.read_text() if r.returncode == 0 else None
    lbl_by_name = {n: a for a, n in lbl}
    for mod in {m[0] for m in mods}:
        stem = mod[:-2]
        asm = REPO / "engine" / "src" / f"{stem}.s"
        cc = out / "obj" / f"{stem}.s"
        text, rx = None, r"^([0-9A-F]{6})r \d\s+(?:\.proc\s+)?(_[A-Za-z0-9_]+):"
        if asm.exists():
            text, rx = listing(asm, asm_defs), r"^([0-9A-F]{6})r \d\s+([A-Za-z_][A-Za-z0-9_]*):"
        elif cc.exists():
            text = listing(cc, [])
        lst_labels = []
        if text:
            seg_cur = "CODE"
            for line in text.splitlines():
                m = re.match(r'^[0-9A-F]{6}r? \d\s+\.segment\s+"?(\w+)"?', line)
                if m:
                    seg_cur = macro_seg.get(m.group(1), m.group(1))
                m = re.match(rx, line)
                if m:
                    for lo, hi, md, sg in ranges:
                        if md == mod and sg == seg_cur:
                            lst_labels.append((lo + int(m.group(1), 16), m.group(2)))
                            break
            from collections import Counter
            cnt = Counter(n for _, n in lst_labels)
            bad = [(n, a, lbl_by_name[n]) for a, n in lst_labels if cnt[n] == 1 and n in lbl_by_name and lbl_by_name[n] != a and n.startswith("_")]
            if bad:
                pass                                                    # this module's labels come from the link's label file (coarser): another define set than the one above
                lst_labels = []
        if not lst_labels:
            names = {m.group(1) for m in re.finditer(r"^([A-Za-z_][A-Za-z0-9_]*):", asm.read_text(), re.M)} if asm.exists() else set()
            lst_labels = [(a, n) for a, n in lbl if n in names]
        labels[mod] = sorted(set(lst_labels))
    return ranges, labels
def routines(out, gid, ranges, labels):
    """[(name, address, bank)] of the CTX routines: the bank is the BANKn segment of the module that holds the label (255 = fixed bank or the $A000 window)."""
    lbl = {m.group(2): int(m.group(1), 16) for m in (re.match(r"^al ([0-9A-F]{6}) \.(\S+)$", l) for l in (out / f"{gid}-game.lbl").read_text().splitlines()) if m}
    res = []
    for c in CTX:
        addr = lbl.get("_" + c) or lbl.get(c)
        if addr is None:                                     # a static function: the ca65 listing of the compiler output has its label
            addr = next((a for lst in labels.values() for a, n in lst if n == "_" + c), None)
        if addr is None:
            continue
        bank = 255
        if addr < 0xA000:
            for lo, hi, mod, seg in ranges:
                if lo <= addr < hi and seg.startswith("BANK") and any(a == addr for a, _ in labels.get(mod, [])):
                    bank = int(seg[4:])
                    break
            else:
                print("no bank found for", c, hex(addr))
                continue
        res.append((c, addr, bank))
    return res
def name_of(key, ranges, labels):
    key &= 0xFFFFFF
    bank, addr = key >> 16, key & 0xFFFF
    for lo, hi, mod, seg in ranges:
        if lo <= addr < hi and (addr >= 0xC000 or seg == f"BANK{bank}" or (seg == "GD10" and bank == 10)):
            best = None
            for a2, nm in labels.get(mod, []):
                if lo <= a2 <= addr:
                    best = nm
                elif a2 > addr:
                    break
            return f"{mod[:-2]}:{best}"
    return f"?{bank}:{addr:04X}"
def parse_ctx(text, names):
    """cycles per context (the loop routine entered last; `nmi` = inside an NMI; `loop` = the rest of the main loop and the wait)."""
    per = {}
    for item in text.split(","):
        if item:
            k, v = item.split(":")
            c = int(k) >> 24
            nm = "loop" if c == 0 else "nmi" if c == 1 else names[c - 2]
            per[nm] = per.get(nm, 0) + int(v)
    return per
def parse_fine(text, ranges, labels, cache, names, only):
    per = {}
    for item in text.split(","):
        if not item:
            continue
        k, v = item.split(":")
        k = int(k)
        c = k >> 24
        nm = "loop" if c == 0 else "nmi" if c == 1 else names[c - 2]
        if only and nm != only:
            continue
        key = k & 0xFFFFFF
        if key not in cache:
            cache[key] = name_of(key, ranges, labels)
        per[cache[key]] = per.get(cache[key], 0) + int(v)
    return per
def parse_prof(text, ranges, labels, cache):
    per = {}
    for item in text.split(","):
        if not item:
            continue
        k, v = item.split(":")
        k = int(k)
        nm = cache.get(k)
        if nm is None:
            nm = cache[k] = name_of(k, ranges, labels)
        per[nm] = per.get(nm, 0) + int(v)
    return per
def build(gid, project, root, name, room, x, y, no_enemies, rename=()):
    dst = root / name / gid
    shutil.copytree(project, dst)
    ss = yaml.safe_load((dst / "config" / "starting_state.yaml").read_text())
    ss.update({"room": room, "entry_x": x, "entry_y": y, "max_health": 20})
    (dst / "config" / "starting_state.yaml").write_text(yaml.safe_dump(ss))
    for old, new in rename:          # an experiment: the Sprite_Definition `old` is renamed (the sprite_table index is the order of the names, so the builder's 4-slot cache maps it to another slot)
        for f, pat in (("sprites.yaml", rf"^(\s*- name:\s*){old}\b"), ("enemies.yaml", rf"(sprite:\s*){old}\b"), ("projectiles.yaml", rf"(sprite:\s*){old}\b"), ("items.yaml", rf"(sprite:\s*){old}\b"), ("bosses.yaml", rf"(sprite:\s*){old}\b")):
            t = dst / "config" / f
            if t.exists():
                t.write_text(re.sub(pat, rf"\g<1>{new}", t.read_text(), flags=re.M))
    if no_enemies:
        p = dst / "maps" / f"{room}.json"
        d = json.loads(p.read_text())
        enemies = {e["name"] for e in yaml.safe_load((dst / "config" / "enemies.yaml").read_text())["enemies"]}
        for layer in d["layers"]:
            if layer.get("type") == "objectgroup":
                layer["objects"] = [o for o in layer["objects"] if o.get("name") not in enemies]
        p.write_text(json.dumps(d))
    assert build_project(dst, root / name / "build", game=True) == 0
    return root / name / "build" / f"{gid}-game"
def run(built, gid, weapon, frames, pad, fire_every, wrow, mrow, routs, jump=0):
    syms = load_symbols(built / f"{gid}-game.lbl")
    ld = next(((a, int(seg[4:])) for lo, hi, mod, seg in routs_ranges for a, n in routs_labels.get(mod, []) if n == "load_def" and mod == "oam_build.o" and lo <= a < hi), None) if False else LOADDEF
    pre = f"LOADDEF = {{{ld[0]}, {ld[1]}}}\n" + "ROUTINES = {" + ",".join(f"{{'{n}', {a}, {b}}}" for n, a, b in routs) + "}\n" + f"WEAPON = '{weapon}'\nWPN_ROW = {wrow}\nMAIN_ROW = {mrow}\nFRAMES = {frames}\nPAD = {pad}\nFIRE_EVERY = {fire_every}\nSETTLE = 20\nJUMP_EVERY = {jump}\nPROF_TOP = 6\n"
    res = run_rom(built / f"{gid}-game.nes", syms, pre + LUA, save_ram=bytes(8192), timeout_s=1500, allow_lag=True)
    assert res.exit_code == 0 and not res.failed, (res.failed, res.output[-1500:])
    return res.info
FINE = True
LOADDEF = (0, 0)
def report(label, info, ranges, labels, routs):
    cache = {}
    tots = [int(v) for v in info["tot"].split(",") if v]
    over = [i for i, v in enumerate(tots) if v > LIMIT]
    cams = [int(v) for v in info["cam"].split(",") if v]
    scroll = sum(1 for a, b in zip(cams, cams[1:]) if a != b)
    projs = [int(v) for v in info["proj"].split(",") if v]
    print(f"== {label}: lag_flag frames {info['lag']}, passes {len(tots)}, passes over {LIMIT}: {len(over)}, scrolling passes {scroll}, passes with a live Player shot {sum(1 for p in projs if p)}, "
          f"mean frame {sum(tots) // max(len(tots), 1)}, worst {max(tots) if tots else 0}")
    ens = [int(v) for v in info["ens"].split(",") if v]
    if ens:
        ld = [int(v) for v in info["loaddef"].split(",") if v]
    print(f"   oam_build load_def calls (Sprite_Definition slot misses) per pass: mean {sum(ld) / max(len(ld), 1):.2f}, max {max(ld)}; passes over the limit: mean {(sum(ld[i] for i in over) / len(over)) if over else 0:.2f}")
    print(f"   live Enemies per pass: mean {sum(ens) / len(ens):.2f}, max {max(ens)}; in the lagging passes mean {(sum(ens[i] for i in over) / len(over)) if over else 0:.2f}")
    nmic = [int(v) for v in info["nmic"].split(",") if v]
    main = [t - n for t, n in zip(tots, nmic)]
    print(f"   main loop alone (frame minus every NMI inside it): mean {sum(main) // max(len(main), 1)}, worst {max(main)}, passes over 23,980: {sum(1 for m in main if m > 23980)}; NMI per pass mean {sum(nmic) // max(len(nmic), 1)}, worst {max(nmic)}")
    rows = []
    for i, t in enumerate(tots):
        rows.append((i > 0 and cams[i] != cams[i - 1], projs[i] > 0, t))
    for sc in (True, False):
        for sh in (True, False):
            b = [t for a, c, t in rows if a == sc and c == sh]
            if b:
                print(f"   camera {'scrolls' if sc else 'still  '} / Player shot {'live' if sh else 'none'}: {len(b):3} passes, mean {sum(b) // len(b)}, worst {max(b)}, over {LIMIT}: {sum(1 for t in b if t > LIMIT)}")
    cols = [int(v) for v in info["col"].split(",") if v]
    print(f"   lagging passes with a column built: {sum(1 for i in over if cols[i])} of {len(over)}; over-pass indexes {over[:40]}")
    names = [r[0] for r in routs]
    allc = parse_ctx(info["sum_all"], names)
    ovc = parse_ctx(info["sum_over"], names) if over else {}
    print(f"   {'context (cycles per pass)':28}{'mean all':>10}{'mean over':>10}")
    for k in sorted(allc, key=lambda k: -(ovc.get(k, 0) / max(len(over), 1) or allc[k] / max(len(tots), 1)))[:12]:
        print(f"   {k:28}{allc[k] / max(len(tots), 1):>10.0f}{(ovc.get(k, 0) / len(over)) if over else 0:>10.0f}")
    cache = {}
    for ctxn in (["oam_build", "combat_frame", "camera_update", "enemy_frame", "physics_step"] if FINE else []):
        fa = parse_fine(info["sum_all"], ranges, labels, cache, names, ctxn)
        fo = parse_fine(info["sum_over"], ranges, labels, cache, names, ctxn) if over else {}
        print(f"   -- inside {ctxn}: label  mean all / mean over")
        for k in sorted(fa, key=lambda k: -(fo.get(k, 0) / max(len(over), 1) or fa[k] / max(len(tots), 1)))[:12]:
            print(f"      {k:36}{fa[k] / max(len(tots), 1):>8.0f}{(fo.get(k, 0) / len(over)) if over else 0:>8.0f}")
    if info["worst"]:
        for wi, wtxt in enumerate(info["worst"].split(";")[:3]):
            w = wtxt.split("|")
            per = parse_ctx(w[2], names)
            print(f"   worst #{wi + 1}: pass {w[0]} frame {w[1]} cycles (cam {cams[int(w[0]) - 1]}, shots live {projs[int(w[0]) - 1]}): " + ", ".join(f"{k}={v}" for k, v in sorted(per.items(), key=lambda kv: -kv[1])[:8]))
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="dust_and_iron")
    ap.add_argument("--room", default="stream")
    ap.add_argument("--x", type=int, default=224)
    ap.add_argument("--y", type=int, default=144)
    ap.add_argument("--frames", type=int, default=300)
    ap.add_argument("--pad", type=int, default=1, help="held direction mask: 1 right, 2 left, 0 none")
    ap.add_argument("--fire-every", type=int, default=8)
    ap.add_argument("--weapons", default="none,knife,rapid,ap,buckshot", help="none | knife | rapid | ap | buckshot (dust_and_iron) | main:NAME (a Main_Weapon of the game's weapons.yaml)")
    ap.add_argument("--jump", type=int, default=0, help="hold A for 12 frames every N frames (crosses the water pits of `stream`)")
    ap.add_argument("--rename", default="", help="OLD=NEW[,OLD=NEW]: rename Sprite_Definitions in the project copy (an experiment on the builder's 4-slot definition cache)")
    ap.add_argument("--no-enemies", action="store_true")
    ap.add_argument("--both", action="store_true", help="every weapon with and without the Room's Enemies")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    project = REPO / "games" / a.game
    gid = yaml.safe_load((project / "config" / "game.yaml").read_text())["id"]
    wy = yaml.safe_load((project / "config" / "weapons.yaml").read_text())
    temps = sorted(w["name"] for w in wy.get("temporary_weapons", []))
    mains = sorted(w["name"] for w in wy["main_weapons"])
    root = Path(tempfile.mkdtemp(prefix="lagdust"))
    results = {}
    for ne in ([False, True] if a.both else [a.no_enemies]):
        built = build(gid, project, root, "ne" if ne else "en", a.room, a.x, a.y, ne, [tuple(r.split('=')) for r in a.rename.split(',') if r])
        ranges, labels = make_labels(built, gid)
        routs = routines(built, gid, ranges, labels)
        global LOADDEF
        LOADDEF = next((a, int(seg[4:])) for lo, hi, mod, seg in ranges if mod == "oam_build.o" and seg.startswith("BANK") for a, n in labels[mod] if n == "load_def" and lo <= a < hi)
        for w in a.weapons.split(","):
            wrow, mrow = -1, -1
            if w in ("rapid", "ap", "buckshot"):
                wrow = temps.index({"rapid": "rapid_fire", "ap": "armor_piercing_ammo", "buckshot": "buckshot"}[w])
            if w.startswith("main:"):
                mrow = mains.index(w[5:])
            if w == "knife":
                mrow = mains.index("pocketknife")
            info = run(built, gid, w, a.frames, a.pad, a.fire_every, wrow, mrow, routs, a.jump)
            label = f"{a.game}/{a.room} {'NO enemies' if ne else 'enemies'} weapon={w} pad={a.pad}"
            report(label, info, ranges, labels, routs)
            results[label] = info
    if a.out:
        Path(a.out).write_text(json.dumps(results))
if __name__ == "__main__":
    main()

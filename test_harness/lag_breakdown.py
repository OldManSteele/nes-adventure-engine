"""Task 10.8 part 3c: per-routine cycle breakdown of every lagging pass of the arena ROM (a maintainer's tool, not a test). Runs test_harness/lua/arena_cycles.lua with one injected line that records,
for every pass whose frame (NMI to frame_end) is above 29,780, the tag, the frame figure, the logic figure and the cost of each loop routine in that pass; with --all it prints the dearest pass
of every tag too. Usage from the repository root:  .venv/bin/python test_harness/lag_breakdown.py [--tags shoot,proj8,swing_cap] [--all]
Task 10.8 part 3d: --table (mean and worst of every part, all passes and the lagging ones), --rows FILE (every pass as JSON), --det (the route driven per main-loop pass, so two builds compare
pass by pass), --profile TAG --passes i,j (the cycles per routine of those passes only)."""
import argparse
import re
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
ARENA = REPO / "games" / "arena"
LIMIT = 29780
INJECT = """
  do
    local rec2 = tags[t]
    local b = {}
    for _, n in ipairs(names) do b[#b + 1] = n .. '=' .. cost[n].sum end
    LAG[#LAG + 1] = t .. '|' .. (tot - (NMI_ACC - NMI_BEGAN)) .. '|' .. (cyc - (NMI_ACC - NMI_BEGAN)) .. '|' .. tot .. '|' .. table.concat(b, ',') .. '|' .. AUD_SUM .. '|' .. NMI_SUM .. '|' .. AUD_FIRST
  end
"""
# extra probes (task 10.8 part 3c): the parts inside combat_frame (called from code bank 0) and the draws' helpers; (symbol, bank of the callee, bank of the caller)
EXTRA = """
local function measure2(name, bank, caller)
  local c = { sum = 0, from = nil, rets = {} }
  cost[name] = c
  names[#names + 1] = name
  emu.addMemoryCallback(function()
    if bank and rd8('bank_r6') ~= bank then return end
    c.from = cycles()
    local sp = emu.getState()['cpu.sp']
    local ret = emu.read(0x100 + ((sp + 1) & 255), CPUMEM) + emu.read(0x100 + ((sp + 2) & 255), CPUMEM) * 256 + 1
    if not c.rets[ret] then
      c.rets[ret] = true
      emu.addMemoryCallback(function()
        if c.from and (ret >= 0xA000 or rd8('bank_r6') == caller) then c.sum = c.sum + (cycles() - c.from); c.from = nil end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym(name))
end
for _, r in ipairs({ XTRA }) do measure2(r[1], r[2], r[3]) end
"""
XTRA = ("{'wpn_frame', 0, 0}, {'wpn_try_fire', 0, 0}, {'proj_spawn', 0, 0}, {'swing_step', 0, 0}, {'proj_update', 0, 0}, {'hit_slot', 0, 0}, {'homing_turn', 0, 0}, "
        "{'ppu_queue', nil, 6}, {'grapple_entry', 4, 0}, {'explode_frame', nil, 6}")
DET_HEAD = """
local PASSN = 0
local function on_pass(fn)
  local done = false
  emu.addMemoryCallback(function() if done then return end; PASSN = PASSN + 1; if fn(PASSN) then done = true end end, emu.callbackType.exec, sym('frame_begin'))
end
"""
PASS_PROF = """
do
  emu.addMemoryCallback(function() PROF_GATE = (tag == PROFILE_TAG and PROF_PASSES[counts[tag] or 0]) and true or false end, emu.callbackType.exec, sym('frame_begin'))
  emu.addMemoryCallback(function() PROF_GATE = false end, emu.callbackType.exec, sym('frame_end'))
end
"""
NMI_HOOK = """
NMI_ACC, NMI_T0, NMI_BEGAN, NMI_LAST = 0, 0, 0, 0
AUD_SUM, AUD_T0, NMI_SUM = 0, 0, 0
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then AUD_SUM = 0; NMI_SUM = 0 end; NMI_T0 = cycles() end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function() AUD_T0 = cycles() end, emu.callbackType.exec, sym('audio_nmi'))
AUD_FIRST = 0
emu.addMemoryCallback(function() if AUD_SUM == 0 then AUD_FIRST = cycles() - AUD_T0 end; AUD_SUM = AUD_SUM + cycles() - AUD_T0 end, emu.callbackType.exec, sym('audio_code_end') - 1)
emu.addMemoryCallback(function() NMI_LAST = cycles() - NMI_T0 + 6; NMI_SUM = NMI_SUM + NMI_LAST; NMI_ACC = NMI_ACC + NMI_LAST end, emu.callbackType.exec, sym('nmi_end'))
"""
PASSES_N = 0
FINE = ''
def profile(res, out, tag):
    """Cycles per routine: (bank, address) of every instruction of the tag's passes, grouped by the nearest label below it in the same module (module ranges from the link map)."""
    mp = (out / "arena-arena.map").read_text()
    mods, cur = [], None
    for line in mp.split("Segment list:")[0].splitlines():
        m = re.match(r"^(\S+\.o):$", line)
        if m:
            cur = m.group(1)
            continue
        m = re.match(r"^\s+(BANK[0-9]|CODE|LOWCODE|RODATA)\s+Offs=([0-9A-F]+)\s+Size=([0-9A-F]+)", line)
        if m and cur:
            mods.append((cur, m.group(1), int(m.group(2), 16), int(m.group(3), 16)))
    seg_start = {}
    for line in mp.split("Segment list:")[1].splitlines():
        m = re.match(r"^(\S+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+[0-9A-F]{6}", line)
        if m:
            seg_start[m.group(1)] = int(m.group(2), 16)
    labels = []
    for line in (out / "arena-arena.lbl").read_text().splitlines():
        m = re.match(r"^al ([0-9A-F]{6}) \.(\S+)$", line)
        if m:
            labels.append((int(m.group(1), 16), m.group(2)))
    labels.sort()
    ranges = []
    for mod, seg, off, size in mods:
        if seg in seg_start and seg_start[seg] >= 0x8000:
            ranges.append((seg_start[seg] + off, seg_start[seg] + off + size, mod, seg))
    src_labels = {}
    for mod in {m[0] for m in mods}:
        stem = mod[:-2]
        for cand in (out / "obj" / f"{stem}.s", REPO / "engine" / "src" / f"{stem}.s"):
            if cand.exists():
                src_labels[mod] = {m.group(1) for m in re.finditer(r"^([A-Za-z_][A-Za-z0-9_]*):", cand.read_text(), re.M)}
                break
    if FINE:
        # --fine STEM: the ca65 listing of engine/src/STEM.s gives every label (also the local ones that the link's label file lacks), so the cycles are grouped by the nearest label
        import subprocess
        defines = ["-D", "VIEWER", "-D", "COMBAT", "-D", "SPAWN_BANK6", "-D", "ARENA"]
        for stem in FINE.split(","):
            lst = out / f"fine_{stem}.lst"
            subprocess.run(["ca65", "-t", "nes", *defines, "-I", str(REPO / "engine" / "src"), "-I", str(out / "generated"), "-l", str(lst), "-o", str(out / f"fine_{stem}.o"), str(REPO / "engine" / "src" / f"{stem}.s")], check=True)
            seg_cur = "CODE"
            mod = f"{stem}.o"
            for line in lst.read_text().splitlines():
                m = re.match(r'^([0-9A-F]{6})r? \d\s+\.segment\s+"(\w+)"', line)
                if m:
                    seg_cur = m.group(2)
                m = re.match(r"^([0-9A-F]{6})r \d\s+([A-Za-z_][A-Za-z0-9_]*):", line)
                if m:
                    for lo, hi, md, sg in ranges:
                        if md == mod and sg == seg_cur:
                            labels.append((lo + int(m.group(1), 16), m.group(2)))
                            src_labels.setdefault(mod, set()).add(m.group(2))
                            break
        labels.sort()
    n = len(res.info["t_" + tag].split(","))
    if PASSES_N:
        n = PASSES_N
    per = {}
    bank_seg = {0: "BANK0", 2: "BANK2", 4: "BANK4", 6: "BANK6", 1: "BANK1", 3: "BANK3", 5: "BANK5"}
    for item in res.info["prof"].split(","):
        k, v = item.split(":")
        k = int(k)
        bank, addr = k >> 16, k & 0xFFFF
        name = None
        for lo, hi, mod, seg in ranges:
            if lo <= addr < hi and (addr >= 0xC000 or seg == bank_seg.get(bank, "")) and (addr < 0xA000 or addr >= 0xC000 or seg == "BANK" + str(bank)):
                best = None
                for a2, nm in labels:
                    if lo <= a2 <= addr and (mod not in src_labels or nm in src_labels[mod]):
                        best = nm
                    elif a2 > addr:
                        break
                name = f"{mod}:{best}"
                break
        per[name or f"?{bank}:{addr:04X}"] = per.get(name or f"?{bank}:{addr:04X}", 0) + int(v)
    print(f"== profile {tag}: {n} passes; cycles per pass by routine (the NMI and the IRQ included)")
    for nm, v in sorted(per.items(), key=lambda kv: -kv[1])[:45]:
        print(f"  {v / n:9.1f}  {nm}")
def table(tag, allp):
    """The mean and the worst of the frame, the NMI (audio inside it) and each logic part: all passes, and the passes above the limit. `alone` is the frame without the NMI that lands inside a
    lagging pass (the pass is inside the limit when `alone` is); `nmi` is every NMI of the pass, `audio` the tick of the NMI that released it; the logic parts exclude the NMI time."""
    rows = []
    for r in allp:
        parts = {k: int(v) for k, v in (p.split("=") for p in r[4].split(","))}
        parts.update(frame=int(r[3]), logic=int(r[2]), audio=int(r[7]), nmi=int(r[6]), alone=int(r[1]))
        rows.append(parts)
    over = [p for p in rows if p["frame"] > LIMIT]
    print(f"== {tag}: {len(over)} of {len(rows)} passes over {LIMIT}")
    print(f"{'part':18}{'mean all':>10}{'worst all':>10}{'mean over':>10}{'worst over':>11}")
    for k in ["frame", "alone", "logic", "nmi", "audio", "enemy_frame", "combat_frame", "proj_update", "hit_slot", "wpn_try_fire", "proj_spawn", "explode_frame", "proj_draw", "proj_draw_enemy", "enemy_draw", "pickup_frame",
              "pt_draw_hud", "hud_update", "physics_step", "pt_hazard_damage", "swing_step", "grapple_entry"]:
        va = [p.get(k, 0) for p in rows]
        vo = [p.get(k, 0) for p in over] or [0]
        print(f"{k:18}{sum(va) // max(len(va), 1):>10}{max(va or [0]):>10}{sum(vo) // len(vo):>10}{max(vo):>11}")
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", default="shoot,proj8,swing_cap")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--passes", default="", help="with --profile: only these passes of the tag (0-based indexes, comma separated; use with --det so the indexes are the same in every build)")
    ap.add_argument("--rows", default="", help="write every pass of every tag (frame, logic, parts) to this JSON file")
    ap.add_argument("--det", action="store_true", help="drive the route per main-loop pass instead of per emulated frame: the game state of every pass is the same in every ROM, so two builds compare pass by pass")
    ap.add_argument("--fine", default="", help="with --profile: comma separated stems of engine/src/*.s whose local labels are also used (task 10.8 part 3e), e.g. enemy_a")
    ap.add_argument("--table", action="store_true", help="per tag: the mean and the worst of every part over all passes and over the passes above the limit")
    ap.add_argument("--profile", default="", help="a tag: print the cycles per routine (average per pass) of that tag instead of the lagging passes")
    a = ap.parse_args()
    weapons = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
    temps = sorted(weapons["temporary_weapons"], key=lambda w: w["name"])
    specials = [s["name"] for s in weapons["special_items"]]
    enemies = sorted(e["name"] for e in yaml.safe_load((ARENA / "config" / "enemies.yaml").read_text())["enemies"])
    health = int(re.search(r"max_health:\s*(\d+)", (ARENA / "config" / "starting_state.yaml").read_text()).group(1))
    src = (HARNESS_DIR / "lua" / "arena_cycles.lua").read_text()
    src = src.replace("local tag, tags, order = 'none', {}, {}\n", EXTRA.replace("XTRA", XTRA) + "local tag, tags, order = 'none', {}, {}\n", 1)
    src = src.replace("  counts[t] = (counts[t] or 0) + 1\n", INJECT + "  counts[t] = (counts[t] or 0) + 1\n", 1)
    src = src.replace("local names, cost = {}, {}\n", NMI_HOOK + "local names, cost = {}, {}\n", 1)
    src = src.replace("  began = cycles(); room_began", "  began = cycles(); NMI_BEGAN = NMI_ACC; room_began", 1)
    src = src.replace("c.from = cycles()", "c.from = cycles() - NMI_ACC").replace("(cycles() - c.from)", "(cycles() - NMI_ACC - c.from)")
    if a.det:
        src = src.replace("on_frame(function(fr)\n  if fr > 12000", "on_pass(function(fr)\n  if fr > 12000", 1)
        assert "on_pass(" in src
        src = DET_HEAD + src
    src = "LAG = {}\n" + src.replace("  finish()\nend)\nlocal idx", "  info('lag', table.concat(LAG, ';'))\n  finish()\nend)\nlocal idx", 1)
    if a.passes:
        src = src.replace("local idx, left, began_step", PASS_PROF + "local idx, left, began_step", 1)
        src = src.replace("if last_key then prof[last_key]", "if last_key and PROF_GATE then prof[last_key]", 1)
        assert "PROF_GATE then" in src
    lua = (f"PROFILE_TAG = {a.profile!r}\n" if a.profile else "") + (f"PROF_PASSES = {{{','.join('[' + str(int(x)) + '] = true' for x in a.passes.split(','))}}}\n" if a.passes else "") + (f"local SPEAR_ROW = {[w['name'] for w in temps].index('spear')}\nlocal RAPID_ROW = {[w['name'] for w in temps].index('rapid_fire')}\n"
           f"local LASSO_SEL = {specials.index('lasso') + 1}\nlocal GUNNER = {enemies.index('gunner')}\nlocal START_HEALTH = {health}\n" + src)
    root = Path(tempfile.mkdtemp(prefix="lagbd"))
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    res = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), lua, timeout_s=290, allow_lag=True)
    if a.profile:
        global PASSES_N, FINE
        FINE = a.fine
        PASSES_N = len(a.passes.split(",")) if a.passes else 0
        profile(res, out, a.profile)
        return
    tags = a.tags.split(",")
    rows = [r.split("|") for r in res.info["lag"].split(";") if r]
    by = {}
    for r in rows:
        by.setdefault(r[0], []).append(r)
    if a.rows:
        import json
        json.dump({t: [dict({k: int(v) for k, v in (p.split("=") for p in r[4].split(","))}, frame=int(r[3]), logic=int(r[2]), audio=int(r[7]), nmi=int(r[6]), alone=int(r[1])) for r in rs] for t, rs in by.items()}, open(a.rows, "w"))
    if a.table:
        for tag in tags:
            table(tag, by.get(tag, []))
        return
    for tag in tags:
        allp = by.get(tag, [])
        rs = allp if not a.all else allp
        print(f"== {tag}: {sum(1 for r in allp if int(r[3]) > LIMIT)} of {len(allp)} passes over {LIMIT}")
        for r in sorted(allp, key=lambda r: -int(r[3]))[: (len(allp) if not a.all else 12)]:
            if int(r[3]) <= LIMIT and not a.all:
                continue
            parts = {k: int(v) for k, v in (p.split("=") for p in r[4].split(","))}
            known = ("enemy_frame", "combat_frame", "proj_draw", "proj_draw_enemy", "enemy_draw", "pickup_frame", "pt_draw_hud", "hud_update", "physics_step", "pt_hazard_damage", "swing_draw")
            sub = tuple(x[0] for x in [("wpn_frame",), ("wpn_try_fire",), ("proj_spawn",), ("swing_step",), ("proj_update",), ("hit_slot",), ("homing_turn",), ("ppu_queue",), ("grapple_entry",), ("explode_frame",)])
            print(f"  frame {r[3]} (without the 2nd NMI {r[1]}) logic {r[2]} " + " ".join(f"{k}={parts[k]}" for k in known if parts[k]) + f" other={int(r[2]) - sum(parts[k] for k in known)} | in combat: " + " ".join(f"{k}={parts[k]}" for k in sub if parts[k]))
if __name__ == "__main__":
    main()

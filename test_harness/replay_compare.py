"""Task 10.8 part 3d: replay the recorded arena session (test_harness/recordings/arena.txt) with the input fed per main-loop pass and save one hash line per pass (OAM, PPU queue, HUD row, game
state: Player, Weapons, Enemy pool, projectile pool, Health). A maintainer's tool, not a test. To prove that an Engine change keeps the behavior: run it on the old tree and on the new tree, then compare.
  .venv/bin/python test_harness/replay_compare.py capture out.json      build the arena ROM of this tree and write the per-pass hashes
  .venv/bin/python test_harness/replay_compare.py route out.json        the same for the route of arena_cycles.lua (shooting in the cellar, Enemy projectiles, Swings, weapon changes, Rooms), driven
                                                                         per main-loop pass instead of per emulated frame, so that lag does not move the game
  .venv/bin/python test_harness/replay_compare.py fight out.json        the scripted fight of test_arena_fight.py (lua/arena_fight.lua, 6,000 passes in the cellar), its input driven per main-loop pass
  .venv/bin/python test_harness/replay_compare.py compare a.json b.json  the number of passes that differ in each hash, and the first one"""
import json
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom, parse_recording      # noqa: E402
from nesbuild.build import build_project                         # noqa: E402
def capture(out_json):
    root = Path(tempfile.mkdtemp())
    assert build_project(REPO / "games" / "arena", root / "build", arena=True) == 0
    d = root / "build" / "arena-arena"
    frames = parse_recording(HARNESS_DIR / "recordings" / "arena.txt")
    lua = f"PREC = {{{','.join(map(str, frames))}}}\nNPASS = {len(frames) - 40}\n" + (HARNESS_DIR / "lua" / "arena_pass_hash.lua").read_text()
    r = run_rom(d / "arena-arena.nes", load_symbols(d / "arena-arena.lbl"), lua, timeout_s=290, allow_lag=True)
    print(r.exit_code, r.failed[:3])
    rows = []
    for k in range(1, int(r.info.get("nchunks", 0)) + 1):
        rows += r.info[f"c{k}"].split(",")
    json.dump(rows, open(out_json, "w"))
    print("passes", len(rows))
ROUTE_HEAD = """
local PASSN = 0
local function on_pass(fn)
  local done = false
  emu.addMemoryCallback(function() if done then return end; PASSN = PASSN + 1; if fn(PASSN) then done = true end end, emu.callbackType.exec, sym('frame_begin'))
end
local HOUT = {}
local function hh(acc, b) return ((acc ~ b) * 16777619) & 0xFFFFFFFF end
local function hstate()
  local a = 2166136261
  for _, v in ipairs({ rd8('rl_index'), rd8('ph_state'), rd16(sym('ph_x') + 1), rd16(sym('ph_y') + 1), rd16('ph_vx'), rd16('ph_vy'), rd16('rl_cam'), rd8('ph_health'), rd8('tf_mode'),
           rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val'), rd8(sym('wpn_ammo')), rd8(sym('wpn_ammo') + 1), rd8(sym('wpn_ammo') + 2), rd16('ability_mask'), rd8('wpn_swing_phase'), rd8('pk_mask') }) do
    a = hh(a, v & 255); a = hh(a, (v >> 8) & 255)
  end
  for i = 0, 4 do for _, n in ipairs({ 'enemy_state', 'enemy_def', 'enemy_health', 'enemy_xl', 'enemy_xyhi', 'enemy_yl', 'enemy_timer', 'enemy_hit', 'enemy_flags' }) do a = hh(a, rd8(sym(n) + i)) end end
  for i = 0, 3 do a = hh(a, rd8(sym('proj_owner') + i)) end
  for i = 0, 7 do for _, n in ipairs({ 'proj_kind', 'proj_xlo', 'proj_xhi', 'proj_ylo', 'proj_yhi', 'proj_age', 'proj_vx', 'proj_vy' }) do a = hh(a, rd8(sym(n) + i)) end end
  local o = 2166136261
  for i = 0, 255 do o = hh(o, emu.read(sym('oam_buf') + i, emu.memType.nesMemory)) end
  return string.format('%x:%x', o, a)
end
emu.addMemoryCallback(function() HOUT[#HOUT + 1] = hstate() end, emu.callbackType.exec, sym('frame_end'))
"""
ROUTE_TAIL = """
  do
    local chunk, k = {}, 0
    for j = 1, #HOUT do
      chunk[#chunk + 1] = HOUT[j]
      if #chunk == 500 then k = k + 1; info('c' .. k, table.concat(chunk, ',')); chunk = {} end
    end
    if #chunk > 0 then k = k + 1; info('c' .. k, table.concat(chunk, ',')) end
    info('nchunks', k)
  end
"""
def route(out_json):
    """The route of arena_cycles.lua (the cases of test_arena_cycles.py), per pass: OAM hash and state hash."""
    import re
    import yaml
    sys.path.insert(0, str(HARNESS_DIR / "tests"))
    import test_arena_cycles as T
    root = Path(tempfile.mkdtemp())
    assert build_project(REPO / "games" / "arena", root / "build", arena=True) == 0
    d = root / "build" / "arena-arena"
    src = (HARNESS_DIR / "lua" / "arena_cycles.lua").read_text()
    src = src.replace("on_frame(function(fr)\n  if fr > 12000", "on_pass(function(fr)\n  if fr > 12000", 1)
    src = src.replace("  finish()\nend)\nlocal idx", ROUTE_TAIL + "  finish()\nend)\nlocal idx", 1)
    assert "on_pass(" in src and "HOUT" in src
    lua = T.LUA.replace((HARNESS_DIR / "lua" / "arena_cycles.lua").read_text(), ROUTE_HEAD + src)
    r = run_rom(d / "arena-arena.nes", load_symbols(d / "arena-arena.lbl"), lua, timeout_s=290, allow_lag=True)
    print(r.exit_code, r.failed[:3])
    rows = []
    for k in range(1, int(r.info.get("nchunks", 0)) + 1):
        rows += [x.split(":")[0] + ":0:0:" + x.split(":")[1] for x in r.info[f"c{k}"].split(",")]
    json.dump(rows, open(out_json, "w"))
    print("passes", len(rows))
def fight(out_json, passes=6000):
    """The 5-minute fight of arena_fight.lua with its per-frame route driven per main-loop pass (the pass number plays the frame number), so that lag does not move the game."""
    from nesbuild.build import build_project as bp
    import yaml
    import re
    sys.path.insert(0, str(HARNESS_DIR / "tests"))
    import test_arena_fight as T
    root = Path(tempfile.mkdtemp())
    assert bp(REPO / "games" / "arena", root / "build", arena=True) == 0
    d = root / "build" / "arena-arena"
    src = (HARNESS_DIR / "lua" / "arena_fight.lua").read_text()
    assert src.count("\non_frame(function(f)") == 1 and src.count("    finish()\n    return true") == 1
    src = src.replace("\non_frame(function(f)", "\non_pass(function(f)", 1)
    src = src.replace("    finish()\n    return true", ROUTE_TAIL + "    finish()\n    return true", 1)
    guard = T.unowned((d / "arena-arena.map").read_text())
    pre = (f"local FIGHT_FRAMES = {passes}\nlocal PLACEMENTS = {T.placements()}\nlocal RAPID_ROW = {[w['name'] for w in T.TEMPS].index('rapid_fire')}\nlocal START_HEALTH = {T.START_HEALTH}\n"
           f"local LEAVE_AFTER = {T.LEAVE_AFTER}\nlocal LEAVE_AT = {T.LEAVE_AT}\nlocal POOL = {T.POOL}\nlocal ASTATE_SIZE = 8\nlocal UNOWNED = {{{','.join(str(a) for a in guard)}}}\n")
    r = run_rom(d / "arena-arena.nes", load_symbols(d / "arena-arena.lbl"), pre + ROUTE_HEAD + src, timeout_s=290, allow_lag=True)
    print(r.exit_code, r.failed[:3])
    rows = []
    for k in range(1, int(r.info.get("nchunks", 0)) + 1):
        rows += [x.split(":")[0] + ":0:0:" + x.split(":")[1] for x in r.info[f"c{k}"].split(",")]
    json.dump(rows, open(out_json, "w"))
    print("passes", len(rows))
def compare(fa, fb):
    a, b = json.load(open(fa)), json.load(open(fb))
    print(len(a), len(b))
    names = ["oam", "queue", "hud_nt", "state"]
    bad, first = [0] * 4, [None] * 4
    for i, (x, y) in enumerate(zip(a, b)):
        for k, (u, v) in enumerate(zip(x.split(":"), y.split(":"))):
            if u != v:
                bad[k] += 1
                if first[k] is None:
                    first[k] = i + 1
    print({n: (bad[k], first[k]) for k, n in enumerate(names)})
if __name__ == "__main__":
    {"capture": lambda: capture(sys.argv[2]), "route": lambda: route(sys.argv[2]), "fight": lambda: fight(sys.argv[2]), "compare": lambda: compare(sys.argv[2], sys.argv[3])}[sys.argv[1]]()

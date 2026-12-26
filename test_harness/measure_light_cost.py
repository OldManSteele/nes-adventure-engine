"""Task 28.2, a MEASUREMENT tool (not a test): the cycles of the routines that a light would use to rebuild one Attribute_Table byte, timed in the slice game ROM (`games/dust_and_iron`).
No Engine file is changed. The tool copies `engine/` to a temporary directory, adds one `.export` line to the copy of `stream.s` so that the local labels of the gate redraw path get a label in the label file,
builds the slice with that copy (the 15B1 method: `spike.ENGINE` pointed at a copy) and runs `measure_slice_walk.py` with those routines as --extra.
Usage from the repository root:  .venv/bin/python test_harness/measure_light_cost.py [--room desert --x 330 --frames 300 [--dir 1]] [--vgate --room well --x 112 --y 40 --dir 4 --frames 500]
--toggle-gate: the probe flips the Dynamite Ability bit at passes 330, 345, 360 and 375 so that `gate_update` redraws the desert `blast_gate` four times (the cells of the gate through `gate_redraw`, which uses
attr_addr, slot_of, group_rows, attr_calc and gq: the path of one Attribute byte of a light).
--inject N: from pass 320 (gameplay) the probe appends N one-byte entries a frame to the generic PPU buffer at `frame_begin`, each rewriting an Attribute byte of the nametable with its own current value (no
picture change), the entry format of `ppu_flush`; it reports the NMIs that left entries behind (`ppu_deferred`), the largest backlog in the ring, the frames on which the ring had no room, the lag frames and
the worst NMI. It costs the main loop nothing (the cost of building an entry is the routines above). Every other option is the option of measure_slice_walk.py."""
import re
import shutil
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
EXPORTS = ["attr_calc", "group_rows", "attr_addr", "slot_of", "cell_pal", "cell_mt", "gq", "tile_addr"]
BANK8 = {"gate_redraw", "lc_tile_addr", "lc_attr_addr", "lc_gq"}
def patched_engine() -> Path:
    root = Path(tempfile.mkdtemp(prefix="lightcost"))
    eng = root / "engine"
    shutil.copytree(REPO / "engine", eng)
    src = eng / "src" / "stream.s"
    text = src.read_text()
    missing = [n for n in EXPORTS if not re.search(rf"^{n}:", text, re.M)]
    assert not missing, f"not defined in stream.s: {missing}"
    alias = "".join(f"lc_{n} = {n}\n" for n in EXPORTS)          # unique names: gq, tile_addr and others also exist in other modules, and the label file keeps one address a name
    src.write_text(text.rstrip("\n") + "\n" + alias + ".export " + ", ".join(f"lc_{n}" for n in EXPORTS) + "\n")
    return eng
TOGGLE_LUA = """
-- task 28.2: flip the Dynamite Ability (id 3) so that gate_update calls gate_redraw for the desert blast_gate
local TOGGLE_PASSES = {330, 345, 360, 375}
emu.addMemoryCallback(function()
  for _, n in ipairs(TOGGLE_PASSES) do if p_n == n then wr8(sym('ability_mask'), rd8('ability_mask') ~ 0x08) end end
end, emu.callbackType.exec, sym('frame_begin'))
"""
INJECT_LUA = """
-- task 28.2: N one-byte attribute entries a frame into the generic PPU buffer (entry: length, address high, address low, data)
local INJECT_N = %d
local PPU_MEM = emu.memType.nesPpuMemory
local inj = { written = 0, full = 0, backlog = 0, deferred0 = nil, lag0 = nil, nmi_max = 0, nmi_sum = 0, nmi_n = 0 }
emu.addMemoryCallback(function()
  if p_n >= 320 then
    local d = cycles() - p_nmi_t0 + 6
    if d > inj.nmi_max then inj.nmi_max = d end
    inj.nmi_sum = inj.nmi_sum + d; inj.nmi_n = inj.nmi_n + 1
  end
end, emu.callbackType.exec, sym('nmi_end'))
emu.addMemoryCallback(function()
  if p_n < 320 then return end
  if not inj.deferred0 then inj.deferred0 = rd8('ppu_deferred'); inj.lag0 = rd8('lag_count') end
  local head, tail = rd8('ppu_head'), rd8('ppu_tail')
  local used = (tail - head) & 0x7F
  if used > inj.backlog then inj.backlog = used end
  local base = sym('ppu_buf')
  for k = 1, INJECT_N do
    if ((head - tail - 1) & 0x7F) < 4 then inj.full = inj.full + 1; break end
    local a = 0x23C0 + ((p_n * 7 + k * 5) %% 56)
    local v = emu.read(a, PPU_MEM)
    wr8(base + tail, 1); tail = (tail + 1) & 0x7F
    wr8(base + tail, a >> 8); tail = (tail + 1) & 0x7F
    wr8(base + tail, a & 0xFF); tail = (tail + 1) & 0x7F
    wr8(base + tail, v); tail = (tail + 1) & 0x7F
    inj.written = inj.written + 1
  end
  wr8(sym('ppu_tail'), tail)
end, emu.callbackType.exec, sym('frame_begin'))
local inj_old_dump = PROBE_DUMP
function PROBE_DUMP()
  inj_old_dump()
  info('inj_n', INJECT_N); info('inj_written', inj.written); info('inj_full_frames', inj.full); info('inj_backlog_max_bytes', inj.backlog)
  info('inj_window_nmi_worst', inj.nmi_max); info('inj_window_nmi_mean', inj.nmi_n > 0 and (inj.nmi_sum // inj.nmi_n) or 0); info('inj_deferred_nmis', (rd8('ppu_deferred') - (inj.deferred0 or 0)) & 255); info('inj_lag_frames', (rd8('lag_count') - (inj.lag0 or 0)) & 255)
end
"""
def lua_dir(toggle: bool, inject) -> Path:
    d = Path(tempfile.mkdtemp(prefix="lightlua")) / "lua"
    d.mkdir()
    shutil.copy(HARNESS_DIR / "lua" / "dust_save.lua", d / "dust_save.lua")
    text = (HARNESS_DIR / "lua" / "measure_slice_probe.lua").read_text()
    if toggle:
        text += TOGGLE_LUA
    if inject is not None:
        text += INJECT_LUA % inject
    (d / "measure_slice_probe.lua").write_text(text)
    return d.parent
def main():
    eng = patched_engine()
    from nesbuild import build, spike
    spike.ENGINE = eng
    build.ENGINE = eng
    import measure_slice_walk as msw
    _bank_of = msw.bank_of
    def bank_of(addr, ranges, labels, name):
        b = _bank_of(addr, ranges, labels, name)
        if name in BANK8:                       # BANK7 and BANK8 both start at $8000 (the guess of the label file is bank 7): the redraw code of the game ROM is in BANK8 (stream.s line 1077)
            b = 8
        if name.startswith("lc_"):
            print(f"label {name}: address ${addr:04X}, bank {b}")
        return b
    msw.bank_of = bank_of
    args = sys.argv[1:]
    toggle = "--toggle-gate" in args
    if toggle:
        args.remove("--toggle-gate")
    inject = None
    if "--inject" in args:
        i = args.index("--inject")
        inject = int(args[i + 1])
        del args[i:i + 2]
    if toggle or inject is not None:
        msw.HARNESS_DIR = lua_dir(toggle, inject)
    _run = msw.run_rom
    def run(*a, **k):
        res = _run(*a, **k)
        for key, val in res.info.items():
            if key.startswith("inj_"):
                print(key, val)
        return res
    msw.run_rom = run
    if "--extra" not in args:
        args += ["--extra", ",".join(f"lc_{n}" for n in EXPORTS)]
    sys.argv = ["measure_slice_walk.py"] + args
    print("engine copy:", eng, "(the repository's engine/ is unchanged)")
    msw.main()
if __name__ == "__main__":
    main()

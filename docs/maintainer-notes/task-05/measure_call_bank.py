"""Task 5, DR5: measure the cycles of one bank-wrapped call (`_call_bank`, engine/src/mmc3.s) in the harness ROM.

Run from the repository root:  .venv/bin/python docs/maintainer-notes/task-05/measure_call_bank.py

The ROM boots into the bank stress loop of main.c (`bank0_add(3)` through `_call_bank` on every pass). The Lua script takes the cycle
counter at four points of every call and keeps the sample with the smallest total, which is a call that no NMI or IRQ landed in:
  c0  first instruction of `_call_bank`          (the caller's `jsr _call_bank` is 6 cycles before it)
  c1  first instruction of the callee            (bank switched, arguments restored)
  c2  the instruction after the callee's `rts`   (inside `_call_bank`)
  c3  the instruction after the caller's `jsr`   (the wrapper has returned)
The wrapper's own cost is (c1 - c0) + (c3 - c2); the callee's body is c2 - c1.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "build_tool"))
sys.path.insert(0, str(ROOT / "test_harness"))

from harness.runner import run_rom            # noqa: E402
from harness.symbols import load_symbols     # noqa: E402
from nesbuild.spike import build_spike       # noqa: E402

LUA = """
local CB = sym("_call_bank")
local AFTER_CALLEE = CB + 0x19      -- `sta tmp1` after `jsr @call`
local best, cur = nil, nil
local hooked = {}
local function ret_addr()
  local sp = emu.getState()["cpu.sp"]
  return rd8(0x100 + ((sp + 1) % 256)) + rd8(0x100 + ((sp + 2) % 256)) * 256 + 1
end
emu.addMemoryCallback(function()
  cur = { c0 = cycles() }
  local r = ret_addr()
  cur.ret = r
  if not hooked[r] then
    hooked[r] = true
    emu.addMemoryCallback(function()
      if cur and cur.c2 and not cur.c3 then
        cur.c3 = cycles()
        local total = cur.c3 - cur.c0
        if not best or total < best.c3 - best.c0 then best = cur end
        cur = nil
      end
    end, emu.callbackType.exec, r)
  end
end, emu.callbackType.exec, CB)
emu.addMemoryCallback(function() if cur and not cur.c1 then cur.c1 = cycles() end end, emu.callbackType.exec, sym("_bank0_add"))
emu.addMemoryCallback(function() if cur and cur.c1 and not cur.c2 then cur.c2 = cycles() end end, emu.callbackType.exec, AFTER_CALLEE)
at_frame(30, function()
  if best then
    info("call_bank_entry", best.c1 - best.c0)
    info("call_bank_callee", best.c2 - best.c1)
    info("call_bank_exit", best.c3 - best.c2)
    info("call_bank_total", best.c3 - best.c0)
  end
  finish()
end)
"""


def main() -> int:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        out = build_spike(Path(tmp))
        result = run_rom(out.rom, load_symbols(out.label_file), LUA, timeout_s=120)
    info = {k: v for k, v in result.info.items() if k.startswith("call_bank")}
    print(info or result.output[-1500:])
    return 0 if info else 1


if __name__ == "__main__":
    raise SystemExit(main())

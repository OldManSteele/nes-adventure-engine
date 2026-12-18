"""Task 13A.4 part B: the Engine's Save_Slot code (engine/src/save.c; R52.1 to R52.5, R52.8, R52.9; design 5.9). The reference layout is build_tool/nesbuild/save.py.
The ROM is test_flow.py's (`nesbuild build <copy of games/checkpoint_world> --flow`); the harness calls the Save_Slot code through flow_probe (operation 31): wp_a 0xF0 save_read_slot,
0xF1 save_write, 0xF2 save_load, 0xF3 save_erase (wp_result is the return value). The Save_Slot is read and written at $6000 (the only thing in the PRG-RAM).
Checks: the bytes the Engine writes equal the reference write_record (three writes alternate the records, counter + 1); a write then a load restores the Flag_Bitfield, the Ability_Mask,
the Item_Ammo, the maximum Health, the Main_Weapon and the Respawn_Location (round trip), with lives at the starting lives, Health at the maximum and no Temporary_Weapon; a wrong checksum
is ignored; the newer counter wins across the wrap-around; an erased slot has no valid record and a load changes nothing; every CPU write of a write call is in the older record, in order,
checksum last; a cut after every byte leaves a slot that the Engine loads as the old or the new state; one write call costs less than a frame and no NMI runs the code; nothing outside a
write call writes the PRG-RAM.
Long tests: none (two runs of a few hundred probe frames)."""
from __future__ import annotations
import random
import pytest
from harness import run_rom
from nesbuild import save
from nesbuild.build import BuildContext, stage_load
from test_combat_world_probe import emulator
from test_flow import Built, Run, START, START_POS
from test_world import Step, lua_steps, parse_records
SLOT = 0x6000
READ, WRITE, LOAD, ERASE = 0xF0, 0xF1, 0xF2, 0xF3
FRAME_CYCLES = 29780
WPN_NONE = 0xFF
START_LIVES = 3                     # games/checkpoint_world starting_state.yaml has no lives: the default
# Put after the `local k` of LUA and before its handlers, so these handlers run before its wp_after handler ends the run: the cycles of each save_write (to the wp_after after it, an
# upper bound), an NMI inside one, and every CPU write to $6000 to $7FFF with the step that made it. The PC callback fires for any bank at that address, so it checks that bank 7 is
# mapped at $8000. The `put` below shadows LUA's for the handlers that follow: a harness write to $6000 to $7FFF goes into the save RAM directly (a CPU write is refused while the
# Engine keeps the PRG-RAM write protected, and it is not a CPU write of the Engine).
EXTRA = """
local cpu_put = put
local function put(s)
  local a = sym(s[1]) + s[2]
  if a < 0x6000 or a > 0x7FFF then return cpu_put(s) end
  local v, n = s[3], s[4]
  v = v % (1 << (8 * n))
  for i = 0, n - 1 do emu.write(a - 0x6000 + i, v % 256, emu.memType.nesSaveRam); v = v // 256 end
end
local sv_t0, sv_armed, sv_nmi, sv_cyc, sv_log = 0, false, false, {}, {}
on_exec("_save_write", function() if emu.read(sym("bank_r6"), emu.memType.nesMemory) == 7 then sv_t0 = cycles(); sv_armed = true; sv_nmi = false end end)
on_exec("nmi", function() if sv_armed then sv_nmi = true end end)
on_exec("wp_after", function()
  if sv_armed then sv_cyc[#sv_cyc + 1] = string.format("%d:%s", cycles() - sv_t0, sv_nmi and "n" or "-"); sv_armed = false end
  if k + 1 == #STEPS then info("save_cycles", table.concat(sv_cyc, ",")); info("save_log", table.concat(sv_log, ",")) end
end)
emu.addMemoryCallback(function(a, v) sv_log[#sv_log + 1] = string.format("%d:%04x:%02x", k, a, v) end, emu.callbackType.write, 0x6000, 0x7FFF)
"""
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("saveworld")
    b = Built(root)
    ctx = BuildContext(project=(root / "checkpoint_world").resolve(), out_dir=root)
    stage_load(ctx)
    b.layout = save.layout_of(ctx.models, ctx.rooms)
    b.maxima = tuple(save.special_ammo_maxima(ctx.models))
    b.sym = {**b.sym, "sv_slot": SLOT}
    return b
def reads(layout):
    return [("sv_slot", 0, layout.slot_size), ("collected_flags", 0, 32), ("defeated_flags", 0, 4), ("ability_mask", 0, 2), ("wpn_ammo", 0, 6), ("player_health_max", 0, 1),
            ("wpn_main", 0, 1), ("rs_room", 0, 1), ("rs_x", 0, 2), ("rs_y", 0, 2), ("lives", 0, 1), ("ph_health", 0, 1), ("wpn_tmp_type", 0, 1), ("wp_result", 0, 1)]
def run(b, steps):
    script = lua_steps(steps, reads(b.layout))
    assert script.count("local out = {}\n") == 1
    script = script.replace("local out = {}\n", "local out = {}\n" + EXTRA)
    result = run_rom(b.rom, b.sym, script, timeout_s=300, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    recs = parse_records(result.info["records"], reads(b.layout))
    cyc = [(int(c.split(":")[0]), c.split(":")[1] == "n") for c in result.info["save_cycles"].split(",") if c]
    log = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(e.split(":"))) for e in result.info["save_log"].split(",") if e]
    return recs, cyc, log
def slot_of(b, rec):
    return rec["sv_slot"].to_bytes(b.layout.slot_size, "little")
def values(b, rnd, seq=0):
    """Random values of the saved RAM state (sizes of the layout; the Item_Ammo within the Engine's 6 bytes)."""
    s = b.layout.sizes
    return save.SaveValues(seq, bytes(rnd.randrange(256) for _ in range(s["flags"])), bytes(rnd.randrange(256) for _ in range(s["abilities"])),
                           tuple(rnd.randrange(256) for _ in range(s["ammo"])), rnd.randrange(1, 256), b.maxima, rnd.randrange(4),
                           rnd.randrange(4), rnd.randrange(0x10000), rnd.randrange(0x10000))
def ram_writes(b, v):
    """Harness writes that put the values `v` into the RAM variables."""
    c = b.layout.collected_bytes
    out = [("collected_flags", i, x, 1) for i, x in enumerate(v.flags[:c])] + [("defeated_flags", i, x, 1) for i, x in enumerate(v.flags[c:])]
    out += [("ability_mask", i, x, 1) for i, x in enumerate(v.abilities)] + [("wpn_ammo", i, x, 1) for i, x in enumerate(v.ammo)]
    return out + [("player_health_max", 0, v.max_health, 1), ("wpn_main", 0, v.wpn_main, 1), ("rs_room", 0, v.rs_room, 1), ("rs_x", 0, v.rs_x, 2), ("rs_y", 0, v.rs_y, 2)]
def slot_writes(image):
    return [("sv_slot", i, x, 1) for i, x in enumerate(image)]
def call(s, op, *w):
    return s.add(Step(31, [*w, ("wp_a", 0, op, 1)]))
def junk(s, b):
    """Other values in every saved variable, one life, Health 1 and a Temporary_Weapon: a load must replace all of them."""
    return s.write(*ram_writes(b, values(b, random.Random(99))), ("lives", 0, 1, 1), ("ph_health", 0, 1, 1), ("wpn_tmp_type", 0, 0, 1))
def ram_state(b, rec):
    """The saved part of the RAM as SaveValues (seq 0, max_ammo of the layout)."""
    c, s = b.layout.collected_bytes, b.layout.sizes
    flags = rec["collected_flags"].to_bytes(32, "little")[:c] + rec["defeated_flags"].to_bytes(4, "little")[:s["flags"] - c]
    return save.SaveValues(0, flags, rec["ability_mask"].to_bytes(2, "little")[:s["abilities"]], tuple(rec["wpn_ammo"].to_bytes(6, "little")[:s["ammo"]]),
                           rec["player_health_max"], b.maxima, rec["wpn_main"], rec["rs_room"], rec["rs_x"], rec["rs_y"])
def no_seq(v):
    return save.SaveValues(0, v.flags, v.abilities, v.ammo, v.max_health, v.max_ammo, v.wpn_main, v.rs_room, v.rs_x, v.rs_y)
@pytest.fixture(scope="module")
def script(built):
    b, rnd = built, random.Random(1304)
    s, k = Run(b), {}
    s.load(START, *START_POS)
    s.new_game(START, *START_POS)
    k["erase0"] = call(s, ERASE)
    k["read0"] = call(s, READ)
    junk(s, b)
    k["load0"] = call(s, LOAD)                              # no valid record: nothing changes
    k["v"] = [values(b, rnd) for _ in range(3)]
    k["w"] = []
    for v in k["v"]:                                        # three writes: record 0 (counter 1), record 1 (2), record 0 (3)
        s.write(*ram_writes(b, v))
        k["w"].append(call(s, WRITE))
    k["read3"] = call(s, READ)
    junk(s, b)
    k["load3"] = call(s, LOAD)
    lay = b.layout
    a, z = values(b, rnd, 0xFFFF), values(b, rnd, 0x0000)  # the wrap-around: 0 is newer than 65535
    image = save.encode(lay, a) + save.encode(lay, z)
    s.write(*slot_writes(image))
    junk(s, b)
    k["wrap"] = call(s, LOAD)
    bad = bytearray(image)
    bad[2 * lay.record_size - 1] ^= 0x01                    # record 1's checksum wrong: record 0 is used
    s.write(*slot_writes(bad))
    junk(s, b)
    k["bad"] = call(s, LOAD)
    s.write(("sv_slot", 0, 0x12, 1))                        # record 0 changed (its counter byte was $FF): both wrong
    k["none"] = call(s, READ)
    k["wrap_values"] = (a, z)
    k["erase1"] = call(s, ERASE)
    k["read_erased"] = call(s, READ)
    k["frames"] = s.frames(30)                              # play frames: nothing writes the PRG-RAM outside a write call
    recs, cyc, log = run(b, s.steps)
    return k, recs, cyc, log
@emulator
def test_the_engine_writes_the_reference_record_to_the_older_record(built, script):
    k, recs, _cyc, _log = script
    prev = slot_of(built, recs[k["read0"]])
    for i, (v, w) in enumerate(zip(k["v"], k["w"])):
        now = slot_of(built, recs[w])
        assert now == save.write_record(built.layout, prev, v), i
        assert save.read_slot(built.layout, now)[0] == i % 2 and save.read_slot(built.layout, now)[1].seq == i + 1
        prev = now
    assert recs[k["read3"]]["wp_result"] == 1
@emulator
def test_a_write_then_a_load_restores_the_saved_state(built, script):
    k, recs, _cyc, _log = script
    r = recs[k["load3"]]
    assert r["wp_result"] == 1
    assert ram_state(built, r) == no_seq(k["v"][-1])                                            # R52.9: the last write is restored
    assert r["lives"] == START_LIVES and r["ph_health"] == r["player_health_max"] and r["wpn_tmp_type"] == WPN_NONE
    c = built.layout.collected_bytes
    assert r["collected_flags"] >> (8 * c) == 0                                                 # the flag bytes the record does not hold are clear (a New Game's)
    assert r["wpn_main"] == k["v"][-1].wpn_main                                                 # the saved Main_Weapon, not the Starting_State's
@emulator
def test_no_valid_record_reads_none_and_a_load_changes_nothing(built, script):
    k, recs, _cyc, _log = script
    assert recs[k["read0"]]["wp_result"] == 0 and recs[k["read_erased"]]["wp_result"] == 0 and recs[k["none"]]["wp_result"] == 0
    assert recs[k["erase1"]]["sv_slot"] == 0 and recs[k["erase0"]]["sv_slot"] == 0
    before, after = recs[k["load0"] - 1], recs[k["load0"]]
    assert after["wp_result"] == 0
    assert {n: after[n] for n in before if n not in ("wp_result", "cycles")} == {n: before[n] for n in before if n not in ("wp_result", "cycles")}
@emulator
def test_the_newer_counter_wins_across_the_wrap_and_a_wrong_checksum_is_ignored(built, script):
    k, recs, _cyc, _log = script
    a, z = k["wrap_values"]
    assert recs[k["wrap"]]["wp_result"] == 1 and ram_state(built, recs[k["wrap"]]) == no_seq(z)
    assert recs[k["bad"]]["wp_result"] == 1 and ram_state(built, recs[k["bad"]]) == no_seq(a)
@emulator
def test_a_write_call_writes_the_older_record_in_order_checksum_last_within_a_frame(built, script):
    k, recs, cyc, log = script
    n = built.layout.record_size
    quiet = [c for c, nmi in cyc if not nmi]                                                    # the calls that no NMI interrupted (an NMI's own cycles are not the write's)
    assert len(cyc) == 3 and quiet, cyc
    assert max(quiet) < FRAME_CYCLES, cyc                                                       # R52.5: one call adds less than one frame
    engine_steps = set(k["w"]) | {k["erase0"], k["erase1"]}
    assert {step for step, _a, _v in log} <= engine_steps                                       # nothing else writes the PRG-RAM (the harness writes are not CPU writes)
    for i, w in enumerate(k["w"]):
        addrs = [a for step, a, _v in log if step == w]
        base = SLOT + (i % 2) * n
        assert addrs == list(range(base, base + n)), i                                          # payload first, the checksum (the last 2 bytes) last
@emulator
def test_a_cut_after_every_byte_leaves_the_old_or_the_new_state(built):
    """R52.8: the slot after record 0 (counter 1, state `old`) and the first k bytes of the write of `new` to record 1, for every k; the Engine loads `old` until the checksum is complete."""
    b, rnd = built, random.Random(5208)
    lay = b.layout
    old, new = values(b, rnd), values(b, rnd)
    before = save.write_record(lay, bytes(lay.slot_size), old)
    after = save.write_record(lay, before, new)
    s, idx = Run(b), []
    s.load(START, *START_POS)
    s.new_game(START, *START_POS)
    for cut in range(lay.record_size + 1):
        image = after[:lay.record_size + cut] + before[lay.record_size + cut:]
        s.write(*slot_writes(image))
        junk(s, b)
        idx.append(call(s, LOAD))
    recs, _cyc, _log = run(b, s.steps)
    for cut, i in enumerate(idx):
        want = new if cut == lay.record_size else old
        assert recs[i]["wp_result"] == 1 and ram_state(b, recs[i]) == no_seq(want), cut
@emulator
def test_a_corrupt_newest_record_is_ignored_at_every_offset_and_two_corrupt_records_read_none(built):
    """R52.2, R52.3: the slot holds the older record 0 (counter 1, `old`) and the newest record 1 (counter 2, `new`). For every offset of the newest record (all of them, the checksum included) one flipped
    byte makes the Engine load `old`; with that flip and one in the older record too, read returns none and a load changes nothing (the junk stays)."""
    b, rnd = built, random.Random(5203)
    lay = b.layout
    n = lay.record_size
    old, new = values(b, rnd), values(b, rnd)
    good = save.write_record(lay, save.write_record(lay, bytes(lay.slot_size), old), new)
    assert save.read_slot(lay, good)[1].seq == 2
    s, single, both = Run(b), [], []
    s.load(START, *START_POS)
    s.new_game(START, *START_POS)
    for off in range(n):
        bad = bytearray(good)
        bad[n + off] ^= 0x81                                    # one byte of the newest record
        s.write(*slot_writes(bytes(bad)))
        junk(s, b)
        single.append(call(s, LOAD))
        bad[(off * 7) % n] ^= 0x81                              # and one byte of the older record (another offset each time)
        s.write(*slot_writes(bytes(bad)))
        junk(s, b)
        before = len(s.steps) - 1
        both.append((call(s, READ), before, call(s, LOAD)))
    recs, _cyc, _log = run(b, s.steps)
    assert len(single) == n and n > 20
    for off, i in enumerate(single):
        assert recs[i]["wp_result"] == 1 and ram_state(b, recs[i]) == no_seq(old), off
    for off, (rd, before, ld) in enumerate(both):
        assert recs[rd]["wp_result"] == 0, off
        assert recs[ld]["wp_result"] == 0, off
        keep = lambda r: {k: v for k, v in r.items() if k not in ("wp_result", "cycles")}
        assert keep(recs[ld]) == keep(recs[before]), off

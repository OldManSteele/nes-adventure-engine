"""Task 11.1 parts B and C: the Boss_Slot, the Defeated_Flags and the Boss lifecycle (engine/src/boss.c, engine/include/boss.h; R31.1 to R31.4, R31.12, R32.3, R33.3; design 5.7).
The ROM is the Boss test ROM of games/boss_probe (`nesbuild build games/boss_probe --boss-probe`): the combat probe ROM plus boss.c (-D BOSS). Probe ops: 40 boss_new_game, 41 boss_spawn(def cp_a, x cp_x,
y cp_y, Defeated_Flag index cp_b), 42 boss_frame, 43 cp_r = flag_get(cp_a), 44 flag_set(cp_a), 45 boss_defeat. The harness counts the calls of the stub boss_reward_hook in cp_n (a Lua hook, the
probe leaves cp_n alone). Expected values come from games/boss_probe/config/bosses.yaml (Health 20, Armor_Level 1, title card 30 frames), not from the ROM.
Part C (the damage connection, at the end of the file) uses the combat probe ops 14, 20, 22, 23 with target TGT_BOSS (the pool size) and the stub boss_on_hit, which counts in boss_reserve[0].
Parts D and E (the end of the file): op 38 with cp_b = 1 is room_load(cp_a) (Room 0 `start` is the Boss Room, Room 2 `hub` has none). Parts F and G (Boss bar, probe) have their own tests later. Long tests: none (scripts of at most about 90 probe steps)."""
from __future__ import annotations
import re
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import test_combat as tc
from test_combat import Step, emulator
PROJECT = tc.REPO / "games" / "boss_probe"
BOSS = yaml.safe_load((PROJECT / "config" / "bosses.yaml").read_text())["bosses"][0]
OP_NEW, OP_SPAWN, OP_FRAME, OP_GET, OP_SET, OP_DEFEAT, OP_CARD_SEEN, OP_CARD_MARK = 40, 41, 42, 43, 44, 45, 46, 47
BS_CARD = 2
LC_DESPAWNED, LC_SPAWNING, LC_ACTIVE = 0, 1, 2
BF_VULNERABLE = 1
PH_ST_IN_TRANSITION = 8
REFUSED = 0xFF
X, Y = 400, 160
SLOT = [("boss_state", 1), ("boss_def", 1), ("boss_health", 1), ("boss_x", 2), ("boss_y", 2), ("boss_flags", 1), ("boss_timer", 1), ("boss_hit", 1), ("boss_armor", 1),
        ("boss_flag_idx", 1), ("boss_bar_value", 1), ("boss_reserve", 51), ("defeated_flags", 4), ("boss_seen", 1), ("boss_seen_flags", 4), ("cp_r", 1), ("cp_n", 1), ("enemy_pool_size", 1), ("proj_kind", 4), ("__sfx", 2), ("__deflect", 5),
        ("tr_sealed", 1), ("boss_mu_req", 1), ("boss_mu_seq", 1), ("boss_mu_song", 1), ("boss_victory_seq", 1)]
HOOK_LUA = 'on_exec("boss_reward_hook", function() if rd8("bank_r6") == 4 then wr8("cp_n", (rd8("cp_n") + 1) % 256) end end)\n'     # counts the calls of the stub in cp_n; only with bank 4 mapped (the other $8000 banks have code at the same address; the address of the stub moves with the layout)
class Built:
    def __init__(self, root):
        assert build_project(PROJECT, root / "build", boss=True) == 0
        out = root / "build" / "boss_probe-boss"
        self.rom = out / "boss_probe-boss.nes"
        self.sym = load_symbols(out / "boss_probe-boss.lbl")
        self.map = (out / "boss_probe-boss.map").read_text()
        header = self.rom.read_bytes()[:16]
        self.table_prg = (header[4] * 2 - 2) * 8192 + (self.sym["boss_table"] - 0xC000)      # the PRG offset of boss_table (fixed bank $C000 to $DFFF, the second last 8 KB bank)
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("boss"))
def lua_steps(steps, table_prg=0):
    def lw(w):
        return "{" + ",".join((f'"{x}"' if isinstance(x, str) else str(x)) for x in w) + "}"
    items = [f"{{op={s.op}, a={s.a}, b={s.b}, w={{" + ",".join(lw(w) for w in s.w) + "}}" for s in steps]
    reads = "{" + ",".join(f'{{"{n}",0,{c}}}' for n, c in SLOT) + "}"
    ents = "{" + ",".join(f'"{e}"' for e in ["_boss_frame"]) + "}"
    # the Boss table is in the PRG ROM of the fixed bank, like the Enemy table: the script patches the ROM image (BOSS_TABLE_PRG) for a deflect sound
    lua = tc.LUA.replace('  if s[1] == "enemy_table" then', '  if s[1] == "boss_table" then\n    for i = 0, s[4] - 1 do emu.write(BOSS_TABLE_PRG + s[2] + i, s[3] % 256, emu.memType.nesPrgRom) end\n    return\n  end\n  if s[1] == "enemy_table" then', 1)
    return f"ENEMY_TABLE_PRG = 0\nBOSS_TABLE_PRG = {table_prg}\n" + HOOK_LUA + "STEPS = {\n" + ",\n".join(items) + "\n}\nREADS = " + reads + "\nENTRIES = " + ents + "\n" + lua
def parse(text):
    size = sum(c for _, c in SLOT)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        row, at = {}, 0
        for name, count in SLOT:
            raw = data[at:at + count]
            row[name] = list(raw) if name in ("boss_reserve", "defeated_flags", "boss_seen_flags", "proj_kind", "__deflect") else int.from_bytes(raw, "little")
            at += count
        row["cycles"] = int(rec[2 * size:], 16)
        out.append(row)
    return out
def play(b, steps, timeout_s=200):
    result = run_rom(b.rom, b.sym, lua_steps(steps, b.table_prg), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["steps"]) == len(steps)
    return parse(result.info["records"])
class Script:
    def __init__(self):
        self.steps: list[Step] = []
    def add(self, op, a=0, b=0, w=()):
        self.steps.append(Step(op, a, b, list(w)))
        return len(self.steps) - 1
    def spawn(self, d=0, x=X, y=Y, flag=0):
        return self.add(OP_SPAWN, d, flag, w=[("cp_x", 0, x, 2), ("cp_y", 0, y, 2)])
    def frames(self, n, w=()):
        return [self.add(OP_FRAME, w=w if i == 0 else ()) for i in range(n)]
FRAMES = BOSS["title_card_frames"]
HB_W, HB_H = 10, 22         # the Boss hitbox of the table row: the hitbox size of sprite `giant` (config/sprites.yaml; task 11.2 part A, plan Q1)
@pytest.fixture(scope="module")
def run(built):
    s = Script()
    r = {}
    r["new"] = s.add(OP_NEW, w=[("ph_state", 0, 0, 1), ("ph_paused", 0, 0, 1), ("cp_n", 0, 0, 1)])
    r["spawn"] = s.spawn()
    r["again"] = s.spawn(x=7, y=9, flag=3)                          # the slot is in use: refused, nothing changes
    r["frame1"] = s.frames(1)[0]
    r["held"] = s.frames(2, w=[("ph_state", 0, PH_ST_IN_TRANSITION, 1)])      # a Room_Transition: no update
    r["paused"] = s.frames(1, w=[("ph_state", 0, 0, 1), ("ph_paused", 0, 1, 1)])
    r["resume"] = s.frames(1, w=[("ph_paused", 0, 0, 1)])
    r["last_spawning"] = s.frames(FRAMES - 3)[-1]                    # 2 frames ran before: the timer reads 1 on the last spawning frame
    r["active"] = s.frames(1)[0]                                     # the timer reached 0: the title card is over
    r["more"] = s.frames(3)[-1]
    r["flag0"] = s.add(OP_GET, 0)
    r["set5"] = s.add(OP_SET, 5)
    r["get5"] = s.add(OP_GET, 5)
    r["get4"] = s.add(OP_GET, 4)
    r["get6"] = s.add(OP_GET, 6)
    r["set31"] = s.add(OP_SET, 31)
    r["get31"] = s.add(OP_GET, 31)
    r["set8"] = s.add(OP_SET, 8)
    r["defeat"] = s.add(OP_DEFEAT, w=[("cp_n", 0, 0, 1)])
    r["defeat2"] = s.add(OP_DEFEAT)                                  # nothing in the slot: no second call of the hook, no second flag
    r["bad_def"] = s.spawn(d=9)                                      # no such definition, with the slot free
    r["respawn"] = s.spawn(flag=1)                                   # the slot is free again
    r["newgame"] = s.add(OP_NEW)
    r["afterspawn"] = s.spawn()                                      # new game empties the slot too
    return r, play(built, s.steps)
def test_spawn_creates_the_boss_in_the_spawning_state_with_full_health_and_the_title_card_timer(run, built):
    r, rec = run
    s = rec[r["spawn"]]
    assert s["cp_r"] == 1
    assert s["boss_state"] >> 5 == LC_SPAWNING and s["boss_state"] & 31 == 0
    assert (s["boss_def"], s["boss_x"], s["boss_y"], s["boss_flag_idx"]) == (0, X, Y, 0)
    assert s["boss_timer"] == BOSS["title_card_frames"]
    assert s["boss_armor"] == BOSS["armor"]
    # task 11.2 part B: boss_init fills the Phase_Runner bytes of the reserve (boss.h BRS_*): phase 0, its speed, the phase table address, the phase count and the table hitbox; the rest is 0
    t = built.sym["boss_phase_table"]
    phases = BOSS["params"]["phases"]
    assert s["boss_hit"] == 0 and s["boss_reserve"] == [0, 0, 0, 0, phases[0]["speed"], t & 255, t >> 8, len(phases), HB_W, HB_H] + [0] * 41
def test_the_boss_has_full_health_and_the_bar_value_starts_at_it(run):
    r, rec = run
    s = rec[r["spawn"]]
    assert s["boss_health"] == BOSS["health"] == 20
    assert s["boss_bar_value"] == BOSS["health"]
def test_boss_vulnerable_is_set_at_the_spawn(run):
    r, rec = run
    assert rec[r["spawn"]]["boss_flags"] & BF_VULNERABLE
    assert rec[r["spawn"]]["boss_flags"] == BF_VULNERABLE
def test_a_second_spawn_while_the_slot_is_in_use_is_refused_and_changes_nothing(run):
    r, rec = run
    again, first = rec[r["again"]], rec[r["spawn"]]
    assert again["cp_r"] == REFUSED
    assert {k: v for k, v in again.items() if k not in ("cp_r", "cycles")} == {k: v for k, v in first.items() if k not in ("cp_r", "cycles")}
def test_a_boss_definition_that_does_not_exist_is_refused(run):
    r, rec = run
    assert rec[r["bad_def"]]["cp_r"] == REFUSED
def test_the_boss_stays_spawning_for_the_title_card_frames_and_is_then_active_with_behavior_0(run):
    r, rec = run
    assert rec[r["frame1"]]["boss_timer"] == FRAMES - 1 and rec[r["frame1"]]["boss_state"] >> 5 == LC_SPAWNING
    assert rec[r["last_spawning"]]["boss_state"] >> 5 == LC_SPAWNING and rec[r["last_spawning"]]["boss_timer"] == 1
    a = rec[r["active"]]
    assert a["boss_state"] == LC_ACTIVE << 5
    assert a["boss_health"] == BOSS["health"] and a["boss_flags"] == BF_VULNERABLE
    assert rec[r["more"]]["boss_state"] == LC_ACTIVE << 5 and rec[r["more"]]["boss_health"] == BOSS["health"]      # the Archetype update is a stub
def test_no_update_during_a_room_transition_or_a_pause(run):
    r, rec = run
    before = rec[r["frame1"]]["boss_timer"]
    for i in r["held"] + r["paused"]:
        assert rec[i]["boss_timer"] == before and rec[i]["boss_state"] >> 5 == LC_SPAWNING
    assert rec[r["resume"][0]]["boss_timer"] == before - 1
def test_flag_set_and_get(run):
    r, rec = run
    assert rec[r["flag0"]]["cp_r"] == 0 and rec[r["flag0"]]["defeated_flags"] == [0, 0, 0, 0]
    assert rec[r["set5"]]["defeated_flags"] == [0x20, 0, 0, 0]
    assert [rec[r[k]]["cp_r"] for k in ("get5", "get4", "get6")] == [1, 0, 0]
    assert rec[r["set31"]]["defeated_flags"] == [0x20, 0, 0, 0x80]
    assert rec[r["get31"]]["cp_r"] == 1
    assert rec[r["set8"]]["defeated_flags"] == [0x20, 0x01, 0, 0x80]
def test_the_stub_reward_hook_is_called_once_by_the_defeat_and_the_defeat_sets_the_flag_and_frees_the_slot(run):
    r, rec = run
    d = rec[r["defeat"]]
    assert d["cp_n"] == 1
    assert d["boss_state"] == 0
    assert d["defeated_flags"][0] & 1                                # the Defeated_Flag index of the Room (0)
    assert rec[r["defeat2"]]["cp_n"] == 1 and rec[r["defeat2"]]["defeated_flags"] == d["defeated_flags"]
def test_a_new_game_clears_every_defeated_flag_and_the_slot(run):
    r, rec = run
    assert rec[r["respawn"]]["cp_r"] == 1 and rec[r["respawn"]]["boss_flag_idx"] == 1
    n = rec[r["newgame"]]
    assert n["defeated_flags"] == [0, 0, 0, 0] and n["boss_state"] == 0 and n["boss_seen"] == 0 and n["boss_seen_flags"] == [0, 0, 0, 0]
    assert rec[r["afterspawn"]]["cp_r"] == 1
def test_the_boss_slot_is_64_bytes_and_the_boss_code_links_into_bank_4_only(built):
    # BSS of boss.o: the 64 bytes of the slot, boss_bar, boss_seen, the 4 per-Boss card bits (boss_seen_flags), the 4 Defeated_Flag bytes, the 4 audio hook bytes (boss_mu_req, _seq, _song, boss_victory_seq) and the test-ROM stand-in tr_sealed
    mod = re.search(r"^boss\.o:\n((?:    .*\n)+)", built.map, re.M).group(1)
    sizes = {m.group(1): int(m.group(2), 16) for m in re.finditer(r"^    (\w+)\s+Offs=\w+\s+Size=(\w+)", mod, re.M)}
    assert set(sizes) == {"BSS", "BANK4"}
    assert sizes["BSS"] == 64 + 2 + 4 + 4 + 4 + 1

# ------------------------------------------------------------------------------------------------ part C: the damage connection (combat.s, R31.11, R31.12, R31.15, R33.1 to R33.4)
# Target TGT_BOSS (= the pool size, 4 in this ROM) is the Boss_Slot. Probe ops: 14 proj_init, 20 apply_player_damage_to_target(cp_a target, cp_b Weapon, cp_src), 22 proj_hit_targets, 23 the frame
# of the main loop; the Boss hitbox is HB_W x HB_H from the origin (the table row, task 11.2 part D; it was 32 x 32 before).
TGT_BOSS = 4
HIT_NONE, HIT_DAMAGE, HIT_DEFLECT, HIT_KILL = 0, 1, 2, 3
LC_STUNNED, LC_KNOCKED_BACK, LC_DYING = 3, 4, 5
OP_PINIT, OP_APPLY, OP_HITS, OP_DFRAME = 14, 20, 22, 23
# Weapon ids; damage 2 / 3 (Armor_Piercing_Level 1) / 3 (0). The Temporary_Weapon rows are those of boss_probe (task 13A.8: combat_probe has one more, armor_piercing_ammo, so tc.BUCKSHOT is not this ROM's row)
_TEMPS = sorted(w["name"] for w in yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())["temporary_weapons"])
PISTOL, BUCKSHOT, BLADE = tc.PISTOL, tc.N + _TEMPS.index("buckshot"), tc.BLADE
DEFLECT_SOUND = 3                                                      # patched into the Boss table row (BR_DEFLECT = 5): the request is the effect index + 1
BX, BY = 100, 60
def setup(s, state=LC_ACTIVE, vuln=1, armor=0, health=None, sound=None):
    w = [("boss_state", 0, state << 5, 1), ("boss_flags", 0, BF_VULNERABLE if vuln else 0, 1), ("boss_armor", 0, armor, 1)]
    if health is not None:
        w.append(("boss_health", 0, health, 1))
    if sound is not None:
        w.append(("boss_table", 1 + BR_DEFLECT_ROW, sound, 1))
    return s.add(0, w=w)
BR_DEFLECT_ROW = 5
def bullet(s, x=BX + 3, y=BY + 10):        # inside the HB_W x HB_H table hitbox
    return s.add(0, w=[("proj_kind", 0, tc.KIND["bullet"], 1), ("proj_age", 0, 0, 1), ("proj_xlo", 0, (x * 16) & 255, 1), ("proj_xhi", 0, (x * 16) >> 8, 1), ("proj_ylo", 0, (y * 16) & 255, 1),
                         ("proj_yhi", 0, (y * 16) >> 8, 1), ("proj_vx", 0, 0, 1), ("proj_vy", 0, 0, 1), ("proj_owner", 0, PISTOL, 1)])
def apply(s, weapon):
    return s.add(OP_APPLY, TGT_BOSS, weapon, w=[("cp_src", 0, 300, 2)])
@pytest.fixture(scope="module")
def dmg(built):
    s = Script()
    r = {}
    s.add(OP_NEW, w=[("ph_state", 0, 0, 1), ("ph_paused", 0, 0, 1), ("cp_n", 0, 0, 1)])
    s.add(OP_PINIT)
    r["spawn"] = s.spawn(x=BX, y=BY)
    # spawning: no hit lands (R31.12)
    r["sp_apply"] = apply(s, BUCKSHOT)
    bullet(s)
    r["sp_proj"] = s.add(OP_HITS)
    s.add(0, w=[("proj_kind", 0, 0, 1)])
    # active and vulnerable: the full damage, the on-hit function once, no reaction started
    setup(s)
    r["hit"] = apply(s, PISTOL)
    bullet(s)
    r["hit_proj"] = s.add(OP_HITS)
    bullet(s, BX + 200, BY)                                         # misses the Boss: the projectile lives on
    r["miss"] = s.add(OP_HITS)
    s.add(0, w=[("proj_kind", 0, 0, 1)])
    # Boss_Vulnerable_Flag clear: a deflect with the deflect sound of the table, nothing else changes
    setup(s, vuln=0, sound=DEFLECT_SOUND)
    r["nv_apply"] = apply(s, BUCKSHOT)
    bullet(s)
    r["nv_proj"] = s.add(OP_HITS)
    # the flag set again; stunned and knocked_back Bosses can be hit, and keep their state
    r["stun"] = (setup(s, state=LC_STUNNED, health=20), apply(s, PISTOL))[1]
    r["knock"] = (setup(s, state=LC_KNOCKED_BACK, health=20), apply(s, PISTOL))[1]
    # Armor_Level 1: the pistol (Armor_Piercing_Level 0) is deflected, the buckshot (1) damages
    setup(s, armor=1, health=20)
    r["ar_low"] = apply(s, PISTOL)
    r["ar_ok"] = apply(s, BUCKSHOT)
    # Health to 0: dying, no on-hit call, no Hit_Reaction; a dying Boss takes no more hits
    r["pre_kill"] = setup(s, health=2)
    r["kill"] = apply(s, PISTOL)
    r["after_kill"] = apply(s, PISTOL)
    return r, play(built, s.steps)
def only_changed(rec, a, b, *names):
    """Two records agree on every field but `names` and the bookkeeping."""
    skip = set(names) | {"cycles", "cp_r", "__sfx", "__deflect", "proj_kind"}
    return {k: v for k, v in rec[a].items() if k not in skip} == {k: v for k, v in rec[b].items() if k not in skip}
def test_the_boss_target_index_is_the_pool_size(dmg):
    r, rec = dmg
    assert rec[r["spawn"]]["enemy_pool_size"] == TGT_BOSS
def test_a_spawning_boss_takes_no_hit_and_a_projectile_passes_it(dmg):
    r, rec = dmg
    a = rec[r["sp_apply"]]
    assert a["cp_r"] == HIT_NONE and a["boss_health"] == BOSS["health"] and a["boss_state"] >> 5 == LC_SPAWNING and a["boss_reserve"][0] == 0
    p = rec[r["sp_proj"]]
    assert p["proj_kind"][0] == tc.KIND["bullet"] and p["boss_health"] == BOSS["health"]
    assert p["__deflect"][4] == 0
def test_a_hit_on_a_vulnerable_active_boss_takes_the_full_damage_calls_on_hit_once_and_starts_no_reaction(dmg):
    r, rec = dmg
    a = rec[r["hit"]]
    assert a["cp_r"] == HIT_DAMAGE and a["boss_health"] == BOSS["health"] - tc.wcfg("pistol")["damage"]
    assert a["boss_state"] == LC_ACTIVE << 5 and a["boss_hit"] == 0
    assert a["boss_reserve"][0] == 1                                # the on-hit stub counts in boss_reserve[0]
    assert a["boss_bar_value"] == a["boss_health"]                   # part F: the Boss bar reads boss_bar_value, which follows Health on a hit
def test_a_projectile_that_overlaps_the_boss_damages_it_and_is_destroyed_and_one_that_misses_flies_on(dmg):
    r, rec = dmg
    h, before = rec[r["hit_proj"]], rec[r["hit"]]
    assert h["boss_health"] == before["boss_health"] - tc.wcfg("pistol")["damage"] and h["proj_kind"][0] == 0 and h["boss_reserve"][0] == 2
    assert h["boss_bar_value"] == h["boss_health"]
    m = rec[r["miss"]]
    assert m["proj_kind"][0] == tc.KIND["bullet"] and m["boss_health"] == h["boss_health"]
def test_a_hit_while_boss_vulnerable_is_clear_deflects_changes_nothing_and_plays_the_deflect_sound(dmg):
    r, rec = dmg
    before, a = rec[r["miss"]], rec[r["nv_apply"]]
    assert a["cp_r"] == HIT_DEFLECT
    assert a["boss_health"] == before["boss_health"] and a["boss_state"] == LC_ACTIVE << 5 and a["boss_hit"] == 0 and a["boss_reserve"][0] == before["boss_reserve"][0]
    assert a["__deflect"][4] == 1                                   # deflect_done reached with the Boss as the target
    assert a["__sfx"] == 1 | ((DEFLECT_SOUND + 1) << 8)             # one request, effect index + 1
def test_a_projectile_that_hits_a_boss_with_the_flag_clear_is_destroyed_and_the_boss_is_unchanged(dmg):
    r, rec = dmg
    a, p = rec[r["nv_apply"]], rec[r["nv_proj"]]
    assert p["proj_kind"][0] == 0 and p["boss_health"] == a["boss_health"] and p["boss_state"] == a["boss_state"] and p["boss_hit"] == 0
    assert p["__deflect"][4] == 2 and p["boss_reserve"][0] == a["boss_reserve"][0]
def test_stunned_and_knocked_back_bosses_take_a_hit_and_keep_their_state(dmg):
    r, rec = dmg
    for k, lc in (("stun", LC_STUNNED), ("knock", LC_KNOCKED_BACK)):
        a = rec[r[k]]
        assert a["cp_r"] == HIT_DAMAGE and a["boss_health"] == 20 - 2 and a["boss_state"] >> 5 == lc
def test_the_armor_level_rejects_a_weapon_below_it_and_lets_a_piercing_weapon_through(dmg):
    r, rec = dmg
    low, ok = rec[r["ar_low"]], rec[r["ar_ok"]]
    assert low["cp_r"] == HIT_DEFLECT and low["boss_health"] == 20 and low["boss_reserve"][0] == rec[r["knock"]]["boss_reserve"][0]
    assert ok["cp_r"] == HIT_DAMAGE and ok["boss_health"] == 20 - 3
def test_health_reaching_zero_sets_dying_without_the_on_hit_call_and_a_dying_boss_takes_no_hit(dmg):
    r, rec = dmg
    k, before = rec[r["kill"]], rec[r["pre_kill"]]
    assert k["cp_r"] == HIT_KILL and k["boss_health"] == 0 and k["boss_state"] >> 5 == LC_DYING and k["boss_hit"] == 0
    assert k["boss_reserve"][0] == before["boss_reserve"][0]
    assert k["boss_bar_value"] == 0       # part F: Health 0 empties the bar
    a = rec[r["after_kill"]]
    assert a["cp_r"] == HIT_NONE and a["boss_health"] == 0 and a["boss_state"] >> 5 == LC_DYING
def boss_spawn_steps(s, x, y):
    s.add(OP_NEW, w=[("ph_paused", 0, 0, 1), ("cp_n", 0, 0, 1)])
    s.add(OP_SPAWN, 0, 0, w=[("cp_x", 0, x, 2), ("cp_y", 0, y, 2)])
    return setup(s)
def test_a_swing_hits_the_boss_once_per_swing(built):
    short_blade = tc.wcfg("short_blade")
    x0, y0, _x1, _y1 = tc.melee_box(short_blade, False)
    s = tc.DScript()
    s.room(built)
    tc.equip(s, "short_blade")
    boss_spawn_steps(s, x0, y0)
    cycle = short_blade["startup"] + short_blade["active"] + short_blade["recovery"]
    idx = [s.dframe(0, True) for _ in range(cycle + short_blade["startup"] + 1)]
    rec = play(built, s.steps)
    hp = [rec[i]["boss_health"] for i in idx]
    first = short_blade["startup"]                                        # the first active frame of the first Swing
    assert hp[:first] == [BOSS["health"]] * first
    assert hp[first:cycle] == [BOSS["health"] - short_blade["damage"]] * (cycle - first)      # once per Swing (BF_SWUNG), not once per active frame
    assert hp[-1] == BOSS["health"] - 2 * short_blade["damage"]                              # the next Swing hits again
    assert rec[idx[-1]]["boss_reserve"][0] == 2
def test_a_detonation_that_covers_the_boss_damages_it_once_and_the_grenade_is_destroyed(built):
    s = Script()
    s.add(OP_PINIT)
    boss_spawn_steps(s, BX, BY)
    cx, cy = BX + HB_W // 2, BY + HB_H // 2                         # the center of the table hitbox (the grenade must touch the Boss to detonate)
    s.add(0, w=[("proj_kind", 0, tc.KIND["grenade"], 1), ("proj_age", 0, 0, 1), ("proj_xlo", 0, (cx * 16) & 255, 1), ("proj_xhi", 0, (cx * 16) >> 8, 1), ("proj_ylo", 0, (cy * 16) & 255, 1),
                ("proj_yhi", 0, (cy * 16) >> 8, 1), ("proj_vx", 0, 0, 1), ("proj_vy", 0, 0, 1), ("proj_owner", 0, tc.DYNAMITE, 1)])
    i = s.add(OP_HITS)
    rec = play(built, s.steps)
    dyn = tc.wcfg("dynamite_blast")
    assert rec[i]["boss_health"] == BOSS["health"] - dyn["damage"] and rec[i]["proj_kind"][0] == 0 and rec[i]["boss_reserve"][0] == 1

# ---- Parts D and E: room_load, the seal, the title card, the defeat sequence (R31.5, R32.2 to R32.7, P31) ----
OP_LOAD = 38
LC_DYING = 5
BM_BOSS, BM_STOP, BM_AREA = 1, 2, 3
BOSS_ROOM, PLAIN_ROOM = 0, 2
DEFEAT_FRAMES = 60          # BOSS_DEFEAT_FRAMES (boss.h)
@pytest.fixture(scope="module")
def rl(built):
    s = Script()
    r = {}
    load = lambda room=BOSS_ROOM, w=(): s.add(OP_LOAD, room, 1, w=w)
    r["new"] = s.add(OP_NEW, w=[("ph_state", 0, 0, 1), ("ph_paused", 0, 0, 1), ("cp_n", 0, 0, 1)])
    r["load1"] = load()                                               # first entry: sealed, spawning, the card
    r["card"] = s.frames(FRAMES - 1)[-1]                              # one frame of the card left
    r["active"] = s.frames(1)[0]
    r["hurt"] = s.add(OP_FRAME, w=[("boss_health", 0, 5, 1)])
    r["reload"] = load()                                              # the Player died: full Health, no card, active, sealed again
    r["loads"] = [load() for _ in range(3)]
    r["trans_load"] = load()
    r["dying"] = s.add(OP_FRAME, w=[("boss_state", 0, LC_DYING << 5, 1)])
    r["held"] = s.frames(DEFEAT_FRAMES + 5, w=[("ph_state", 0, PH_ST_IN_TRANSITION, 1)])      # a Room_Transition: no update, no defeat
    r["anim"] = s.frames(DEFEAT_FRAMES - 3, w=[("ph_state", 0, 0, 1)])
    r["last"] = s.frames(1)[0]
    r["done"] = s.frames(1)[0]
    r["more"] = s.frames(3)[-1]
    r["after"] = [load() for _ in range(5)]                           # the flag is set: nothing is created, the exits are open (P31)
    r["plain"] = load(PLAIN_ROOM)
    r["boss_again"] = s.add(OP_NEW)
    r["newgame_load"] = load()                                        # a new game: the Boss and the card are back
    r["cardframes"] = s.frames(FRAMES)
    r["after_card"] = load(w=[("cp_n", 0, 0, 1)])                     # death after the card: no card
    r["swap"] = load(PLAIN_ROOM)                                      # leaving a sealed Boss Room by a load (respawn elsewhere) frees the slot and the seal
    return r, play(built, s.steps, timeout_s=300)
def test_loading_a_boss_room_with_the_flag_clear_creates_the_boss_at_full_health_and_seals_the_exits(rl):
    r, rec = rl
    a = rec[r["load1"]]
    assert a["boss_state"] >> 5 == LC_SPAWNING and a["boss_health"] == BOSS["health"] and a["boss_bar_value"] == BOSS["health"]
    assert a["tr_sealed"] == 1 and a["boss_flags"] & BF_VULNERABLE
    assert (a["boss_def"], a["boss_flag_idx"]) == (0, 0)
def test_the_boss_music_starts_at_the_seal_and_the_exits_stay_sealed_until_the_defeat(rl):
    r, rec = rl
    a = rec[r["load1"]]
    assert (a["boss_mu_req"], a["boss_mu_seq"] - rec[r["new"]]["boss_mu_seq"]) == (BM_BOSS, 1) and a["boss_mu_song"] != 0xFF
    for i in (r["card"], r["active"], r["reload"]):
        assert rec[i]["tr_sealed"] == 1
def test_the_title_card_shows_for_its_frames_on_the_first_entry_only(rl):
    r, rec = rl
    a, c, act = rec[r["load1"]], rec[r["card"]], rec[r["active"]]
    assert a["boss_timer"] == FRAMES and a["boss_seen"] == BS_CARD and a["boss_seen_flags"] == [1, 0, 0, 0]            # on screen; the Boss of flag index 0 is marked seen
    assert c["boss_state"] >> 5 == LC_SPAWNING and c["boss_seen"] == BS_CARD
    assert act["boss_state"] >> 5 == LC_ACTIVE and act["boss_seen"] == 0 and act["boss_seen_flags"] == [1, 0, 0, 0]
    b = rec[r["reload"]]
    assert b["boss_state"] >> 5 == LC_ACTIVE and b["boss_seen"] == 0 and b["boss_timer"] == 0    # not the first entry: active at once
    assert rec[r["after_card"]]["boss_seen"] == 0 and rec[r["after_card"]]["boss_state"] >> 5 == LC_ACTIVE
def test_a_new_game_brings_the_title_card_back(rl):
    r, rec = rl
    n = rec[r["newgame_load"]]
    assert n["boss_state"] >> 5 == LC_SPAWNING and n["boss_seen"] == BS_CARD and n["boss_seen_flags"] == [1, 0, 0, 0] and n["boss_timer"] == FRAMES and n["tr_sealed"] == 1
    assert rec[r["cardframes"][-1]]["boss_state"] >> 5 == LC_ACTIVE
def test_a_player_death_mid_fight_leaves_the_flag_clear_and_the_next_load_recreates_the_boss_at_full_health(rl):
    r, rec = rl
    assert rec[r["hurt"]]["boss_health"] == 5 and rec[r["hurt"]]["defeated_flags"] == [0, 0, 0, 0]
    b = rec[r["reload"]]
    assert b["boss_health"] == BOSS["health"] and b["boss_bar_value"] == BOSS["health"] and b["boss_flags"] & BF_VULNERABLE and b["tr_sealed"] == 1
    assert b["defeated_flags"] == [0, 0, 0, 0]
    for i in r["loads"]:
        assert rec[i]["boss_health"] == BOSS["health"] and rec[i]["boss_state"] >> 5 == LC_ACTIVE
def test_a_boss_in_dying_is_not_updated_during_a_room_transition(rl):
    r, rec = rl
    assert rec[r["dying"]]["boss_state"] >> 5 == LC_DYING
    for i in r["held"]:
        assert rec[i]["boss_state"] >> 5 == LC_DYING and rec[i]["boss_timer"] == rec[r["held"][0]]["boss_timer"] and rec[i]["tr_sealed"] == 1 and rec[i]["defeated_flags"] == [0, 0, 0, 0]
def test_the_defeat_runs_dying_then_the_animation_then_despawned_and_does_each_step_once(rl):
    r, rec = rl
    a, last, done = rec[r["anim"][-1]], rec[r["last"]], rec[r["done"]]
    assert a["boss_state"] >> 5 == LC_DYING and a["boss_timer"] == 2 and a["tr_sealed"] == 1 and a["cp_n"] == 0 and a["defeated_flags"][0] & 1 == 0
    assert last["boss_state"] >> 5 == LC_DYING and last["boss_timer"] == 1
    assert done["boss_state"] == 0                                       # despawned
    assert done["defeated_flags"][0] & 1                                  # the flag is set
    assert done["tr_sealed"] == 0                                         # the exits are open
    assert done["boss_victory_seq"] == 1                                  # the victory sound
    assert done["cp_n"] == 1                                              # the reward hook, once
    assert (done["boss_mu_req"], done["boss_mu_seq"] - last["boss_mu_seq"]) == (BM_AREA, 2)     # the Boss music stops, the Area music returns
    m = rec[r["more"]]
    assert m["cp_n"] == 1 and m["boss_victory_seq"] == 1 and m["boss_mu_seq"] == done["boss_mu_seq"]
def test_a_room_loaded_after_the_defeat_creates_no_boss_and_leaves_the_exits_open_n_times(rl):
    r, rec = rl
    for i in r["after"] + [r["plain"]]:
        assert rec[i]["boss_state"] == 0 and rec[i]["tr_sealed"] == 0
    assert all(rec[i]["defeated_flags"][0] & 1 for i in r["after"])
    assert all(rec[i]["boss_mu_seq"] == rec[r["done"]]["boss_mu_seq"] for i in r["after"])      # no Boss music
def test_a_room_without_a_boss_leaves_the_slot_free_and_a_load_frees_a_sealed_boss(rl):
    r, rec = rl
    assert rec[r["plain"]]["boss_state"] == 0 and rec[r["plain"]]["tr_sealed"] == 0
    assert rec[r["swap"]]["boss_state"] == 0 and rec[r["swap"]]["tr_sealed"] == 0

@pytest.fixture(scope="module")
def cards(built):
    """Two Bosses (flag indexes 3 and 12) through the per-flag-index operations that boss_room_load uses (the probe ROM has one Boss Room)."""
    s = Script()
    r = {}
    r["new"] = s.add(OP_NEW)
    r["first3"] = s.add(OP_CARD_SEEN, 3)
    s.add(OP_CARD_MARK, 3)
    r["after3"] = s.add(OP_CARD_SEEN, 3)
    r["other12"] = s.add(OP_CARD_SEEN, 12)
    r["other4"] = s.add(OP_CARD_SEEN, 4)
    s.add(OP_CARD_MARK, 12)
    r["again3"] = s.add(OP_CARD_SEEN, 3)
    r["after12"] = s.add(OP_CARD_SEEN, 12)
    s.add(OP_CARD_MARK, 31)
    r["both"] = s.add(OP_CARD_SEEN, 31)
    r["clear"] = s.add(OP_NEW)
    r["c3"] = s.add(OP_CARD_SEEN, 3)
    r["c12"] = s.add(OP_CARD_SEEN, 12)
    r["c31"] = s.add(OP_CARD_SEEN, 31)
    return r, play(built, s.steps)
def test_each_boss_gets_its_own_title_card_bit_keyed_by_its_flag_index(cards):
    r, rec = cards
    assert [rec[r[k]]["cp_r"] for k in ("first3", "other12", "after3", "again3", "other4", "after12", "both")] == [0, 0, 1, 1, 0, 1, 1]
    assert rec[r["both"]]["boss_seen_flags"] == [0x08, 0x10, 0, 0x80] and rec[r["both"]]["boss_seen"] == 0
def test_a_new_game_clears_every_per_boss_card_bit(cards):
    r, rec = cards
    assert rec[r["clear"]]["boss_seen_flags"] == [0, 0, 0, 0]
    assert [rec[r[k]]["cp_r"] for k in ("c3", "c12", "c31")] == [0, 0, 0]

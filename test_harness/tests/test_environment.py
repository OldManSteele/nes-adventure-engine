"""Task 13A.10 (R10.26, R39.15; decisions in docs/spec-proposals/key-items-13a10.md): the Environments and the key items in the game flow.
The ROM is `nesbuild build games/key_world --flow` (build/key_world-flow/): the --flow ROM of games/checkpoint_world with the key items Canteen (Ability_ID 10), Lantern (11) and Red_Key (12), the
Environment `desert` (drain, 2 Health every 60 frames, the Canteen protects) on Room start (map property) and `mine` (dark, the dimmed set dim_cave, the Lantern protects) as the default of the Area
Cave (Room climb; Room grapple overrides it with `none`); Room hub has none. env.c (code bank 7) runs from flow_frame in the PLAY phase.
The probe operations of engine/src/world_probe.c: 3 room_load, 8 wait_frame, 31 flow_probe (wp_a 0xFF a New Game; 0xF1 save_write, 0xF2 save_load; another value: item_apply of that Item), 32 flow_frame(wp_pad)
and wait_frame. The Items in name order: canteen 0, heart 1, lantern 2, red_key 3. The death is the stand-in of test_flow.py where it is not the drain's own.
Checks: the drain takes the configured Health on every interval and nothing else; it stops while FROZEN, IN_TRANSITION, DEAD or paused and outside the PLAY phase; each loss starts the invincibility (the flash);
a drain to 0 Health is a normal death (one life, the respawn with full Health); with the Canteen there is no loss; the Canteen survives a death, a Game Over Continue and a save and load, and a New Game clears it;
a Room without an Environment and a Room whose property is `none` never drain or dim; the dark Room shows the dimmed set until the Lantern is collected, then the Area's set; the HUD palette 3 never changes;
the whole script run twice gives the same records.
Long tests: none (about 3,000 probe frames, a few seconds of emulator time)."""
from __future__ import annotations
import io
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from test_combat_world_probe import emulator
from test_flow import ERASED_SLOT, FL_PLAY, FL_DEATH, NEW_GAME, PAD_START, STARTING_LIVES, TO_CHOICE, TO_PLAY, Run
from test_world import REPO, Step, lua_steps, play
PROJECT = REPO / "games" / "key_world"
START, HUB, CLIMB, GRAPPLE = 0, 1, 2, 3
START_POS = (24, 152)
CANTEEN_ITEM, LANTERN_ITEM = 0, 2
CANTEEN, LANTERN = 10, 11
AMOUNT, INTERVAL = 2, 60
MAX_HEALTH, INV_FRAMES = 50, 60
GROUNDED, DEAD, FROZEN, IN_TRANSITION = 0, 6, 7, 8
PH_INVINCIBLE = 0x08
PALETTE = [("@ppu", 0x3F00 + i, 1) for i in range(32)]
READS = [("fl_phase", 0, 1), ("fl_mode", 0, 1), ("lives", 0, 1), ("ph_health", 0, 1), ("ph_state", 0, 1), ("ph_inv", 0, 1), ("ph_flags", 0, 1), ("ph_paused", 0, 1), ("rl_index", 0, 1), ("rl_loads", 0, 1),
         ("rs_room", 0, 1), ("ability_mask", 0, 2), ("player_health_max", 0, 1), ("env_t", 0, 1), ("env_pal", 0, 1), ("wp_result", 0, 1)] + PALETTE
class Built:
    def __init__(self, root):
        err = io.StringIO()
        assert build_project(PROJECT, root / "build", flow=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
        out = root / "build" / "key_world-flow"
        self.rom, self.sym = out / "key_world-flow.nes", load_symbols(out / "key_world-flow.lbl")
        hb = next(s for s in yaml.safe_load((PROJECT / "config" / "sprites.yaml").read_text())["sprites"] if s["name"] == "hero")["hitbox"]
        self.hitbox = (hb["offset_x"], hb["offset_y"], hb["width"], hb["height"])
        areas = yaml.safe_load((PROJECT / "config" / "areas.yaml").read_text())
        self.area = {a["name"]: a for a in areas["areas"]}
        self.dim = areas["dark_palettes"][0]
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("envworld"))
def palette_set(p):
    """The PPU bytes $3F00 to $3F0B and $3F10 to $3F1F that a palette set (an Area or a dark set) gives; $3F1C is the HUD's mirror and is left out."""
    bg = [c for pal in p["background_palettes"] for c in (p["backdrop"], *pal)]
    sp = [c for pal in p["sprite_palettes"] for c in (p["backdrop"], *pal)]
    return bg, sp
def shown(rec):
    pal = [rec[("@ppu", 0x3F00 + i)] for i in range(32)]
    return pal[0x00:0x0C], pal[0x10:0x1C] + [pal[0x1C]] + pal[0x1D:0x20], pal[0x0C:0x10]
def same_set(rec, p):
    bg, sp = palette_set(p)
    got_bg, got_sp, _hud = shown(rec)
    return got_bg == bg and got_sp[:12] == sp[:12] and got_sp[13:] == sp[13:]
class Script(Run):
    def run(self):
        recs, self.result = play(self.b, self.steps, READS, timeout_s=300, save_ram=ERASED_SLOT)
        self.recs = recs
        return recs
def scenario(b):
    s = Script(b)
    k = {}
    s.load(START, *START_POS)
    # 1. A New Game in start (desert): the drain from the first PLAY frame
    k["ng"] = s.new_game(START, *START_POS)[1]
    k["drain"] = s.frames(3 * INTERVAL + 5)
    # 2. no loss while FROZEN, IN_TRANSITION or paused (the counter stands still)
    for state, key in ((FROZEN, "frozen"), (IN_TRANSITION, "transition")):
        s.write(("ph_state", 0, state, 1))
        k[key] = s.frames(2 * INTERVAL)
    s.write(("ph_state", 0, GROUNDED, 1), ("ph_paused", 0, 1, 1))
    k["paused"] = s.frames(2 * INTERVAL)
    s.write(("ph_paused", 0, 0, 1))
    k["resumed"] = s.frames(INTERVAL)
    # 3. the drain to 0 Health is a normal death: one life, the respawn in start with full Health
    s.write(("ph_health", 0, 2 * AMOUNT, 1), ("ph_inv", 0, 0, 1))
    k["fatal"] = s.frames(2 * INTERVAL + TO_PLAY)
    # 4. the Canteen: no loss
    k["canteen"] = s.add(Step(31, [("wp_a", 0, CANTEEN_ITEM, 1)]))
    k["safe"] = s.frames(3 * INTERVAL)
    # 5. the Canteen survives a death
    k["death"] = s.die(TO_PLAY)
    k["after_death"] = s.frames(2 * INTERVAL)
    # 6. ... and a Game Over Continue (1 life left)
    s.write(("lives", 0, 1, 1))
    k["over"] = s.die(TO_CHOICE + 10)
    s.press(PAD_START)
    k["cont"] = s.frames(TO_PLAY)
    k["after_cont"] = s.frames(2 * INTERVAL)
    # 7. ... and a save and load; a New Game clears it
    k["saved"] = s.add(Step(31, [("wp_a", 0, 0xF1, 1)]))
    k["ng2"] = s.new_game(START, *START_POS)[1]
    k["no_canteen"] = s.frames(INTERVAL + 2)
    k["loaded"] = s.add(Step(31, [("wp_a", 0, 0xF2, 1)]))
    k["after_load"] = s.frames(2 * INTERVAL)
    # 8. hub (no Environment) and grapple (`none` over the Cave default) without the key items: no drain, the Area's palettes
    s.write(("ability_mask", 0, 0, 2))
    s.load(HUB, 120, 152)
    k["hub"] = s.frames(2 * INTERVAL)
    s.load(GRAPPLE, 56, 152)
    k["grapple"] = s.frames(2 * INTERVAL)
    # 9. climb (the Cave default `mine`): the dimmed set until the Lantern, then the Cave's
    s.load(CLIMB, 48, 584)
    k["climb_load"] = len(s.steps) - 1
    k["dark"] = s.frames(INTERVAL)
    k["lantern"] = s.add(Step(31, [("wp_a", 0, LANTERN_ITEM, 1)]))
    k["lit"] = s.frames(5)
    s.write(("ability_mask", 0, 0, 2))
    k["unlit"] = s.frames(5)
    s.write(("ph_state", 0, FROZEN, 1), ("ability_mask", 0, 1 << LANTERN, 2))
    k["lit_frozen"] = s.frames(5)                                   # FROZEN: env_frame does nothing, so the dimmed set stays until the Player is released
    s.write(("ph_state", 0, GROUNDED, 1))
    k["lit_again"] = s.frames(3)
    return s, k
@pytest.fixture(scope="module")
def run(built):
    s, k = scenario(built)
    recs = s.run()
    return k, recs, s
def losses(recs, frames):
    """(index, amount) of every frame in `frames` on which Health went down."""
    return [(i, recs[i - 1]["ph_health"] - recs[i]["ph_health"]) for i in frames if recs[i]["ph_health"] < recs[i - 1]["ph_health"]]
def play_frames(recs, frames):
    return [i for i in frames if recs[i]["fl_phase"] == FL_PLAY and recs[i - 1]["fl_phase"] == FL_PLAY]
@emulator
def test_without_the_canteen_the_desert_takes_the_configured_health_every_interval(run):
    k, recs, _s = run
    frames = play_frames(recs, k["ng"]) + k["drain"]
    first = frames[0]
    assert recs[first - 1]["ph_health"] == MAX_HEALTH and recs[first - 1]["rs_room"] == START
    lost = losses(recs, frames)
    assert [a for _i, a in lost] == [AMOUNT] * len(lost) and len(lost) >= 3
    steps = [j - i for (i, _), (j, _) in zip(lost, lost[1:])]
    assert steps == [INTERVAL] * (len(lost) - 1), steps          # one loss every `interval` PLAY frames, nothing between
    for i, _a in lost:                                              # each loss starts the invincibility, which makes the Player flash (R19.2)
        assert recs[i]["ph_inv"] == INV_FRAMES and recs[i]["ph_flags"] & PH_INVINCIBLE
    outside = [i for i in k["ng"] + k["fatal"] if recs[i]["fl_phase"] != FL_PLAY and recs[i - 1]["fl_phase"] != FL_PLAY]     # the fade, the Ready_Screen and the death sequence: env_frame does not run
    assert len(outside) > 100 and all(recs[i]["env_t"] == recs[outside[0]]["env_t"] for i in outside if i in k["ng"])
    assert not losses(recs, outside)
@emulator
def test_no_loss_while_frozen_in_a_transition_or_paused_and_the_count_goes_on_after(run):
    k, recs, _s = run
    for key in ("frozen", "transition", "paused"):
        assert not losses(recs, k[key]), key
        assert len({recs[i]["env_t"] for i in k[key]}) == 1, key     # the counter stands still
    before = recs[k["paused"][-1]]["env_t"]
    lost = losses(recs, k["resumed"])
    assert len(lost) == 1 and lost[0][0] - k["resumed"][0] + 1 == INTERVAL - before
@emulator
def test_the_drain_can_kill_and_the_death_is_a_normal_death(run):
    k, recs, _s = run
    fr = k["fatal"]
    lives = recs[fr[0] - 1]["lives"]
    died = next(i for i in fr if recs[i]["ph_state"] == DEAD)
    assert recs[died]["ph_health"] == 0
    assert [a for _i, a in losses(recs, [i for i in fr if i < died])] == [AMOUNT]      # 4 -> 2, then 2 -> 0 is the death
    assert any(recs[i]["fl_phase"] == FL_DEATH for i in fr)
    assert recs[fr[-1]]["fl_phase"] == FL_PLAY and recs[fr[-1]]["lives"] == lives - 1 and recs[fr[-1]]["ph_health"] == MAX_HEALTH
    assert recs[fr[-1]]["rl_index"] == START
@emulator
def test_with_the_canteen_the_desert_takes_nothing(run):
    k, recs, _s = run
    assert recs[k["canteen"]]["ability_mask"] & (1 << CANTEEN)
    assert not losses(recs, k["safe"]) and all(recs[i]["env_t"] == 0 for i in k["safe"])
    assert recs[k["safe"][-1]]["rl_index"] == START
@emulator
def test_the_canteen_survives_a_death_a_continue_and_a_save_and_a_new_game_clears_it(run):
    k, recs, _s = run
    for key in ("after_death", "after_cont", "after_load"):
        assert all(recs[i]["fl_phase"] == FL_PLAY and recs[i]["ability_mask"] & (1 << CANTEEN) for i in k[key]), key
        assert not losses(recs, k[key]), key
    assert recs[k["cont"][-1]]["lives"] == STARTING_LIVES                       # the Game Over Continue happened
    assert any(recs[i]["fl_mode"] == 1 for i in k["over"])                       # FM_OVER: the Game Over screen was shown
    assert recs[k["loaded"]]["wp_result"] == 1
    assert recs[k["no_canteen"][-1]]["ability_mask"] & (1 << CANTEEN) == 0
    assert len(losses(recs, play_frames(recs, k["ng2"]) + k["no_canteen"])) == 1   # the New Game cleared it: the desert drains again
@emulator
def test_a_room_without_an_environment_and_a_room_set_to_none_take_nothing_and_keep_the_area_palettes(built, run):
    k, recs, _s = run
    for key, area in (("hub", "Meadow"), ("grapple", "Cave")):
        assert not losses(recs, k[key]) and all(recs[i]["env_t"] == 0 and recs[i]["env_pal"] == 0 for i in k[key]), key
        assert same_set(recs[k[key][-1]], built.area[area]), key
@emulator
def test_the_dark_room_shows_the_dimmed_set_until_the_lantern_is_held(built, run):
    k, recs, _s = run
    hud = shown(recs[k["climb_load"]])[2]
    assert same_set(recs[k["climb_load"]], built.area["Cave"])                 # the Direct_Load writes the Area's palettes as always
    assert recs[k["dark"][0]]["env_pal"] == 1 and same_set(recs[k["dark"][0]], built.dim)      # the first PLAY frame queues the dimmed set; the NMI of that frame writes it
    assert all(same_set(recs[i], built.dim) for i in k["dark"])
    assert not losses(recs, k["dark"])                                           # a dark Environment takes no Health
    assert same_set(recs[k["lit"][0]], built.area["Cave"]) and recs[k["lit"][0]]["env_pal"] == 0
    assert same_set(recs[k["unlit"][0]], built.dim)
    assert all(same_set(recs[i], built.dim) for i in k["lit_frozen"])
    assert same_set(recs[k["lit_again"][0]], built.area["Cave"])
    for i in range(k["climb_load"], k["lit_again"][-1] + 1):
        assert shown(recs[i])[2] == hud, i                                       # the HUD palette 3 is never written
@emulator
def test_the_script_gives_the_same_records_twice(built, run):
    _k, recs, _s = run
    s, _k2 = scenario(built)
    assert s.run() == recs
# The cycles of each env_frame call, from its entry (bank 7 mapped at $8000 through R6) to the next wait_frame entry: an upper bound (it includes the rest of flow_frame and the probe's return).
# A call with an NMI or the HUD split IRQ inside is left out and their number reported (those cycles are the frame's, not env_frame's).
CYCLES_LUA = """
local env_t0, env_armed, env_nmi, env_cyc = 0, false, false, {}
on_exec("_env_frame", function() if emu.read(sym("bank_r6"), emu.memType.nesMemory) == 7 then env_t0 = cycles(); env_armed = true; env_nmi = false end end)
on_exec("nmi", function() if env_armed then env_nmi = true end end)
on_exec("irq", function() if env_armed then env_nmi = true end end)
on_exec("_wait_frame", function() if env_armed then env_cyc[#env_cyc + 1] = string.format("%d:%d:%d", k, cycles() - env_t0, env_nmi and 1 or 0); env_armed = false end end)
on_exec("wp_after", function() if k + 1 == #STEPS then info("env_cycles", table.concat(env_cyc, ",")) end end)
"""
ENV_CYCLE_LIMIT = 4000          # the row of env_frame in engine/docs/cpu-budget.md (task 13A.10): measured 3,356 at most (a palette set queued), about 640 a quiet frame
@emulator
def test_env_frame_stays_inside_its_cycle_row(built, run):
    k, recs, _s = run
    s, _k = scenario(built)
    script = lua_steps(s.steps, READS)
    assert script.count("local out = {}\n") == 1
    result = run_rom(built.rom, built.sym, script.replace("local out = {}\n", "local out = {}\n" + CYCLES_LUA), timeout_s=300, allow_lag=True, save_ram=ERASED_SLOT)
    assert result.ok, (result.failed, result.output[-800:])
    entries = [tuple(int(x) for x in e.split(":")) for e in result.info["env_cycles"].split(",") if e]
    cyc = {i: c for i, c, nmi in entries if not nmi}
    assert len(cyc) > 0.9 * len(entries), (len(cyc), len(entries))
    worst = max(cyc.values())
    drain_loss = max(cyc.get(i, 0) for i, _a in losses(recs, k["drain"]))
    palette = cyc.get(k["dark"][0], 0)
    print("env_frame cycles: worst", worst, "a drain loss", drain_loss, "the dimmed set queued", palette, "a quiet frame", cyc.get(k["drain"][1]), "calls with an NMI or IRQ left out", len(entries) - len(cyc))
    assert worst <= ENV_CYCLE_LIMIT, worst

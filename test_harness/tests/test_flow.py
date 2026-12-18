"""Task 12.4: part A lives, the death sequence, the Ready_Screen, Game Over and Continue; part B the title and the Story_Scroll (R51.1 to R51.11, R51.14, R51.16, R51.19 to R51.22, R44.17, R45.25; design 5.21, 3.4).
The ROM is `nesbuild build <copy of games/checkpoint_world> --flow` (build/<project>-flow/): the combined combat world ROM with -D BOSS, -D ITEMS, -D CHECKPOINTS and -D FLOW. The copy has the ready time 60,
the game over time 70 (the defaults are 180 and 240; the lengths below are the configured ones, so the test checks the configuration and not a constant) and the Item `heart` made an extra life Item.
The probe operations of engine/src/world_probe.c: 3 room_load, 8 wait_frame, 31 flow_probe (wp_a 0xFF: a New Game, flow_start_game; 0xFE: the title, flow_title; another value: item_apply of that Item), 32 flow_frame(wp_pad) and wait_frame.
The death is the stand-in of the earlier tasks (the harness sets ph_state DEAD and ph_health 0); flow_frame finds it, takes the life and runs the sequence. The music requests are read as the history of mu_seq (the
ROM has no Sound_Engine: fade.h). The pictures are nametable snapshots of the black playfield.
Checks: the Ready_Screen length, text, lives, jingle and ignored controller; one life a death and never below 0; Game Over only at 0 lives; the choice (CONTINUE first, Up and Down, START); CONTINUE (starting lives, the
Checkpoint, nothing else changed, no Area_Intro); END (the title); the extra life Item capped at 9; the Area music requested after the respawn; a seeded random sequence of deaths, Continues and Ends against the model of R51.14, R51.22.
Part B: the title (text, PRESS START, MU_TITLE once), 900 idle frames, the Story_Scroll (one pixel every 2 frames, the lines in the ring, the PPU queue), a button and the end of the story back to the title, START to the
Ready_Screen and PLAY, Continue and END after a game begun on the title, a copy without story text, and the free-running ROM from power on with a recording of the controller.
Long tests: none (about 1,500 probe frames for the script, 4,000 each for the three seeded sequences and 4,500 for the title script, a few seconds of emulator time each; 72 s for the file)."""
from __future__ import annotations
import io
import random
import shutil
import pytest
import yaml
from harness import load_symbols
from nesbuild.build import build_project
from test_combat_world_probe import emulator
from test_fade import nametables
from test_world import Step, play, REPO
PROJECT = REPO / "games" / "checkpoint_world"
START, HUB = 0, 1
START_POS, HUB_CP = (24, 152), (64, 152)
READY, OVER, DEATH_FRAMES, FADE = 60, 70, 60, 16
STARTING_LIVES = 3
MU_STOP, MU_JINGLE, MU_AREA, MU_READY, MU_OVER, MU_DEATH, MU_TITLE = 1, 2, 3, 4, 5, 6, 7
FL_PLAY, FL_DEATH, FL_FADE, FL_TITLE = 0, 1, 2, 3
FM_READY, FM_OVER, FM_CHOICE, FM_TITLE, FM_STORY = 0, 1, 2, 3, 4
FP_INTRO, FP_READY = 2, 3
DEAD = 6
UP, DOWN, PAD_START = 0x08, 0x04, 0x10
LIFE_ITEM = 0                                           # the copy's only Item, `heart`, is an extra life
TO_PLAY = 1 + DEATH_FRAMES + FADE + READY + 1 + 17 + FADE + 6                      # a death to the first PLAY frame, with a margin of PLAY frames
TO_CHOICE = 1 + DEATH_FRAMES + FADE + OVER + 6
NEW_GAME = FADE + READY + 1 + 17 + FADE + 6
READS = [("fl_phase", 0, 1), ("fl_mode", 0, 1), ("fl_t", 0, 2), ("fl_sel", 0, 1), ("fl_m", 0, 1), ("fl_sub", 0, 1), ("fl_n", 0, 1), ("stream_cam_y", 0, 1), ("stream_cam_nt", 0, 1), ("ppu_deferred", 0, 1), ("ppu_last_bytes", 0, 1), ("fl_titles", 0, 1), ("fd_phase", 0, 1), ("mu_req", 0, 1), ("mu_seq", 0, 1), ("mu_area", 0, 1),
         ("lives", 0, 1), ("ph_health", 0, 1), ("ph_state", 0, 1), ("rs_room", 0, 1), ("rs_x", 0, 2), ("rs_y", 0, 2), ("rl_index", 0, 1), ("ph_x", 1, 2), ("ph_y", 1, 2), ("collected_flags", 0, 32),
         ("defeated_flags", 0, 4), ("ability_mask", 0, 2), ("player_health_max", 0, 1), ("wpn_tmp_type", 0, 1), ("wpn_ammo", 0, 6), ("wp_result", 0, 1)]
ERASED_SLOT = bytes(8192)                               # task 13A.5 part A: the title reads the Save_Slot (power on, END); these runs begin with an erased PRG-RAM (NEW GAME only), not the .sav Mesen kept
KEEP = ("collected_flags", "defeated_flags", "ability_mask", "player_health_max", "wpn_ammo")
class Built:
    def __init__(self, root):
        game = root / "checkpoint_world"
        shutil.copytree(PROJECT, game)
        with (game / "config" / "physics.yaml").open("a") as f:
            f.write(f"\nready_frames: {READY}\ngame_over_frames: {OVER}\n")
        (game / "config" / "items.yaml").write_text("items:\n  - name: heart\n    effect: extra_life\n    sprite: spark\n")      # the only Item is an extra life (the fixed bank of this ROM has no room for a second row)
        out_io, err_io = io.StringIO(), io.StringIO()
        assert build_project(game, root / "build", flow=True, out=out_io, err=err_io) == 0, err_io.getvalue()[-1500:]
        out = root / "build" / "checkpoint_world-flow"
        self.rom, self.sym = out / "checkpoint_world-flow.nes", load_symbols(out / "checkpoint_world-flow.lbl")
        self.text = yaml.safe_load((game / "config" / "text.yaml").read_text())
        hb = next(s for s in yaml.safe_load((game / "config" / "sprites.yaml").read_text())["sprites"] if s["name"] == "hero")["hitbox"]
        self.hitbox = (hb["offset_x"], hb["offset_y"], hb["width"], hb["height"])
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("flowworld"))
class Run:
    """The steps of one scenario; every method returns the index of the step it ends with, so the checks read the records at known places."""
    def __init__(self, b):
        ox, oy, w, h = b.hitbox
        self.b, self.snaps = b, 0
        self.steps = [Step(0, [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1), ("ph_state", 0, 0, 1), ("ph_paused", 0, 0, 1), ("tf_mode", 0, 0, 1)])]
    def add(self, step):
        self.steps.append(step)
        return len(self.steps) - 1
    def write(self, *w):
        return self.add(Step(0, list(w)))
    def load(self, room, x, y):
        self.add(Step(3, [("ph_x", 1, x, 2), ("ph_y", 1, y, 2)], room=room))
        return self.add(Step(8))
    def frames(self, n, pad=0, snap_at=None):
        """n flow frames (op 32); a nametable snapshot after the frame number snap_at (from 1). Returns the indices of the frames."""
        out = []
        for k in range(1, n + 1):
            snap = snap_at == k
            self.snaps += snap
            out.append(self.add(Step(32, pad=pad, snap=snap)))
        return out
    def new_game(self, room, x, y, pad=0, snap_at=None):
        self.write(("rs_room", 0, room, 1), ("rs_x", 0, x, 2), ("rs_y", 0, y, 2), ("ph_state", 0, 0, 1), ("wp_a", 0, 0xFF, 1))
        begin = self.add(Step(31))
        return begin, self.frames(NEW_GAME, pad, snap_at)
    def die(self, frames, snap_at=None):
        self.write(("ph_state", 0, DEAD, 1), ("ph_health", 0, 0, 1))
        return self.frames(frames, 0, snap_at)
    def press(self, pad):
        self.add(Step(32, pad=pad))
        return self.add(Step(32))
    def run(self):
        recs, self.result = play(self.b, self.steps, READS, timeout_s=300, save_ram=ERASED_SLOT)
        self.recs = recs
        return recs
def mu_history(recs, first, last):
    """The music requests between two records, as (mu_req, mu_area)."""
    out = []
    for i in range(first + 1, last + 1):
        if recs[i]["mu_seq"] != recs[i - 1]["mu_seq"]:
            out.append((recs[i]["mu_req"], recs[i]["mu_area"]))
    return out
def row_of(text, width=32):
    c0 = (width - len(text)) // 2
    return bytes([0] * c0 + [ord(c) - 32 for c in text] + [0] * (width - c0 - len(text)))
def check_picture(nt, rows):
    """tile rows 16 to 19 of nametable 0 as the screen should have them: `rows` maps a row to its 32 Tiles (the others blank); the Attribute_Table row of the band is palette 3; everything lies in the Title_Safe_Area."""
    for r in range(16, 20):
        want = rows.get(r, bytes(32))
        assert nt[0x20 * r:0x20 * r + 32] == want, (r, nt[0x20 * r:0x20 * r + 32].hex(), want.hex())
        used = [c for c, t in enumerate(want) if t]
        assert not used or (min(used) * 8 >= 16 and (max(used) + 1) * 8 <= 240)                    # R45.25: pixels 16 to 239
    assert nt[0x3E0:0x3E8] == bytes([0xFF] * 8)
def screen_calls(recs, idx, mode=FM_READY):
    """The calls of the Ready_Screen (or the Game Over screen) that returned 1: the steps on which fl_t grew while that screen was shown."""
    return sum(1 for i in idx if recs[i]["fl_mode"] == mode and recs[i]["fd_phase"] == FP_READY and recs[i]["fl_t"] == recs[i - 1]["fl_t"] + 1)
def ready_calls(recs, idx):
    return screen_calls(recs, idx)
def cursor_rows(b):
    t = b.text
    col = (32 - max(len(t["continue"]), len(t["end"]))) // 2
    def item(text, on):
        r = bytearray(32)
        for i, ch in enumerate(text):
            r[col + i] = ord(ch) - 32
        if on:
            r[col - 2] = 30
        return bytes(r)
    return item(t["continue"], False), item(t["continue"], True), item(t["end"], False), item(t["end"], True)
# ------------------------------------------------------------------------------------------------ the scripted scenario
@pytest.fixture(scope="module")
def run(built):
    s, k = Run(built), {}
    s.load(START, *START_POS)
    # 1. a New Game: the starting state replaces what was there; the controller is held (all buttons) and ignored; a snapshot of the Ready_Screen
    s.write(("lives", 0, 7, 1), ("player_health_max", 0, 99, 1), *[("collected_flags", i, 0xFF, 1) for i in range(32)], ("defeated_flags", 0, 0xFF, 4), ("wpn_ammo", 0, 9, 1))
    k["before_new"] = len(s.steps) - 1
    k["new"] = s.new_game(START, *START_POS, pad=0xFF, snap_at=40)
    k["snap_new"] = s.snaps
    k["new_end"] = len(s.steps) - 1
    # 2. the extra life Item and its cap of 9
    s.write(("lives", 0, 7, 1))
    for n in ("a", "b", "c"):
        s.add(Step(31, [("wp_a", 0, LIFE_ITEM, 1)]))
        k["life_" + n] = len(s.steps) - 1
    s.write(("lives", 0, STARTING_LIVES, 1))
    # 3. state that a death must not change
    s.write(*[("collected_flags", i, i + 1, 1) for i in range(32)], ("defeated_flags", 0, 0x0A050C03, 4), ("ability_mask", 0, 0x0123, 2), ("player_health_max", 0, 77, 1), ("wpn_ammo", 0, 4, 1),
            ("wpn_ammo", 1, 2, 1), ("wpn_tmp_type", 0, 1, 1), ("ph_health", 0, 20, 1))
    k["state"] = len(s.steps) - 1
    # 4. the first death in start (no Checkpoint: the Room entry): 3 -> 2 lives, Ready_Screen, Direct_Load, music
    k["d1_pre"] = len(s.steps) - 1
    k["d1"] = s.die(TO_PLAY, snap_at=100)
    k["snap_d1"] = s.snaps
    # 5. hub has a Checkpoint: the second death returns there; 2 -> 1
    s.load(HUB, 120, 152)
    s.write(("wpn_tmp_type", 0, 1, 1))
    k["d2_pre"] = len(s.steps) - 1
    k["d2"] = s.die(TO_PLAY)
    # 6. the third death: 1 -> 0, Game Over (snapshots of the screen and of the choice), the choice, Up and Down, START on CONTINUE
    s.write(("wpn_tmp_type", 0, 1, 1))
    k["d3_pre"] = len(s.steps) - 1
    over = s.die(TO_CHOICE - 25, snap_at=100)
    k["snap_over"] = s.snaps
    s.press(PAD_START)
    k["d3_early"] = len(s.steps) - 1                     # START on the Game Over screen before the choice is not a choice
    rest = s.frames(40, snap_at=40)
    k["d3"] = [*over, *range(over[-1] + 1, rest[-1] + 1)]
    k["snap_choice"] = s.snaps
    k["choice0"] = len(s.steps) - 1
    k["down"] = s.press(DOWN)
    s.frames(3, snap_at=3)
    k["snap_end"] = s.snaps
    k["on_end"] = len(s.steps) - 1
    k["up"] = s.press(UP)
    k["on_continue"] = len(s.steps) - 1
    k["up2"] = s.press(UP)
    k["on_end2"] = len(s.steps) - 1
    k["down2"] = s.press(DOWN)
    k["on_continue2"] = len(s.steps) - 1
    k["confirm"] = s.add(Step(32, pad=PAD_START))
    k["cont"] = s.frames(TO_PLAY, snap_at=30)
    k["snap_cont"] = s.snaps
    # 7. another death after the Continue (lives 3 -> 2), then two more: Game Over again, Continue again, then END
    k["d4"] = s.die(TO_PLAY)
    s.write(("wpn_tmp_type", 0, 1, 1))
    s.die(TO_PLAY)
    k["d6_pre"] = len(s.steps) - 1
    k["d6"] = s.die(TO_CHOICE)
    s.press(PAD_START)
    k["cont2"] = s.frames(TO_PLAY)
    k["d7"] = s.die(TO_PLAY)
    s.die(TO_PLAY)
    k["d9"] = s.die(TO_CHOICE)
    s.frames(10)
    s.press(DOWN)
    k["end_press"] = s.add(Step(32, pad=PAD_START))
    k["end"] = s.frames(30)
    # 8. a later New Game resets everything from the Starting_State
    k["new2"] = s.new_game(START, *START_POS)
    k["new2_end"] = len(s.steps) - 1
    return k, s.run(), s
@emulator
def test_a_new_game_shows_the_ready_screen_with_the_starting_lives_and_the_state_of_the_starting_state(built, run):
    k, recs, s = run
    begin, idx = k["new"]
    assert recs[k["before_new"]]["lives"] == 7 and recs[k["before_new"]]["player_health_max"] == 99
    assert recs[begin]["wp_result"] == 0                                    # FD_STARTED
    assert ready_calls(recs, idx) == READY                                  # R51.6: the Ready_Screen lasts the ready time
    assert [x for x in mu_history(recs, begin, idx[-1])] == [(MU_STOP, 0), (MU_READY, 0), (MU_AREA, 0)]     # the ready jingle once, the Area music of the Room at the start of the fade-in (no Area_Intro: MU_JINGLE)
    e = recs[k["new_end"]]
    assert e["fl_phase"] == FL_PLAY and e["fd_phase"] == 0 and e["lives"] == STARTING_LIVES and e["ph_health"] == 50 and e["player_health_max"] == 50
    assert e["collected_flags"] == 0 and e["defeated_flags"] == 0 and e["wpn_ammo"] != recs[k["before_new"]]["wpn_ammo"] and e["wpn_tmp_type"] == 0xFF         # R51.21: everything from the Starting_State (the Item_Ammo at its start values)
    assert (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == (START, *START_POS)
    assert all(recs[i]["fd_phase"] != FP_INTRO for i in idx)                # R51.16: no Area_Intro
    assert all(recs[i]["lives"] == STARTING_LIVES for i in idx)             # the held buttons did nothing
    nt, mirror = nametables(s.result, k["snap_new"])
    t = built.text
    check_picture(nt, {17: row_of(t["ready"]), 19: row_of(f"{t.get('lives', 'LIVES')} {STARTING_LIVES}")})
@emulator
def test_the_extra_life_item_adds_one_life_and_stops_at_nine(run):
    k, recs, s = run
    assert [recs[k["life_" + n]]["lives"] for n in "abc"] == [8, 9, 9]      # R51.7, R51.9
@emulator
def test_a_death_takes_one_life_and_never_below_zero_and_game_over_comes_only_at_zero(built, run):
    k, recs, s = run
    # the first step of a death (the detection) takes the life and asks for the death sound
    for name, before in (("d1", STARTING_LIVES), ("d2", STARTING_LIVES - 1), ("d3", STARTING_LIVES - 2)):
        idx = k[name]
        assert recs[idx[0] - 1]["lives"] == before and recs[idx[0]]["lives"] == before - 1
        assert recs[idx[0]]["fl_phase"] == FL_DEATH and mu_history(recs, idx[0] - 1, idx[0]) == [(MU_DEATH, recs[idx[0]]["mu_area"])]
        assert all(recs[i]["lives"] == before - 1 for i in idx)
    assert all(recs[i]["fl_mode"] != FM_OVER and recs[i]["fl_mode"] != FM_CHOICE for n in ("d1", "d2") for i in k[n])        # no Game Over while a life is left
    assert all(recs[i]["fl_phase"] != FL_DEATH or recs[i]["ph_state"] == DEAD for i in k["d1"])
    assert any(recs[i]["fl_mode"] == FM_OVER for i in k["d3"]) and recs[k["d3"][-1]]["fl_mode"] == FM_CHOICE and recs[k["d3"][-1]]["lives"] == 0
@emulator
def test_a_death_with_lives_left_shows_the_ready_screen_with_the_remaining_lives_and_respawns(built, run):
    k, recs, s = run
    idx = k["d1"]
    assert ready_calls(recs, idx) == READY
    nt, _ = nametables(s.result, k["snap_d1"])
    check_picture(nt, {17: row_of(built.text["ready"]), 19: row_of(f"{built.text.get('lives', 'LIVES')} {STARTING_LIVES - 1}")})
    # death sound, the music stops at black, the ready jingle, the Area music at the start of the fade-in; no Area_Intro
    assert mu_history(recs, idx[0] - 1, idx[-1]) == [(MU_DEATH, 0), (MU_STOP, 0), (MU_READY, 0), (MU_AREA, 0)]
    e = recs[idx[-1]]
    assert e["fl_phase"] == FL_PLAY and e["fd_phase"] == 0 and (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == (START, *START_POS)     # R44.6: no Checkpoint, the Room entry
    assert all(recs[i]["fd_phase"] != FP_INTRO for i in idx)
    e2 = recs[k["d2"][-1]]
    assert (e2["rl_index"], e2[("ph_x", 1)], e2[("ph_y", 1)]) == (HUB, *HUB_CP)                                          # the Checkpoint of hub
    assert mu_history(recs, k["d2"][0] - 1, k["d2"][-1]) == [(MU_DEATH, 0), (MU_STOP, 0), (MU_READY, 0), (MU_AREA, 0)]
@emulator
def test_after_a_death_health_is_full_the_temporary_weapon_is_gone_and_ammo_flags_abilities_and_maxima_are_unchanged(run):
    k, recs, s = run
    before = recs[k["d1_pre"]]
    assert before["wpn_tmp_type"] == 1 and before["ph_health"] == 20 and before["wpn_ammo"] & 0xFFFF == 0x0204
    for name in ("d1", "d2", "d4"):
        e = recs[k[name][-1]]
        assert e["ph_health"] == 77 and e["wpn_tmp_type"] == 0xFF and e["ph_state"] != DEAD          # R51.11: full Health (the maximum 77), no Temporary_Weapon
        for key in KEEP:
            assert e[key] == before[key], (name, key)                    # R44.17, R51.11
@emulator
def test_game_over_shows_the_text_for_the_game_over_time_and_then_the_choice_with_continue_selected(built, run):
    k, recs, s = run
    idx = k["d3"]
    assert screen_calls(recs, idx, FM_OVER) == OVER                                     # R51.10: the game over time
    assert mu_history(recs, idx[0] - 1, idx[-1]) == [(MU_DEATH, 0), (MU_STOP, 0), (MU_OVER, 0)]       # no ready jingle, no Area music
    t = built.text
    nt, _ = nametables(s.result, k["snap_over"])
    check_picture(nt, {17: row_of(t["game_over"])})
    assert recs[k["d3_early"]]["fl_mode"] == FM_OVER and recs[k["d3_early"]]["lives"] == 0 and recs[k["d3_early"]]["fl_phase"] == FL_FADE      # START before the choice changed nothing
    nt, _ = nametables(s.result, k["snap_choice"])
    off_c, on_c, off_e, on_e = cursor_rows(built)
    check_picture(nt, {17: row_of(t["game_over"]), 18: on_c, 19: off_e})                                 # R51.19: CONTINUE selected
    c = recs[k["choice0"]]
    assert c["fl_mode"] == FM_CHOICE and c["fl_sel"] == 0 and c["lives"] == 0 and c["fl_phase"] == FL_FADE
@emulator
def test_up_and_down_move_the_selection_and_start_confirms(built, run):
    k, recs, s = run
    assert recs[k["on_end"]]["fl_sel"] == 1 and recs[k["on_continue"]]["fl_sel"] == 0 and recs[k["on_end2"]]["fl_sel"] == 1 and recs[k["on_continue2"]]["fl_sel"] == 0
    nt, _ = nametables(s.result, k["snap_end"])
    off_c, on_c, off_e, on_e = cursor_rows(built)
    check_picture(nt, {17: row_of(built.text["game_over"]), 18: off_c, 19: on_e})
    assert recs[k["on_continue2"]]["fl_mode"] == FM_CHOICE and recs[k["on_continue2"]]["lives"] == 0     # moving confirms nothing
@emulator
def test_continue_gives_the_ready_screen_with_the_starting_lives_at_the_checkpoint_and_keeps_everything_else(built, run):
    k, recs, s = run
    before = recs[k["choice0"]]
    conf = recs[k["confirm"]]
    assert conf["lives"] == STARTING_LIVES and conf["fl_mode"] == FM_READY and conf["ph_health"] == 77 and conf["wpn_tmp_type"] == 0xFF       # R51.20 on the confirming frame
    idx = k["cont"]
    assert ready_calls(recs, idx) == READY
    assert mu_history(recs, k["confirm"] - 1, idx[-1]) == [(MU_READY, 0), (MU_AREA, 0)]                  # the music had stopped at black; the Area music at the fade-in; no Area_Intro
    nt, _ = nametables(s.result, k["snap_cont"])
    check_picture(nt, {17: row_of(built.text["ready"]), 19: row_of(f"{built.text.get('lives', 'LIVES')} {STARTING_LIVES}")})
    e = recs[idx[-1]]
    assert e["fl_phase"] == FL_PLAY and e["fd_phase"] == 0 and e["lives"] == STARTING_LIVES and e["ph_health"] == 77 and e["wpn_tmp_type"] == 0xFF
    assert (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == (HUB, *HUB_CP) and (e["rs_room"], e["rs_x"], e["rs_y"]) == (HUB, *HUB_CP)       # R51.22: the Respawn_Location of the death
    for key in KEEP:
        assert e[key] == before[key] == recs[k["d1_pre"]][key], key
    assert all(recs[i]["fd_phase"] != FP_INTRO for i in idx)
@emulator
def test_any_number_of_continues_and_end_reaches_the_title_and_a_new_game_resets_everything(built, run):
    k, recs, s = run
    assert recs[k["d4"][-1]]["lives"] == STARTING_LIVES - 1                                              # the lives of the Continue are used up again
    assert recs[k["d6"][-1]]["fl_mode"] == FM_CHOICE and recs[k["d6"][-1]]["lives"] == 0                 # the second Game Over
    e = recs[k["cont2"][-1]]
    assert e["lives"] == STARTING_LIVES and e["fl_phase"] == FL_PLAY and e["ph_health"] == 77            # the second Continue
    assert recs[k["d9"][-1]]["fl_mode"] == FM_CHOICE and recs[k["d9"][-1]]["lives"] == 0                 # the third Game Over
    assert recs[k["end_press"] - 1]["fl_sel"] == 1 and recs[k["end_press"]]["fl_mode"] == FM_TITLE
    t = recs[k["end"][-1]]
    assert t["fl_mode"] == FM_TITLE and t["fl_phase"] == FL_FADE and t["fd_phase"] == FP_READY and t["fl_titles"] == 1 and recs[k["end_press"] - 1]["fl_titles"] == 0      # R51.21: the title (part B), on the black screen
    assert [r for r, _ in mu_history(recs, k["end_press"], k["end"][-1])] == [MU_TITLE]                  # the title music starts once
    n = recs[k["new2_end"]]
    assert n["fl_phase"] == FL_PLAY and n["lives"] == STARTING_LIVES and n["ph_health"] == 50 and n["player_health_max"] == 50
    assert n["collected_flags"] == 0 and n["defeated_flags"] == 0 and n["ability_mask"] == 0 and n["wpn_ammo"] == recs[k["new_end"]]["wpn_ammo"]
    assert (n["rl_index"], n[("ph_x", 1)], n[("ph_y", 1)]) == (START, *START_POS)
# ------------------------------------------------------------------------------------------------ the random sequence (R51.14, R51.22)
def random_scenario(b, seed, events):
    """A seeded sequence of deaths; at Game Over a random walk of the choice and CONTINUE or END (END then a New Game). The model: lives, Game Over iff lives reach 0."""
    rnd = random.Random(seed)
    s, expect = Run(b), []
    s.load(START, *START_POS)
    s.new_game(START, *START_POS)
    start = len(s.steps) - 1
    s.write(("collected_flags", 0, 0x5A, 1), ("collected_flags", 31, 0xA5, 1), ("defeated_flags", 0, 0x0A050C03, 4), ("ability_mask", 0, 0x0123, 2), ("wpn_ammo", 0, 4, 1), ("wpn_ammo", 5, 7, 1))
    snapshot = len(s.steps) - 1
    lives, kept = STARTING_LIVES, True
    for _ in range(events):
        s.write(("wpn_tmp_type", 0, rnd.randrange(0, 3), 1), ("ph_health", 0, rnd.randrange(1, 40), 1))
        lives -= 1
        if lives > 0:
            idx = s.die(TO_PLAY)
            expect.append(("respawn", idx[-1], lives))
            continue
        idx = s.die(TO_CHOICE)
        expect.append(("over", idx[-1], 0))
        for _ in range(rnd.randrange(0, 5)):
            s.press(rnd.choice((UP, DOWN)))
        sel = 0                                                 # the model of the selection: every Up or Down toggles it
        for st in s.steps[idx[-1] + 1:]:
            if st.pad & (UP | DOWN):
                sel ^= 1
        if sel == 1 and rnd.random() < 0.6:
            s.press(PAD_START)                                  # END
            s.frames(30)
            end = len(s.steps) - 1
            expect.append(("title", end, 0))
            s.new_game(START, *START_POS)
            expect.append(("new", len(s.steps) - 1, STARTING_LIVES))
            lives, kept = STARTING_LIVES, False
            s.write(("collected_flags", 0, 0x5A, 1), ("collected_flags", 31, 0xA5, 1), ("defeated_flags", 0, 0x0A050C03, 4), ("ability_mask", 0, 0x0123, 2), ("wpn_ammo", 0, 4, 1), ("wpn_ammo", 5, 7, 1))
            snapshot = len(s.steps) - 1
        else:
            if sel == 1:
                s.press(UP)
            s.add(Step(32, pad=PAD_START))
            idx = s.frames(TO_PLAY)
            lives = STARTING_LIVES
            expect.append(("continue", idx[-1], lives))
    return s, expect, snapshot, start
@emulator
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_random_sequence_of_deaths_and_continues_keeps_the_lives_rule_and_the_state(built, seed):
    s, expect, snap, start = random_scenario(built, seed, 22)
    recs = s.run()
    keep = ("collected_flags", "defeated_flags", "ability_mask", "wpn_ammo", "player_health_max")
    base = recs[snap]
    assert any(e[0] == "over" for e in expect) and any(e[0] == "continue" for e in expect)
    for what, i, lives in expect:
        r = recs[i]
        if what == "respawn":
            assert r["lives"] == lives and r["fl_phase"] == FL_PLAY and r["ph_health"] == 50 and r["wpn_tmp_type"] == 0xFF and r["fl_mode"] != FM_OVER
        elif what == "over":
            assert r["lives"] == 0 and r["fl_mode"] == FM_CHOICE and r["fl_phase"] == FL_FADE and r["fl_sel"] in (0, 1)       # Game Over iff the lives reached 0 (R51.14)
        elif what == "continue":
            assert r["lives"] == STARTING_LIVES and r["fl_phase"] == FL_PLAY and r["ph_health"] == 50 and r["wpn_tmp_type"] == 0xFF         # R51.20, R51.22
        elif what == "title":
            assert r["fl_mode"] == FM_TITLE and r["fl_phase"] == FL_FADE
        elif what == "new":
            assert r["lives"] == STARTING_LIVES and r["fl_phase"] == FL_PLAY and r["collected_flags"] == 0 and r["defeated_flags"] == 0 and r["ability_mask"] == 0 and r["wpn_ammo"] == recs[start]["wpn_ammo"]
            continue
        for key in keep:
            assert r[key] == base[key], (what, i, key)                                                                        # R51.11, R51.22, R44.17
    assert all(r["lives"] <= STARTING_LIVES for r in recs[1:])                                                                # never above the starting lives here, and a byte never wraps below 0
    # Game Over iff lives are 0: no record shows the Game Over screen with lives left
    assert all(r["lives"] == 0 for r in recs if r["fl_mode"] in (FM_OVER, FM_CHOICE) and r["fl_phase"] == FL_FADE)
# ------------------------------------------------------------------------------------------------ part B: the title and the Story_Scroll (R51.1 to R51.5, R45.25)
IDLE, SCROLL_STEP = 900, 2                              # the defaults of physics.yaml (the copy does not set them)
STORY_PREP, RING_PIXELS, WINDOW_PIXELS = 41, 448, 208   # flow_title.c: the calls that redraw the ring before the scroll, the ring of 56 rows, the window of 26 rows
A_BUTTON = 0x80
START_STATE = (0, 24, 168)                              # games/checkpoint_world/config/starting_state.yaml: Room start, entry (24, 168)
TO_READY_PLAY = READY + 1 + 17 + FADE + 6               # START on the title to the first PLAY frames (no fade out: the screen is black already)
def story_pos(r):
    return 8 * r["fl_m"] + r["fl_sub"]
def ring_camera(p):
    """The staged Camera of ring pixel p (flow_title.c, as rload.c stages a Vertical_Scrolling Room): page 0 from its tile row 4, then page 2."""
    return (32 + p, 0) if p < WINDOW_PIXELS else (p - WINDOW_PIXELS, 2)
def story_lines(b):
    return b.text["story"].rstrip().split("\n")
@pytest.fixture(scope="module")
def title_run(built):
    s, k = Run(built), {}
    s.load(START, *START_POS)
    s.write(("wp_a", 0, 0xFE, 1))
    k["boot"] = s.add(Step(31))                                                         # the title after power on (flow_title, the call flow_demo makes on the 10th frame)
    k["title"] = s.frames(FADE + 10, snap_at=FADE + 8)
    k["snap_title"] = s.snaps
    k["idle1"] = s.frames(IDLE + STORY_PREP + 200, snap_at=IDLE + STORY_PREP + 190)     # 900 idle frames, the Story_Scroll begins; a snapshot after about 90 pixels
    k["snap_story"] = s.snaps
    k["leave"] = s.press(PAD_START)                                                     # START during the scroll: back to the title, not a game
    k["after1"] = s.frames(30)
    k["idle2"] = s.frames(IDLE + STORY_PREP + 2 * RING_PIXELS + 60, snap_at=IDLE + STORY_PREP + 2 * RING_PIXELS + 60)    # the whole scroll, then the title again
    k["snap_back"] = s.snaps
    k["start"] = s.add(Step(32, pad=PAD_START))                                         # START on the title: a New Game
    k["play"] = s.frames(TO_READY_PLAY)
    # the state that a Continue keeps, three deaths from hub (Checkpoint), Game Over, CONTINUE
    s.write(*[("collected_flags", i, 31 - i, 1) for i in range(32)], ("defeated_flags", 0, 0x01020304, 4), ("ability_mask", 0, 0x0105, 2), ("player_health_max", 0, 66, 1), ("wpn_ammo", 0, 3, 1), ("wpn_ammo", 2, 5, 1))
    s.load(HUB, 120, 152)
    k["pre_death"] = len(s.steps) - 1
    s.die(TO_PLAY)
    s.die(TO_PLAY)
    k["over"] = s.die(TO_CHOICE)
    k["cont_press"] = s.add(Step(32, pad=PAD_START))
    k["cont"] = s.frames(TO_PLAY)
    # three more deaths, END, the title, a New Game from it
    s.die(TO_PLAY)
    s.die(TO_PLAY)
    s.die(TO_CHOICE)
    s.add(Step(31, [("wp_a", 0, 0xF3, 1)]))                                             # task 13A.5 part B: the Checkpoint of hub wrote a Save_Record; erase it (save_erase), so the title after END is the one without a menu, as this test checks (the menu is test_save_title.py's)
    s.press(DOWN)
    k["end_press"] = s.add(Step(32, pad=PAD_START))
    k["end"] = s.frames(30, snap_at=20)
    k["snap_end"] = s.snaps
    k["start2"] = s.add(Step(32, pad=PAD_START))
    k["play2"] = s.frames(TO_READY_PLAY)
    return k, s.run(), s
def title_rows(b):
    return {17: row_of(b.text["title"]), 19: row_of("PRESS START")}
@emulator
def test_the_rom_shows_the_title_with_the_title_text_and_press_start_and_requests_the_title_music(built, title_run):
    k, recs, s = title_run
    idx = k["title"]
    assert recs[k["boot"]]["wp_result"] == 0 and recs[k["boot"]]["fl_titles"] == 1                  # FD_STARTED; the title shown once
    assert recs[idx[-1]]["fl_mode"] == FM_TITLE and recs[idx[-1]]["fd_phase"] == FP_READY and recs[idx[-1]]["fl_phase"] == FL_FADE
    assert [r for r, _ in mu_history(recs, k["boot"] - 1, idx[-1])] == [MU_STOP, MU_TITLE]          # R51.1: the title music begins on the title
    nt, _ = nametables(s.result, k["snap_title"])
    check_picture(nt, title_rows(built))                                                            # R45.25: inside the Title_Safe_Area
@emulator
def test_after_the_idle_time_the_story_scrolls_one_pixel_every_scroll_step_frames_through_the_ppu_queue(built, title_run):
    k, recs, s = title_run
    idx = [*k["title"], *k["idle1"]]
    first = next(i for i in idx if recs[i]["fl_mode"] == FM_STORY)
    calls = [i for i in idx if i < first and recs[i]["fl_mode"] == FM_TITLE and recs[i]["fd_phase"] == FP_READY]
    assert len(calls) == IDLE                                                                       # R51.3: the title idle time (900 frames), counted in title frames
    story = [i for i in idx if i >= first]
    assert all(recs[i]["fl_mode"] == FM_STORY for i in story)
    moving = [i for i in story if recs[i]["fl_t"] == STORY_PREP]                                     # from the last of the 41 calls that redraw the ring
    assert moving[0] == story[STORY_PREP]
    for j, i in enumerate(moving):
        p = story_pos(recs[i])
        assert p == j // SCROLL_STEP, (j, p)                                                         # one pixel every 2 frames
        assert (recs[i]["stream_cam_y"], recs[i]["stream_cam_nt"]) == ring_camera(p)                 # upward: the Camera moves down the ring
    assert story_pos(recs[moving[-1]]) >= 80
    # the PPU queue: one entry a frame (at most 32 data bytes, inside PPU_FLUSH_BUDGET 80), nothing left over, every line of the story drawn (none dropped)
    assert all(recs[i]["ppu_last_bytes"] <= 32 for i in story) and recs[story[-1]]["ppu_deferred"] == recs[story[0] - 1]["ppu_deferred"]
    nt, _ = nametables(s.result, k["snap_story"])
    lines = story_lines(built)
    for n, line in enumerate(lines):
        row = nt[0x800 + 32 * n:0x800 + 32 * n + 32]
        assert row == row_of(line), (n, row.hex())
        used = [c for c, t in enumerate(row) if t]
        assert not used or (min(used) >= 2 and max(used) <= 29)                                      # R45.25
    assert nt[0x800 + 32 * len(lines):0x800 + 32 * (len(lines) + 2)] == bytes(64)
    assert nt[0xBC0:0xC00] == bytes([0xFF] * 64) and nt[0x3C8:0x400] == bytes([0xFF] * 56)          # palette 3 under the story (the HUD's attribute row 0 is left alone)
    assert [r for r, _ in mu_history(recs, k["title"][-1], story[-1])] == []                        # the title music plays on: no new request
@emulator
def test_a_button_during_the_scroll_returns_to_the_title_without_a_game_and_without_restarting_the_music(built, title_run):
    k, recs, s = title_run
    press = k["leave"] - 1
    assert recs[press - 1]["fl_mode"] == FM_STORY and recs[press]["fl_mode"] == FM_TITLE
    assert recs[press]["fl_t"] == 0 and (recs[press]["stream_cam_y"], recs[press]["stream_cam_nt"]) == (32, 0)
    after = [k["leave"], *k["after1"]]
    assert all(recs[i]["fl_mode"] == FM_TITLE and recs[i]["fl_phase"] == FL_FADE and recs[i]["fd_phase"] == FP_READY for i in after)     # R51.4: the press is no menu selection
    assert [recs[i]["fl_t"] for i in after] == list(range(1, len(after) + 1))                          # the idle time restarts
    assert recs[k["after1"][-1]]["mu_seq"] == recs[k["title"][-1]]["mu_seq"]                          # the music was not started again
@emulator
def test_the_end_of_the_story_returns_to_the_title_and_the_idle_time_restarts(built, title_run):
    k, recs, s = title_run
    idx = k["idle2"]
    story = [i for i in idx if recs[i]["fl_mode"] == FM_STORY]
    assert len(story) == STORY_PREP + SCROLL_STEP * RING_PIXELS                                       # the whole ring: the story text and the title picture again
    back = story[-1] + 1
    assert recs[back]["fl_mode"] == FM_TITLE and recs[back]["fl_t"] == 0 and (recs[back]["stream_cam_y"], recs[back]["stream_cam_nt"]) == (32, 0)
    assert [recs[i]["fl_t"] for i in range(back, idx[-1] + 1)] == list(range(0, idx[-1] + 1 - back))
    assert recs[idx[-1]]["mu_seq"] == recs[k["title"][-1]]["mu_seq"] and recs[idx[-1]]["ppu_deferred"] == recs[idx[0]]["ppu_deferred"]
    assert max(recs[i]["ppu_last_bytes"] for i in idx) <= 32
    nt, _ = nametables(s.result, k["snap_back"])
    check_picture(nt, title_rows(built))
@emulator
def test_start_on_the_title_shows_the_ready_screen_and_then_plays_at_the_starting_state(built, title_run):
    k, recs, s = title_run
    idx = k["play"]
    assert ready_calls(recs, idx) == READY
    assert [r for r, _ in mu_history(recs, k["start"] - 1, idx[-1])] == [MU_READY, MU_AREA]          # R51.5: no fade out again (black already), the ready jingle, the Area music
    e = recs[idx[-1]]
    assert e["fl_phase"] == FL_PLAY and e["lives"] == STARTING_LIVES and (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == START_STATE
    assert (e["rs_room"], e["rs_x"], e["rs_y"]) == START_STATE                                        # R51.8: the Respawn_Location of a New Game
@emulator
def test_continue_keeps_the_state_of_the_death_and_end_and_a_new_game_from_the_title_reset_it(built, title_run):
    k, recs, s = title_run
    pre, over, cont = recs[k["pre_death"]], recs[k["over"][-1]], recs[k["cont"][-1]]
    assert over["fl_mode"] == FM_CHOICE and over["lives"] == 0 and over["fl_sel"] == 0             # three deaths: Game Over, the choice, CONTINUE selected
    assert cont["fl_phase"] == FL_PLAY and cont["lives"] == STARTING_LIVES and (cont["rl_index"], cont[("ph_x", 1)], cont[("ph_y", 1)]) == (HUB, *HUB_CP)
    for key in KEEP:
        assert cont[key] == pre[key], key                                                            # R51.22
    t = recs[k["end"][-1]]
    assert t["fl_mode"] == FM_TITLE and t["fl_titles"] == 2 and [r for r, _ in mu_history(recs, k["end_press"] - 1, k["end"][-1])] == [MU_TITLE]
    nt, _ = nametables(s.result, k["snap_end"])
    check_picture(nt, title_rows(built))                                                            # END gives the title (R51.21)
    n = recs[k["play2"][-1]]
    first = recs[k["play"][-1]]
    assert n["fl_phase"] == FL_PLAY and n["lives"] == STARTING_LIVES and (n["rl_index"], n[("ph_x", 1)], n[("ph_y", 1)]) == START_STATE
    assert n["collected_flags"] == 0 and n["defeated_flags"] == 0 and n["ability_mask"] == 0 and n["player_health_max"] == 50 and n["wpn_ammo"] == first["wpn_ammo"]      # R51.21
# ------------------------------------------------------------------------------------------------ part B: no story text, the build, the free-running ROM
@pytest.fixture(scope="module")
def nostory(tmp_path_factory):
    root = tmp_path_factory.mktemp("flownostory")
    game = root / "checkpoint_world"
    shutil.copytree(PROJECT, game)
    text = yaml.safe_load((game / "config" / "text.yaml").read_text())
    del text["story"]
    (game / "config" / "text.yaml").write_text(yaml.safe_dump(text))
    with (game / "config" / "physics.yaml").open("a") as f:
        f.write("\ntitle_idle_frames: 300\n")
    err = io.StringIO()
    assert build_project(game, root / "build", flow=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
    out = root / "build" / "checkpoint_world-flow"
    b = type("B", (), {})()
    b.rom, b.sym = out / "checkpoint_world-flow.nes", load_symbols(out / "checkpoint_world-flow.lbl")
    b.header = (out / "generated" / "config_generated.h").read_text()
    hb = next(x for x in yaml.safe_load((game / "config" / "sprites.yaml").read_text())["sprites"] if x["name"] == "hero")["hitbox"]
    b.hitbox = (hb["offset_x"], hb["offset_y"], hb["width"], hb["height"])
    return b
@emulator
def test_without_story_text_the_story_scroll_never_begins_and_the_idle_time_starts_again(nostory):
    assert "#define FLOW_STORY_LINES                 0" in nostory.header
    s = Run(nostory)
    s.load(START, *START_POS)
    s.write(("wp_a", 0, 0xFE, 1))
    s.add(Step(31))
    idx = s.frames(FADE + 2 * 300 + 40)
    recs = s.run()
    title = [i for i in idx if recs[i]["fl_mode"] == FM_TITLE and recs[i]["fd_phase"] == FP_READY]
    assert all(recs[i]["fl_mode"] != FM_STORY for i in idx)                                         # R51.4
    assert max(recs[i]["fl_t"] for i in title) == 299 and sum(1 for i in title if recs[i]["fl_t"] == 0) >= 2
FREE_LUA = r"""
-- the free-running --flow ROM: no probe; the recording is the controller. One record a frame from frame 10.
local out = {}
on_frame(function(f)
  if f >= 10 then
    out[#out + 1] = string.format("%02x%02x%02x%02x%02x%02x%04x", rd8("fl_phase"), rd8("fl_mode"), rd8("fl_titles"), rd8("lives"), rd8("ph_state"), rd8("rl_index"), rd16(sym("ph_x") + 1))
  end
  if f == LAST then
    info("records", table.concat(out, ","))
    expect_true("records", #out > 0)
    finish()
    return true
  end
end)
"""
@emulator
def test_the_free_running_rom_boots_to_the_title_starts_a_game_with_start_and_select_is_the_stand_in_death(built):
    from harness.runner import run_rom
    rec = [0] * 80 + [PAD_START] + [0] * 140 + [0x01] * 40 + [0] * 5 + [0x20] + [0] * 20          # START, then Right held (the Player walks), then SELECT
    result = run_rom(built.rom, built.sym, f"LAST = {len(rec)}\n" + FREE_LUA, recording=rec, save_ram=ERASED_SLOT, timeout_s=120, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    rows = [tuple(int(r[2 * j:2 * j + 2], 16) for j in range(6)) + (int(r[12:16], 16),) for r in result.info["records"].split(",")]
    at = lambda f: rows[f - 10]                                                                       # noqa: E731
    assert at(79)[1] == FM_TITLE and at(79)[0] == FL_FADE and at(79)[2] == 1                          # the ROM boots to the title (R51.1)
    play = [f for f in range(81, 221) if at(f)[0] == FL_PLAY]
    assert play and at(play[0])[5] == START_STATE[0] and at(play[0])[6] == START_STATE[1]             # START: Ready_Screen, then PLAY at the Starting_State
    assert at(260)[6] > START_STATE[1]                                                                # Right moves the Player (the Physics_Step runs)
    assert at(len(rec) - 1)[0] == FL_DEATH and at(len(rec) - 1)[3] == STARTING_LIVES - 1             # SELECT: the stand-in death takes a life

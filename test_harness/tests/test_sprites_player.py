"""Task 13.3 part D: the Player is drawn by the OAM builder from its `sprite_table` entry in the --sprites ROM (games/sprite_demo; R3.10 to R3.12, R19.2, R30.7, R30.22, R51.10, 9.4).
One emulator run of the real loop (no entity poked into the builder): the harness holds buttons, reads the state at the entry of `oam_build` and the OAM when it is done. The run:
  builds   1 to  30  stands (idle)                  31 to  70  walks right      71 to  90  walks left      96 to 120  holds A (jump, fall, landing)
  builds 140 to 179  has ph_inv poked to 30 (the invincibility flicker; restored after the build, so the game does not see it)
  builds 180 to 189  has ph_y poked to -8 (the Player half above the Playfield; restored after the build)
  then the Player is put at the east Doorway of `start` and walks right (Transition_Scroll into `hub`), is put on the spikes of `hub` with 10 Health (it dies), waits 90 frames dead, presses SELECT
  (the respawn fade, tf_mode 2) and runs 20 frames after the fade.
A Python model of the builder (test_sprites_builder.Model, from data/sprite_table.bin) gives the expected Player entries of every build from the captured state, so tile ids, palette, flip, the
mirror position and the Animation step are all read from the table. Long tests: none (one run, under a minute)."""
from __future__ import annotations
from dataclasses import dataclass
import pytest
from harness import run_rom
from test_sprites_builder import Built, Model, HERO, IDLE, WALK, JUMP, HIDDEN, PLAYFIELD_ROWS
emulator = pytest.mark.emulator
FALL, LAND, CLIMB, HURT, DEATH, ATTACK = 3, 4, 5, 6, 7, 9
ST_GROUNDED, ST_AIRBORNE, ST_DEAD, ST_TRANSITION = 0, 1, 6, 8
PH_FACING_LEFT, PH_ATTACKING = 0x02, 0x04
FIELDS = ("n", "tf", "room", "cam", "rtype", "txp", "txy", "px", "py", "flags", "state", "vx", "vy", "land", "inv", "frames", "health")
LUA = """
local CPUMEM = emu.memType.nesMemory
local pad_now, n, stage, t_stage, seen_fade = 0, 0, 0, 0, false
local saved = nil
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local cur = nil
local function poke_pos(x, y) wr16(sym('ph_x') + 1, x); wr16(sym('ph_y') + 1, y); wr16('ph_vx', 0); wr16('ph_vy', 0) end
on_exec('oam_build', function()
  local b = n + 1                       -- the number of this build (n counts the builds that are done: during a fade the entry is reached twice per frame, the second time before the first is done)
  if b == 31 then pad_now = 1 elseif b == 71 then pad_now = 2 elseif b == 91 then pad_now = 0 elseif b == 96 then pad_now = 0x80 elseif b == 121 then pad_now = 0 end
  saved = nil
  if b >= 140 and b < 180 then saved = { 'inv', rd8('ph_inv') }; wr8('ph_inv', 30) end
  if b >= 180 and b < 190 then saved = { 'y', rd16(sym('ph_y') + 1) }; wr16(sym('ph_y') + 1, 65536 - 8) end
  local tfm, room, st = rd8('tf_mode'), rd8('rl_index'), rd8('ph_state')
  if b == 200 then poke_pos(730, 152); pad_now = 1; stage = 1
  elseif stage == 1 and tfm == 1 then stage = 2
  elseif stage == 2 and tfm == 0 and room == 2 then stage = 3; t_stage = b
  elseif stage == 3 and b == t_stage + 10 then pad_now = 0; wr8('ph_health', 10); poke_pos(144, 152); stage = 4
  elseif stage == 4 and st == 6 then stage = 5; t_stage = b
  elseif stage == 5 and b == t_stage + 90 then pad_now = 0x20
  elseif stage == 5 and b == t_stage + 93 then pad_now = 0; stage = 6
  elseif stage == 6 and tfm == 2 then stage = 7; seen_fade = true
  elseif stage == 7 and tfm == 0 and st == 0 then stage = 8; t_stage = b
  end
  cur = table.concat({ b, tfm, room, rd16('rl_cam'), rd8('rl_type'), s16('tx_px'), s16('tx_py'), s16(sym('ph_x') + 1), s16(sym('ph_y') + 1), rd8('ph_flags'), st,
                       s16('ph_vx'), s16('ph_vy'), rd8('ph_land'), rd8('ph_inv'), rd16('playtest_frames'), rd8('ph_health') }, ',')
end)
on_exec('oam_build_done', function()
  if cur == nil then return end
  n = n + 1
  local t, vis, miny = {}, 0, 255
  for k = 0, 63 do
    local y = emu.read(sym('oam_buf') + 4 * k, CPUMEM)
    if y < 0xEF then vis = vis + 1; if y < miny then miny = y end end
  end
  for k = 0, 47 do t[#t + 1] = emu.read(sym('oam_buf') + k, CPUMEM) end
  info('c' .. n, cur .. ':' .. table.concat(t, ',') .. ':' .. vis .. ',' .. miny)
  if saved ~= nil then
    if saved[1] == 'inv' then wr8('ph_inv', saved[2]) else wr16(sym('ph_y') + 1, saved[2] + 65536) end
  end
  if (stage == 8 and n >= t_stage + 20) or n >= 1500 then info('last', n); info('stage', stage); expect_true('session done', true); finish() end
end)
"""
@dataclass
class Cap:
    s: dict
    oam: list[tuple]
    visible: int
    miny: int
def parse(result):
    caps = []
    for k in range(1, int(result.info["last"]) + 1):
        head, data, tail = result.info[f"c{k}"].split(":")
        s = dict(zip(FIELDS, (int(v) for v in head.split(","))))
        oam = [tuple(int(v) for v in data.split(",")[i:i + 4]) for i in range(0, 48, 4)]
        visible, miny = (int(v) for v in tail.split(","))
        caps.append(Cap(s, oam, visible, miny))
    return caps
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("sprites_player"))
@pytest.fixture(scope="module")
def session(built):
    result = run_rom(built.rom, built.sym, LUA, timeout_s=200, allow_lag=True)
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(result.info["stage"]) == 8, f"the scripted session stopped at stage {result.info['stage']} (build {result.info['last']})"
    return parse(result)
# ---------------------------------------------------------------------------------------------------- what the builder must do, from the state of the build
def wanted_anim(s):
    """The Animation id of the Player (oam_build.s `player`): by ph_state, refined for grounded and airborne."""
    st = s["state"]
    if st in (ST_GROUNDED, ST_AIRBORNE):
        if s["flags"] & PH_ATTACKING:
            return ATTACK
        if st == ST_AIRBORNE:
            return JUMP if s["vy"] <= 0 else FALL
        return LAND if s["land"] else (WALK if s["vx"] != 0 else IDLE)
    return {3: CLIMB, 5: HURT, ST_DEAD: DEATH}.get(st, IDLE)
def hidden_by_flicker(s):
    return s["tf"] == 0 and s["inv"] != 0 and s["state"] != ST_DEAD and (s["frames"] & 2) != 0
def is_drawn(s):
    return s["tf"] != 2 and not hidden_by_flicker(s)
def position(s):
    if s["tf"] == 1:
        return s["txp"], s["txy"]
    x, y = s["px"], s["py"]
    return (x, y - s["cam"]) if s["rtype"] == 2 else (x - s["cam"], y)
def expected_player(built, model, s):
    x, y = position(s)
    left = bool(s["flags"] & PH_FACING_LEFT)
    rem = [built.budget[0]]
    return model.entity(HERO, "P", wanted_anim(s), x, y, left, rem, player=True)
def replay(built, caps):
    """Run the model over the captured builds; returns, per build, the expected Player entries (None when the Player is not drawn)."""
    m = Model(built)
    return [expected_player(built, m, c.s) if is_drawn(c.s) else None for c in caps]
def hero_frame_of(built, got):
    """The hero frame (0 or 1) whose Tiles the six Player entries show, from the probe Sprite that differs between the frames."""
    f0, f1 = built.sprites[HERO].frames[0], built.sprites[HERO].frames[1]
    j = next(k for k in range(len(f0)) if f0[k][0] != f1[k][0])
    return [f0[j][0], f1[j][0]].index(got[j][1])
# ---------------------------------------------------------------------------------------------------- the tests
@emulator
def test_the_hero_definition_has_the_animations_the_player_draw_uses(built):
    hero = built.sprites[HERO]
    by_id = {a[0]: a for a in hero.animations}
    assert hero.sprite_count == 6 and hero.palette == 0
    assert {IDLE, WALK, JUMP, FALL, LAND, CLIMB, HURT, DEATH, ATTACK} <= set(by_id)
    assert by_id[DEATH][1] is False and by_id[JUMP][1] is False and by_id[LAND][1] is False and by_id[WALK][1] is True


@emulator
def test_every_player_entry_comes_from_the_sprite_table_tile_palette_flip_and_position(built, session):
    want = replay(built, session)
    drawn = 0
    for c, w in zip(session, want):
        if w is None:
            continue
        drawn += 1
        assert c.oam[:len(w)] == w, f"build {c.s['n']}: got {c.oam[:len(w)]}\nwant {w}"
        assert all(e[0] >= HIDDEN for e in c.oam[len(w):]), f"build {c.s['n']}: entries after the Player are not hidden"
    assert drawn > 300 and sum(1 for w in want if w) > 300


@emulator
def test_idle_stays_on_frame_0_and_walking_steps_8_frames_per_step_in_both_directions(built, session):
    want = replay(built, session)
    idle = [hero_frame_of(built, w) for c, w in zip(session[:30], want) if wanted_anim(c.s) == IDLE]
    assert len(idle) >= 25 and set(idle) == {0}
    for lo, hi, left in ((31, 70, False), (71, 90, True)):
        seq = [(hero_frame_of(built, want[k]), session[k].s) for k in range(lo, hi) if wanted_anim(session[k].s) == WALK]
        assert len(seq) >= 15 and all(bool(s["flags"] & PH_FACING_LEFT) == left for _, s in seq)
        frames = [f for f, _ in seq]
        assert set(frames) == {0, 1}                                  # the walk shows both frames; a run of one frame is 8 builds (the step duration)
        runs, cur = [], 1
        for a, b in zip(frames, frames[1:]):
            if a == b:
                cur += 1
            else:
                runs.append(cur); cur = 1
        assert runs and all(r == 8 for r in runs[1:]), runs
    assert any(c.s["flags"] & PH_FACING_LEFT and c.oam[0][2] & 0x40 for c in session[71:90])      # mirrored: the flip bit
    assert all(not (c.oam[0][2] & 0x40) for c in session[31:70])


@emulator
def test_a_left_facing_player_flips_in_place_and_covers_the_same_pixels_as_facing_right(built, session):
    """Decision 11 (replaces the Player mirror about the origin of decision 2): x' = x + (2 * d0x + (columns - 1) * 8) - dx, the flip bit set."""
    hero = built.sprites[HERO]
    for k in range(75, 90):
        c = session[k]
        assert c.s["flags"] & PH_FACING_LEFT
        x, y = position(c.s)
        frame = hero.frames[hero_frame_of(built, c.oam)]
        xs = [dx for _, dx, _ in frame]
        assert [(e[3], e[0] - 31) for e in c.oam[:6]] == [(x + min(xs) + max(xs) - dx, y + dy) for _, dx, dy in frame]
        assert {e[3] for e in c.oam[:6]} == {x + dx for dx in xs}                                  # the same columns as facing right
        hb = hero.hitbox
        assert min(e[3] for e in c.oam[:6]) <= x + hb.offset_x and max(e[3] for e in c.oam[:6]) + 7 >= x + hb.offset_x + hb.width - 1     # the drawn span holds the Player_Hitbox


@emulator
def test_jump_fall_and_the_landing_choose_their_animations(built, session):
    seen = [wanted_anim(c.s) for c in session[95:140]]
    assert JUMP in seen and FALL in seen and LAND in seen, sorted(set(seen))
    assert seen.index(JUMP) < seen.index(FALL) < seen.index(LAND)
    assert all(wanted_anim(c.s) == IDLE for c in session[140:150])


@emulator
def test_the_invincibility_flicker_hides_the_player_in_frames_2_and_3_of_every_four(built, session):
    flick = [c for c in session[139:179]]
    assert all(c.s["inv"] == 30 for c in flick)
    hidden = [c for c in flick if c.s["frames"] & 2]
    shown = [c for c in flick if not c.s["frames"] & 2]
    assert len(hidden) >= 15 and len(shown) >= 15
    assert all(c.visible == 0 for c in hidden)
    assert all(c.visible == 6 for c in shown)


@emulator
def test_no_sprite_row_is_written_above_the_playfield_top(built, session):
    cut = [c for c in session[180:189]]
    assert all(c.s["py"] == -8 for c in cut)
    hero = built.sprites[HERO]
    rows_in = [e for e in hero.frames[0] if -8 + e[2] >= 0]
    assert 0 < len(rows_in) < 6 and all(c.visible == len(rows_in) for c in cut)       # the top row of Tiles is cut, the others are drawn
    assert all(c.miny >= 31 for c in session if c.visible)                            # R30.22: no Y above the Playfield top (OAM Y = Y + 32 - 1)
    assert all(e[0] + 1 - 32 < PLAYFIELD_ROWS for c in session for e in c.oam if e[0] < HIDDEN)


@emulator
def test_a_transition_scroll_draws_the_player_at_the_scroll_position(built, session):
    scroll = [k for k, c in enumerate(session) if c.s["tf"] == 1]
    assert len(scroll) >= 10
    want = replay(built, session)
    hero = built.sprites[HERO]
    whole = 0
    for k in scroll:
        c = session[k]
        assert c.s["state"] == ST_TRANSITION and want[k] is not None and c.oam[:len(want[k])] == want[k] and c.visible == len(want[k])
        if len(want[k]) == 6:                                                       # the whole Player is on the screen: its Sprites are at (tx_px, tx_py) plus the table offsets
            whole += 1
            assert [(e[3], e[0] - 31) for e in c.oam[:6]] == [(c.s["txp"] + dx, c.s["txy"] + dy) for _, dx, dy in hero.frames[hero_frame_of(built, c.oam)]]
    assert whole >= 5
    assert len({session[k].s["txp"] for k in scroll}) > 3 or len({session[k].s["txy"] for k in scroll}) > 3     # the position moves with the scroll


@emulator
def test_the_death_sprites_appear_for_the_phase_and_stop_at_the_fade(built, session):
    dead = [k for k, c in enumerate(session) if c.s["state"] == ST_DEAD and c.s["tf"] == 0]
    assert len(dead) >= 90
    want = replay(built, session)
    assert all(want[k] and session[k].visible == 6 for k in dead)                     # drawn in every frame of the death phase (60 frames and the wait for SELECT)
    frames = [hero_frame_of(built, want[k]) for k in dead]
    runs, cur = [], 1
    for a, b in zip(frames, frames[1:]):
        if a == b:
            cur += 1
        else:
            runs.append(cur); cur = 1
    assert runs[:3] == [10, 10, 10] and frames[-1] == 1                               # the 4 steps of `death`: 10, 10, 10, then holds the last (R3.12)
    assert all(wanted_anim(session[k].s) == DEATH for k in dead)
    fade = [k for k, c in enumerate(session) if c.s["tf"] == 2]
    assert len(fade) >= 10 and fade[0] > dead[-1] - 5
    assert all(session[k].visible == 0 for k in fade)                                 # the Animation stops: nothing is drawn at the black frames


@emulator
def test_the_player_is_hidden_at_the_black_frames_and_drawn_again_at_the_entry_position(built, session):
    fade = [k for k, c in enumerate(session) if c.s["tf"] == 2]
    assert fade == list(range(fade[0], fade[-1] + 1))                                  # one fade, no gap
    after = session[fade[-1] + 1:]
    assert after and all(c.s["tf"] == 0 for c in after[:5])
    want = replay(built, session)
    first = fade[-1] + 1
    for k in range(first, len(session)):
        c = session[k]
        assert c.s["state"] == ST_GROUNDED and c.s["health"] == 50 and want[k] is not None and c.oam[:6] == want[k]
    c = session[first + 5]
    assert (c.s["px"], c.s["py"]) == (24, 152) and c.s["room"] == 0                    # the Respawn_Location: the Entry_Position of `start`
    assert wanted_anim(c.s) == IDLE and hero_frame_of(built, c.oam) == 0              # a new Animation: idle from its first step

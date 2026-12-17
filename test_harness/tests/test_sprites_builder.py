"""Task 13.3 part C2: the OAM builder core (engine/src/oam_build.s; R30.6 to R30.16, R30.21, R30.22, R30.25, R30.26, R3.10 to R3.12; P20; decisions 2, 4 and 5 of sprites-13-3.md).
The --sprites ROM (games/sprite_demo) calls `oam_build` once per frame from the tour loop, just before wait_frame. The Player is the real one (ph_x, ph_y, ph_flags, ph_state, rl_cam), poked
at the entry of the builder; the other six categories come from the test source in TESTBSS (os_n, os_x, os_yl/os_yh, os_spr, os_fl: bit 0 faces left, bits 1 to 7 the Animation id).
Every test is one emulator run of a plan: a list of frames, each with the RAM writes made when `oam_build` is entered (so they are atomic with the frame) and the OAM_Shadow_Buffer, the flicker counter and tf_mode captured when
the builder is done. A Python model of the builder (the Sprite_Definition from data/sprite_table.bin, the budgets from generated/sprite_budget.s) gives the expected OAM of each frame from the captured counter.
Sprite_Definitions of games/sprite_demo, in the order of their names: 0 hero (2 x 3 Tiles, Sprite_Palette 0; idle, walk looping, jump not looping), 1 spark (1 x 1, Sprite_Palette 1).
Long tests: none (each run is under a minute)."""
from __future__ import annotations
import random
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.sprites import decode_sprite_table
REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "games" / "sprite_demo"
emulator = pytest.mark.emulator
HERO, SPARK = 0, 1
IDLE, WALK, JUMP, TELEGRAPH = 0, 1, 2, 10          # TELEGRAPH is an Animation id that the hero does not define (part D gave it death, fall, land, climb, hurt, attack)
PLAYER_X, PLAYER_Y = 100, 100
OS_MAX = 22
PLAYFIELD_ROWS = 208
HIDDEN = 0xEF
@dataclass
class Ent:
    x: int = 50
    y: int = 60
    spr: int = SPARK
    left: bool = False
    anim: int = IDLE
class Built:
    def __init__(self, root: Path, project: Path = DEMO):
        assert build_project(project, root / "build", sprites=True) == 0
        out = root / "build" / f"{project.name}-sprites"
        self.rom = out / f"{project.name}-sprites.nes"
        self.sym = load_symbols(out / f"{project.name}-sprites.lbl")
        self.sprites = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())
        row = re.search(r"\.byte ([0-9, ]+)", (out / "generated" / "sprite_budget.s").read_text()).group(1)
        values = [int(v) for v in row.split(",")]
        self.budget, self.exempt = values[:7], values[7] == 1
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("sprites_builder"))
# ---------------------------------------------------------------------------------------------------- the plan: what to poke, what to read
@dataclass
class Frame:
    player: tuple[int, int, bool] = (PLAYER_X, PLAYER_Y, False)        # x, y (Playfield pixels, signed), faces left
    panim: int | None = None                                           # forced Animation id of the Player (None: by ph_state)
    cats: dict | None = None                                           # category 1 to 6 -> [Ent]
    reset_anim: bool = False                                           # every Animation state to "none" before this frame
    counter: int | None = None                                         # write the flicker counter before this frame
def slots(cats):
    """(category, index in the category, slot) in the order of the test source."""
    out, base = [], 0
    for c in range(1, 7):
        for i, e in enumerate((cats or {}).get(c, [])):
            out.append((c, i, base + i, e))
        base += len((cats or {}).get(c, []))
    return out
def writes_of(f: Frame):
    w = []
    x, y, left = f.player
    w += [("ph_x", 1, x & 255), ("ph_x", 2, (x >> 8) & 255), ("ph_y", 1, y & 255), ("ph_y", 2, (y >> 8) & 255), ("ph_flags", 0, 0x01 | (2 if left else 0)),
          ("ph_state", 0, 0), ("rl_cam", 0, 0), ("rl_cam", 1, 0), ("os_panim", 0, 0 if f.panim is None else f.panim + 1)]
    for c in range(1, 7):
        w.append(("os_n", c, len((f.cats or {}).get(c, []))))
    for c, i, s, e in slots(f.cats):
        w += [("os_x", s, e.x), ("os_yl", s, e.y & 255), ("os_yh", s, (e.y >> 8) & 255), ("os_spr", s, e.spr), ("os_fl", s, (1 if e.left else 0) | (e.anim << 1))]
    assert len(slots(f.cats)) <= OS_MAX
    if f.reset_anim:
        w += [("pan", 0, 0xFF)] + [("os_anim", 3 * s, 0xFF) for s in range(OS_MAX)]
    if f.counter is not None:
        w.append(("oam_flicker", 0, f.counter))
    return w
def lua_plan(frames):
    rows = ["{" + ",".join(f'{{"{n}",{o},{v}}}' for n, o, v in writes_of(f)) + "}" for f in frames]
    return "PLAN = {" + ",\n".join(rows) + "}\n"
LUA = """
local CPUMEM = emu.memType.nesMemory
local i = 1
local hooks = HOOKS_PLACEHOLDER
on_exec('oam_build', function()
  local p = PLAN[i]
  if p == nil then return end
  for _, w in ipairs(p) do wr8(sym(w[1]) + w[2], w[3]) end
end)
on_exec('oam_build_done', function()
  if PLAN[i] == nil then return end
  local t = {}
  for k = 0, 255 do t[#t + 1] = emu.read(sym('oam_buf') + k, CPUMEM) end
  info('cap_' .. i, rd8('oam_flicker') .. ',' .. rd8('tf_mode') .. ':' .. table.concat(t, ','))
  i = i + 1
  if PLAN[i] == nil then expect_true('plan done', true); finish() end
end)
"""
def run(built, frames, pre="", timeout=120):
    body = lua_plan(frames) + LUA.replace("HOOKS_PLACEHOLDER", "nil") + pre
    result = run_rom(built.rom, built.sym, body, timeout_s=timeout, allow_lag=True)
    assert result.ok, (result.failed, result.output[-1500:])
    caps = []
    for n in range(1, len(frames) + 1):
        head, data = result.info[f"cap_{n}"].split(":")
        counter, tf_mode = (int(v) for v in head.split(","))
        caps.append((counter, tf_mode, [int(v) for v in data.split(",")]))
    return result, caps
# ---------------------------------------------------------------------------------------------------- the model of the builder (R30, R3.10 to R3.12)
class Model:
    def __init__(self, built):
        self.b = built
        self.states = {}
    def anim_frame(self, spr, slot, wanted):
        sd = self.b.sprites[spr]
        if len(sd.frames) == 1:
            return 0                                    # one frame: no Animation state is kept
        by_id = {a[0]: a for a in sd.animations}
        aid, loop, steps = by_id.get(wanted) or by_id[IDLE]
        st = self.states.get(slot)
        if st is None or st[0] != aid:
            st = [aid, 0, steps[0][1]]
        frame = steps[st[1]][0]
        if st[2] > 0:
            st[2] -= 1
            if st[2] == 0:
                nxt = st[1] + 1
                if nxt >= len(steps):
                    if loop:
                        st[1], st[2] = 0, steps[0][1]
                else:
                    st[1], st[2] = nxt, steps[nxt][1]
        self.states[slot] = st
        return frame
    def entity(self, spr, slot, wanted, x, y, left, rem, player=False):
        sd = self.b.sprites[spr]
        frame = self.anim_frame(spr, slot, wanted)
        out = []
        xs = [t[1] for t in sd.frames[frame]]
        k_player = min(xs) + max(xs)                                    # K = 2 * d0x + (columns - 1) * 8
        for tile, dx, dy in sd.frames[frame]:
            if rem[0] == 0:
                break
            if left:
                dx = (k_player - dx) if player else (-dx - 8)           # decision 11: the Player flips in place (the frame's own columns reversed); decision 2 for every other entity
            sx, sy = x + dx, y + dy
            if not (0 <= sx <= 255 and 0 <= sy < PLAYFIELD_ROWS):
                continue
            out.append((sy + 31, tile, sd.palette | (0x40 if left else 0), sx))
            rem[0] -= 1
        return out
    def frame(self, f: Frame, counter: int):
        if f.reset_anim:
            self.states = {}
        b = self.b
        x, y, left = f.player
        rem = [b.budget[0]]
        player = self.entity(HERO, "P", IDLE if f.panim is None else f.panim, x, y, left, rem, player=True)
        cats = {}
        for c in range(1, 7):
            ents = [(i, s, e) for cc, i, s, e in slots(f.cats) if cc == c]
            n = len(ents)
            out = []
            if n and b.budget[c]:
                rem = [b.budget[c]]
                start = 0 if (c == 2 and b.exempt) else counter % n
                for k in range(n):
                    i, s, e = ents[(start + k) % n]
                    out += self.entity(e.spr, s, e.anim, e.x, e.y, e.left, rem)
                    if rem[0] == 0:
                        break
            cats[c] = out
        return player, cats
def step_probe(built):
    """Index of the first Player Sprite whose Tile differs between hero frames 0 and 1 (the Animation tests read the step from it)."""
    f0, f1 = built.sprites[HERO].frames[0], built.sprites[HERO].frames[1]
    return next((k for k in range(len(f0)) if f0[k][0] != f1[k][0]), None)
def entries(oam):
    return [tuple(oam[i:i + 4]) for i in range(0, 256, 4)]
def expect_oam(built, frames, caps):
    """Compare every captured OAM with the model; returns the model's (player, categories) per frame."""
    m = Model(built)
    result = []
    for n, (f, (counter, tf_mode, oam)) in enumerate(zip(frames, caps)):
        assert tf_mode == 0, f"frame {n}: tf_mode {tf_mode}: the plan needs a quiet loop"
        player, cats = m.frame(f, counter)
        want = player + [e for c in range(1, 7) for e in cats[c]]
        got = entries(oam)
        assert got[:len(want)] == want, f"frame {n} (counter {counter}):\n got {got[:len(want)]}\nwant {want}"
        assert all(e[0] >= HIDDEN for e in got[len(want):]), f"frame {n}: unused entries are not hidden (R30.9): {got[len(want):]}"
        result.append((player, cats))
    return result
def sparks(n, x0=10, y=60, **kw):
    return [Ent(x=x0 + 8 * i, y=y, **kw) for i in range(n)]
def full_cats():
    """Every category at its default budget (8, 8, 12, 20, 8, 4, 4): Player 6 entries; 1: hero + 2 sparks; 2: 2 heroes; 3: 3 heroes + 2 sparks; 4: hero + 2 sparks; 5 and 6: 4 sparks."""
    def h(x): return Ent(x=x, y=40, spr=HERO)
    return {1: [h(20)] + sparks(2, 40, 150), 2: [h(60), h(90)], 3: [h(120), h(150), h(180)] + sparks(2, 200, 150), 4: [h(10)] + sparks(2, 30, 190),
            5: sparks(4, 100, 190), 6: sparks(4, 140, 190)}
def category_ranges(built, cats):
    """First and last (excluded) OAM index of each category when every entity is written (the player first)."""
    sizes = [built.sprites[HERO].sprite_count]
    for c in range(1, 7):
        sizes.append(sum(built.sprites[e.spr].sprite_count for e in cats.get(c, [])))
    edges = [0]
    for s in sizes:
        edges.append(edges[-1] + s)
    return edges
# ---------------------------------------------------------------------------------------------------- the tests
@emulator
def test_the_table_and_the_demo_definitions_are_as_the_tests_assume(built):
    hero, spark = built.sprites[HERO], built.sprites[SPARK]
    assert (hero.sprite_count, hero.palette, spark.sprite_count, spark.palette) == (6, 0, 1, 1)
    assert [a[:2] for a in hero.animations if a[0] == JUMP] == [(JUMP, False)] and all(a[0] != TELEGRAPH for a in hero.animations)
    assert step_probe(built) is not None                    # one Sprite has another Tile in each frame, so the Animation tests see the step
    assert built.budget == [8, 8, 12, 20, 8, 4, 4] and built.exempt                 # R30.1 defaults and R30.15
@emulator
def test_p20_every_category_full_writes_every_sprite_once_player_first_each_within_its_budget(built):
    cats = full_cats()
    frames = [Frame(cats=cats) for _ in range(6)]
    _, caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    edges = category_ranges(built, cats)
    for (counter, _, oam), (player, c) in zip(caps, res):
        got = entries(oam)
        assert got[:6] == player                               # the Player at OAM index 0 (R30.7)
        assert [len(c[k]) for k in range(1, 7)] == [8, 12, 20, 8, 4, 4]
        assert edges[1] == 6 and edges[-1] == 62
        used = [e for e in got if e[0] < HIDDEN]
        assert len(used) == 62 and len(set(used)) == 62        # every Sprite exactly once (the positions differ)
        for k in range(1, 7):                                   # the categories are in the order of R30.6 (a range of entries each)
            assert sorted(got[edges[k]:edges[k + 1]]) == sorted(c[k])
@emulator
def test_a_category_over_its_budget_is_clamped_and_the_player_is_still_first(built):
    cats = {3: sparks(10, 0, 70), 4: sparks(10, 0, 90), 6: sparks(2, 0, 110)}       # Enemy projectiles: 10 Sprites for a budget of 8 (the test source holds 22 entities)
    frames = [Frame(cats=cats) for _ in range(12)]
    _, caps = run(built, frames)
    expect_oam(built, frames, caps)
    for counter, _, oam in caps:
        got = entries(oam)
        assert sum(1 for e in got[6:] if e[0] < HIDDEN) == 10 + 8 + 2          # Enemy projectiles 10 -> budget 8
@emulator
def test_the_start_entity_advances_by_one_per_frame_wraps_and_repeats_for_an_equal_counter(built):
    cats = {3: [Ent(x=10 + 20 * i, y=70 + 3 * i) for i in range(7)]}         # 7 Enemies, 1 Sprite each: the order shows the start entity
    frames = [Frame(cats=cats, counter=5)] + [Frame(cats=cats) for _ in range(15)] + [Frame(cats=cats, counter=5)]
    _, caps = run(built, frames)
    expect_oam(built, frames, caps)
    counters = [c for c, _, _ in caps]
    assert counters[:16] == [(5 + k) % 256 for k in range(16)]                # one per built frame
    for counter, _, oam in caps:
        xs = [e[3] for e in entries(oam)[6:13]]
        start = counter % 7
        assert xs == [10 + 20 * ((start + k) % 7) for k in range(7)]          # the start index is counter mod n and the entities wrap (R30.11)
    assert caps[0][2] == caps[-1][2]                                          # the same counter and entities: the same OAM, byte for byte (R30.12)
@emulator
def test_a_category_over_the_budget_drops_different_sprites_each_frame(built):
    cats = {4: sparks(11, 0, 70)}                                             # 11 Enemy projectiles for a budget of 8: three are dropped, a different three each frame
    frames = [Frame(cats=cats, counter=0)] + [Frame(cats=cats) for _ in range(10)]
    _, caps = run(built, frames)
    expect_oam(built, frames, caps)
    dropped = []
    for counter, _, oam in caps:
        xs = {e[3] for e in entries(oam)[6:14]}
        assert len(xs) == 8
        dropped.append(frozenset(8 * i for i in range(11)) - xs)
    assert len(set(dropped)) == 11                                            # a different set of three on each of the 11 counters (R30.17)
@emulator
def test_the_flicker_counter_is_reset_to_0_in_room_load(built):
    cats = {3: sparks(3, 20, 70)}
    pre = "local loads = 0\non_exec('room_load', function() loads = loads + 1; wr8('oam_flicker', 77) end)\non_exec('oam_build_done', function() if i == 2 then info('loads', loads) end end)\n"
    frames = [Frame(cats=cats) for _ in range(4)]
    result, caps = run(built, frames, pre)
    assert int(result.info["loads"]) >= 1                                      # the boot Room load ran after the hook wrote 77
    assert [c for c, _, _ in caps] == [0, 1, 2, 3]                             # and the first built frame had counter 0
@emulator
def test_the_exempt_boss_category_keeps_its_order_while_the_others_rotate(built):
    cats = {2: sparks(5, 10, 70), 3: sparks(5, 10, 100)}
    frames = [Frame(cats=cats) for _ in range(10)]
    _, caps = run(built, frames)
    expect_oam(built, frames, caps)
    boss = {tuple(e[3] for e in entries(oam)[6:11]) for _, _, oam in caps}
    enemy = {tuple(e[3] for e in entries(oam)[11:16]) for _, _, oam in caps}
    assert boss == {(10, 18, 26, 34, 42)} and len(enemy) == 5
@emulator
def test_without_the_exemption_the_boss_category_rotates_too(built, tmp_path_factory):
    root = tmp_path_factory.mktemp("sprites_builder_rotating")
    project = root / "sprite_demo"
    shutil.copytree(DEMO, project)
    with open(project / "config" / "physics.yaml", "a") as f:
        f.write("boss_rotation_exemption: false\n")
    b = Built(root, project)
    assert not b.exempt
    cats = {2: sparks(5, 10, 70)}
    frames = [Frame(cats=cats) for _ in range(10)]
    _, caps = run(b, frames)
    expect_oam(b, frames, caps)
    assert len({tuple(e[3] for e in entries(oam)[6:11]) for _, _, oam in caps}) == 5
@emulator
def test_playfield_y_is_offset_by_32_and_no_sprite_row_is_written_above_the_playfield_top(built):
    hero = built.sprites[HERO]
    rows = sorted({dy for _, _, dy in hero.frames[0]})
    assert rows == [0, 8, 16]
    frames = [Frame(player=(PLAYER_X, y, False)) for y in (100, 0, -1, -8, -9, -17, -30, 190, 205, 207, 208, 230)]
    frames += [Frame(player=(PLAYER_X, 100, False), cats={3: [Ent(x=50, y=y) for y in (-9, -8, -1, 0, 1, 200, 207, 208)]})]
    _, caps = run(built, frames)
    expect_oam(built, frames, caps)
    for f, (_, _, oam) in zip(frames, caps):
        got = [e for e in entries(oam) if e[0] < HIDDEN]
        assert all(e[0] + 1 >= 32 for e in got)                                # the top row of every Sprite is at scanline 32 or lower: nothing over the HUD_Band
        assert all(e[0] < HIDDEN for e in got)
    first = [e for e in entries(caps[0][2]) if e[0] < HIDDEN]
    assert sorted({e[0] + 1 for e in first}) == [100 + 32, 108 + 32, 116 + 32]  # the offset of 32 (OAM Y is one less: the PPU draws a Sprite one scanline below its Y)
    counts = [sum(1 for e in entries(oam)[:6] if e[0] < HIDDEN) for _, _, oam in caps[:12]]
    assert counts == [6, 6, 4, 4, 2, 0, 0, 6, 2, 2, 0, 0]                      # rows at Y -1, -8, -9, -17, -30 and the rows from 208 down are not written (R30.22)
    assert sum(1 for e in entries(caps[12][2])[6:] if e[0] < HIDDEN) == 4      # the entity rows at Y 0, 1, 200, 207 only
@emulator
def test_the_player_covers_the_same_x_span_facing_either_way_and_turning_in_place_moves_no_entry(built):
    """Decision 11: for both facings the Player's drawn x span is identical and holds the Player_Hitbox span (the hitbox does not mirror, R3.15); turning around at one position changes no OAM x of the Player's Sprites
    (the columns trade places, the flip bit is set). Positions: Camera-free Playfield x from the left edge to the right edge, so the safe zone and the checked loops are both used."""
    hero = built.sprites[HERO]
    hb = hero.hitbox
    xs = [dx for _, dx, _ in hero.frames[0]]
    for x in (0, 1, 7, 100, 239, 240, 248, 255):
        frames = [Frame(player=(x, PLAYER_Y, False)), Frame(player=(x, PLAYER_Y, True))]
        _, caps = run(built, frames)
        expect_oam(built, frames, caps)
        right, left = (entries(caps[0][2])[:6], entries(caps[1][2])[:6])
        drawn = {(e[3]) for e in right if e[0] < HIDDEN}, {(e[3]) for e in left if e[0] < HIDDEN}
        want = {x + dx for dx in xs if 0 <= x + dx <= 255}
        assert drawn[0] == want and drawn[1] == want, (x, drawn, want)                      # the same columns, and turning moves no x
        assert sorted((e[0], e[3]) for e in right) == sorted((e[0], e[3]) for e in left)
        assert all(e[2] & 0x40 for e in left if e[0] < HIDDEN) and not any(e[2] & 0x40 for e in right if e[0] < HIDDEN)
        if x + min(xs) >= 0 and x + max(xs) + 7 <= 255:
            for oam in (left, right):
                span = (min(e[3] for e in oam), max(e[3] for e in oam) + 7)
                assert span[0] <= x + hb.offset_x and x + hb.offset_x + hb.width - 1 <= span[1]
@emulator
def test_a_left_facing_entity_is_mirrored_about_its_origin_the_player_flips_in_place_and_every_entity_has_its_palette(built):
    hero, spark = built.sprites[HERO], built.sprites[SPARK]
    cats = {3: [Ent(x=60, y=90, spr=SPARK, left=True), Ent(x=90, y=90, spr=SPARK), Ent(x=140, y=90, spr=HERO, left=True), Ent(x=200, y=90, spr=HERO)]}
    frames = [Frame(player=(PLAYER_X, PLAYER_Y, True), cats=cats), Frame(player=(PLAYER_X, PLAYER_Y, False), cats=cats)]
    _, caps = run(built, frames)
    expect_oam(built, frames, caps)
    left, right = (entries(caps[0][2]), entries(caps[1][2]))
    for k in range(6):
        tile, dx, dy = hero.frames[0][k]
        assert right[k] == (PLAYER_Y + dy + 31, tile, hero.palette, PLAYER_X + dx)
        assert left[k] == (PLAYER_Y + dy + 31, tile, hero.palette | 0x40, PLAYER_X + 8 - dx)    # the Player: x' = x + K - dx with K = 8 for the 2 by 3 hero (decision 11) and the flip bit
    st = spark.frames[0][0][0]
    for oam in (left, right):
        used = set(e for e in oam[6:] if e[0] < HIDDEN)
        assert (121, st, spark.palette | 0x40, 60 - 8) in used and (121, st, spark.palette, 90) in used           # a spark facing left and one facing right
        for tile, dx, dy in hero.frames[0]:
            assert (90 + dy + 31, tile, hero.palette | 0x40, 140 - dx - 8) in used and (90 + dy + 31, tile, hero.palette, 200 + dx) in used
@emulator
def test_animations_loop_hold_restart_on_a_new_id_and_an_undefined_one_plays_idle(built):
    walk = [Frame(panim=WALK, reset_anim=(k == 0)) for k in range(40)]                 # looping: 8 frames of frame 0, 8 of frame 1, again
    jump = [Frame(panim=JUMP) for k in range(14)]                                      # a new id: back to step 0; not looping: 3 + 4 frames, then holds frame 1
    death = [Frame(panim=TELEGRAPH) for k in range(5)]                                     # not defined: idle (frame 0, 30 frames)
    idle = [Frame(panim=None) for k in range(3)]
    frames = walk + jump + death + idle
    _, caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    hero = built.sprites[HERO]
    j = step_probe(built)
    tile0 = [hero.frames[0][j][0], hero.frames[1][j][0]]
    seq = [tile0.index(caps[k][2][4 * j + 1]) for k in range(len(frames))]
    assert seq[:40] == ([0] * 8 + [1] * 8) * 2 + [0] * 8
    assert seq[40:54] == [0] * 3 + [1] * 11                                            # holds the last step (R3.12)
    assert seq[54:62] == [0] * 8                                                       # undefined Animation: idle
    # the Animation state restarts when the id changes: walk again after the hold starts at frame 0
    frames2 = [Frame(panim=JUMP, reset_anim=(k == 0)) for k in range(9)] + [Frame(panim=WALK) for _ in range(10)]
    _, caps2 = run(built, frames2)
    expect_oam(built, frames2, caps2)
    seq2 = [tile0.index(caps2[k][2][4 * j + 1]) for k in range(len(frames2))]
    assert seq2 == [0] * 3 + [1] * 6 + [0] * 8 + [1] * 2
@emulator
def test_animation_state_of_a_category_entity_restarts_on_its_own_id(built):
    cats = {3: [Ent(x=30, y=100, spr=HERO, anim=WALK), Ent(x=70, y=100, spr=HERO, anim=JUMP)]}
    frames = [Frame(cats=cats, reset_anim=(k == 0)) for k in range(20)]
    _, caps = run(built, frames)
    expect_oam(built, frames, caps)
@emulator
def test_p20_random_frame_counters_and_entity_sets_keep_every_sprite_once_within_budget_player_first(built):
    rng = random.Random(1303)
    frames = []
    for _ in range(60):
        cats = {}
        left = OS_MAX
        slot = 0
        for c in range(1, 7):
            n = rng.choice([0, 0, 1, 2, 3, 5, 8])
            n = min(n, left)
            left -= n
            if n:
                cats[c] = []
                for _ in range(n):         # the Sprite_Definition of a slot never changes (its Animation state is the slot's)
                    cats[c].append(Ent(x=rng.randrange(0, 250), y=rng.randrange(-20, 215), spr=HERO if (slot + len(cats[c])) % 4 == 0 else SPARK, left=rng.random() < 0.5,
                                       anim=rng.choice([IDLE, WALK, JUMP, TELEGRAPH])))
            slot += n
        frames.append(Frame(player=(rng.randrange(0, 240), rng.randrange(-20, 215), rng.random() < 0.5), panim=rng.choice([None, WALK, JUMP]),
                            cats=cats, counter=rng.randrange(256), reset_anim=rng.random() < 0.1))
    _, caps = run(built, frames, timeout=180)
    res = expect_oam(built, frames, caps)
    for (player, cats), (_, _, oam) in zip(res, caps):
        got = entries(oam)
        assert got[:len(player)] == player
        used = [e for e in got if e[0] < HIDDEN]
        assert all(e[0] + 1 >= 32 for e in used)
        for c in range(1, 7):
            assert len(cats[c]) <= built.budget[c]
@emulator
def test_a_transition_scroll_writes_only_the_player_at_the_scroll_position_and_keeps_the_other_entries(built):
    cats = {3: sparks(4, 20, 70)}
    pre = ("local fr = 0\n"                                           # tf_mode is set for the builder only: the loop's own transition code never sees it
           "on_exec('oam_build', function()\n"
           "  fr = fr + 1\n"
           "  if fr == 4 or fr == 5 then wr8('tf_mode', 1); wr16('tx_px', 120); wr16('tx_py', 80) end\n"
           "end)\n"
           "on_exec('oam_build_done', function() wr8('tf_mode', 0) end)\n")
    frames = [Frame(cats=cats) for _ in range(8)]
    result, caps = run(built, frames, pre)
    modes = [m for _, m, _ in caps]
    assert modes[3:5] == [1, 1] and modes[:3] == [0, 0, 0] and modes[5:] == [0, 0, 0]
    before, scroll, after = entries(caps[2][2]), entries(caps[3][2]), entries(caps[5][2])
    hero = built.sprites[HERO]
    assert [(e[3], e[0] - 31) for e in scroll[:6]] == [(120 + dx, 80 + dy) for _, dx, dy in hero.frames[0]]        # the Player at (tx_px, tx_py)
    assert scroll[6:] == before[6:]                                         # the outgoing entries are not rewritten (decision 5)
    assert scroll == entries(caps[4][2])                                    # a second Transition_Scroll frame: the same
@emulator
def test_the_player_is_not_written_in_a_fade_transition(built):
    pre = ("local fr = 0\n"
           "on_exec('oam_build', function() fr = fr + 1; if fr == 3 or fr == 4 then wr8('tf_mode', 2) end end)\n"
           "on_exec('oam_build_done', function() wr8('tf_mode', 0) end)\n")
    frames = [Frame() for _ in range(6)]
    _, caps = run(built, frames, pre)
    assert [m for _, m, _ in caps] == [0, 0, 2, 2, 0, 0]
    assert all(e[0] >= HIDDEN for e in entries(caps[2][2])) and entries(caps[0][2])[0][0] < HIDDEN
# ---------------------------------------------------------------------------------------------------- the cycle cost of one build
COST_LUA = """
local CPUMEM = emu.memType.nesMemory
local entry, ret, n_irq, nmi_t, nmi_sum, samples = nil, nil, 0, 0, 0, {}
-- an NMI inside the call is taken out whole (first instruction to nmi_end, plus the 7 of the interrupt entry and the 6 of the rti); an IRQ costs 146 + 13 as in cpu-budget.md
on_exec('nmi', function() nmi_t = cycles() end)
on_exec('nmi_end', function() if entry then nmi_sum = nmi_sum + (cycles() - nmi_t) + 13 end end)
on_exec('irq', function() n_irq = n_irq + 1 end)
on_exec('oam_build', function()
  local p = PLAN[#samples + 1]
  if p == nil then return end
  -- only a real call: the bytes before the return address are `jsr oam_build` (another bank mapped at $8000 can run code at the same address, task 13.4 part D2: the boss sprite ROM does in a Room load)
  local sp = emu.getState()['cpu.sp']
  local back = emu.read(0x100 + sp + 1, CPUMEM) + emu.read(0x100 + sp + 2, CPUMEM) * 256
  if emu.read(back - 2, CPUMEM) ~= 0x20 or emu.read(back - 1, CPUMEM) + emu.read(back, CPUMEM) * 256 ~= sym('oam_build') then return end
  for _, w in ipairs(p) do wr8(sym(w[1]) + w[2], w[3]) end
  entry = cycles(); n_irq = 0; nmi_sum = 0
  if ret == nil then
    ret = back + 1
    emu.addMemoryCallback(function()
      if entry then
        samples[#samples + 1] = { cycles() - entry - nmi_sum - 159 * n_irq, cycles() - entry }
        entry = nil
        if #samples >= #PLAN then
          local t = {}
          for _, s in ipairs(samples) do t[#t + 1] = s[1] .. '/' .. s[2] end
          info('samples', table.concat(t, ','))
          expect_true('plan done', true)
          finish()
        end
      end
    end, emu.callbackType.exec, ret)
  end
end)
"""
def measure(built, frames):
    """Cycles of each call (the jsr's return address to the call), interrupts taken out, and the raw figures."""
    body = lua_plan(frames) + COST_LUA
    result = run_rom(built.rom, built.sym, body, timeout_s=120, allow_lag=True)
    assert result.ok, (result.failed, result.output[-1500:])
    pairs = [tuple(int(v) for v in s.split("/")) for s in result.info["samples"].split(",")]
    return [c for c, _ in pairs], [r for _, r in pairs]
@emulator
def test_the_cycle_cost_of_one_build_with_all_budgets_full_and_with_the_player_only(built):
    cats = full_cats()
    only, raw_only = measure(built, [Frame() for _ in range(40)])
    full, raw_full = measure(built, [Frame(cats=cats, counter=(k * 7) % 256) for k in range(40)])
    mirrored = {c: [Ent(x=e.x, y=e.y, spr=e.spr, left=True) for e in es] for c, es in cats.items()}
    left, raw_left = measure(built, [Frame(player=(PLAYER_X, PLAYER_Y, True), cats=mirrored, counter=(k * 7) % 256) for k in range(40)])
    print(f"oam_build cycles: Player only {min(only)} to {max(only)} (raw max {max(raw_only)}); all budgets full, 62 entries, facing right {min(full)} to {max(full)} (raw max {max(raw_full)}); "
          f"all facing left {min(left)} to {max(left)} (raw max {max(raw_left)})")
    assert max(only) <= PLAYER_ONLY_LIMIT and max(full) <= FULL_LIMIT and max(left) <= LEFT_LIMIT
PLAYER_ONLY_LIMIT, FULL_LIMIT, LEFT_LIMIT = 2400, 13800, 14600             # regression limits above the figures (part C3: the first build after boot fills the definition slots); design 3.4 plans 3,500 for 64 entries (see cpu-budget.md)

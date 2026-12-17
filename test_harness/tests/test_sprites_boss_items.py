"""Task 13.3 part E2: the Bosses category and the drops and Items category of the OAM builder (engine/src/oam_build.s under -D BOSS_SPRITES; R30.6 to R30.9, R30.11 to R30.16, R30.20, R30.21, R30.25, R30.26, R3.10 to R3.12, R41.5).
The boss sprite ROM (`nesbuild build games/boss_sprites --boss-sprites`: the --hud --boss-probe code base plus the builder) calls boss_frame, item_frame and then `oam_build` once per frame from the tour loop. Every test is one
emulator run of a plan, as test_sprites_builder.py: a list of frames, each with the RAM writes made when `oam_build` is entered (the Player, the Boss_Slot, the Items pool, the Camera) and the OAM_Shadow_Buffer, the
flicker counter and the Boss's Animation id captured when the builder is done. A Python model gives the expected OAM of each frame from the captured counter: the Sprite_Definitions from data/sprite_table.bin, the budgets
and the Boss rotation exemption from generated/sprite_budget.s, the Item's Sprite_Definition from item_table (byte 4), the Boss's from boss_sprite_table.
games/boss_sprites: Sprite_Definitions foe (0, 2 x 3 Tiles, palette 1, 2 frames: idle, walk, hurt, death; the Boss warden), giant (1, 2 x 2, palette 0, the Item gem and the Boss colossus), hero (2), spark (3, palette 1, the Item heart).
Boss definitions colossus (0, Segmented, 3 parts of giant: 12 Sprites, the whole Bosses budget) and warden (1). Items gem (0) and heart (1). The Segmented Boss_Archetype has no runtime yet: the Boss_Parts are written to
boss_reserve (BRS_PARTN 17, BRS_PARTS 18, boss.h) by these tests. A second ROM with boss_rotation_exemption false checks the rotation of the Bosses category.
Long tests: none (each run is under a minute)."""
from __future__ import annotations
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.sprites import decode_sprite_table
from test_sprites_builder import COST_LUA, HIDDEN, PLAYFIELD_ROWS, entries
REPO = Path(__file__).resolve().parents[2]
PROJECT = REPO / "games" / "boss_sprites"
emulator = pytest.mark.emulator
FOE, GIANT, HERO, SPARK = 0, 1, 2, 3
COLOSSUS, WARDEN = 0, 1
GEM, HEART = 0, 1
IDLE, WALK, HURT, DEATH = 0, 1, 6, 7
LC_SPAWNING, LC_ACTIVE, LC_STUNNED, LC_KNOCKED_BACK, LC_DYING = 1, 2, 3, 4, 5
IF_DROP, IF_PROTECTED, IF_EXPIRE = 1, 2, 8
BRS_DIR, BRS_SPEED, BRS_PARTN, BRS_PARTS = 2, 4, 17, 18
PLAYER_X, PLAYER_Y = 100, 100
class Built:
    def __init__(self, root: Path, project: Path = PROJECT):
        assert build_project(project, root / "build", boss_sprites=True) == 0
        out = root / "build" / f"{project.name}-bosssprites"
        self.rom = out / f"{project.name}-bosssprites.nes"
        self.sym = load_symbols(out / f"{project.name}-bosssprites.lbl")
        self.sprites = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())
        row = re.search(r"\.byte ([0-9, ]+)", (out / "generated" / "sprite_budget.s").read_text()).group(1)
        values = [int(v) for v in row.split(",")]
        self.budget, self.exempt = values[:7], values[7] == 1
        self.blink = int(re.search(r"DROP_BLINK\s+(\d+)", (out / "generated" / "config_generated.h").read_text()).group(1))
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("boss_items"))
@pytest.fixture(scope="module")
def built_rotating(tmp_path_factory):
    root = tmp_path_factory.mktemp("boss_items_rotating")
    project = root / "boss_sprites"
    shutil.copytree(PROJECT, project)
    physics = project / "config" / "physics.yaml"
    physics.write_text(physics.read_text().rstrip("\n") + "\nboss_rotation_exemption: false\n")
    return Built(root, project)
# ---------------------------------------------------------------------------------------------------- the plan
@dataclass
class Slot:
    id: int = 0xFF
    x: int = 0
    y: int = 0
    fl: int = IF_PROTECTED
    t: int = 0
def item(id_, x, y, fl=IF_PROTECTED, t=0):
    return Slot(id_, x, y, fl, t)
@dataclass
class BossPlan:
    lc: int = LC_ACTIVE
    x: int = 150
    y: int = 40
    spr: int = WARDEN
    left: bool = False
    speed: int = 0
    parts: list = field(default_factory=list)            # the origins of the parts after the first, Room pixels
@dataclass
class Frame:
    boss: BossPlan | None = None
    items: list = field(default_factory=list)            # up to 6 Slots (pool order); the others are free
    cam: int = 0
    player: tuple = (PLAYER_X, PLAYER_Y, False)            # Playfield x, y of the Player
    counter: int | None = None
    reset: bool = False                                    # the Boss's Animation state to "none" first
def writes_of(f: Frame):
    x, y, left = f.player
    px = x + f.cam
    w = [("ph_x", 1, px & 255), ("ph_x", 2, (px >> 8) & 255), ("ph_y", 1, y & 255), ("ph_y", 2, (y >> 8) & 255), ("ph_flags", 0, 0x01 | (2 if left else 0)), ("ph_state", 0, 0),
         ("ph_inv", 0, 0), ("rl_cam", 0, f.cam & 255), ("rl_cam", 1, f.cam >> 8), ("rl_type", 0, 0), ("tf_mode", 0, 0), ("item_retry", 0, 0)]
    b = f.boss
    if b is None:
        w.append(("boss_state", 0, 0))
    else:
        w += [("boss_state", 0, b.lc << 5), ("boss_def", 0, b.spr), ("boss_x", 0, b.x & 255), ("boss_x", 1, b.x >> 8), ("boss_y", 0, b.y & 255), ("boss_y", 1, b.y >> 8),
              ("boss_timer", 0, 200), ("boss_hit", 0, 200), ("boss_health", 0, 20), ("boss_reserve", 2, 1 if b.left else 0), ("boss_reserve", 4, b.speed), ("boss_reserve", 17, len(b.parts))]
        for k, (px_, py_) in enumerate(b.parts):
            w += [("boss_reserve", 18 + 4 * k + i, v) for i, v in enumerate((px_ & 255, px_ >> 8, py_ & 255, py_ >> 8))]
    slots = list(f.items) + [Slot() for _ in range(6 - len(f.items))]
    for n, s in enumerate(slots):
        w += [("item_id", n, s.id), ("item_fl", n, s.fl), ("item_xlo", n, s.x & 255), ("item_xhi", n, s.x >> 8), ("item_ylo", n, s.y & 255), ("item_yhi", n, s.y >> 8),
              ("item_tlo", n, s.t & 255), ("item_thi", n, s.t >> 8)]
    if f.reset:
        w += [("pan", 0, 0xFF), ("bob_an", 0, 0xFF)]
    if f.counter is not None:
        w.append(("oam_flicker", 0, f.counter))
    return w
def lua_plan(frames):
    rows = ["{" + ",".join(f'{{"{n}",{o},{v}}}' for n, o, v in writes_of(f)) + "}" for f in frames]
    return "PLAN = {" + ",\n".join(rows) + "}\n"
LUA = """
local CPUMEM = emu.memType.nesMemory
local i = 1
on_exec('oam_build', function()
  local p = PLAN[i]
  if p == nil then return end
  for _, w in ipairs(p) do wr8(sym(w[1]) + w[2], w[3]) end
end)
on_exec('oam_build_done', function()
  if PLAN[i] == nil then return end
  local t = {}
  for k = 0, 255 do t[#t + 1] = emu.read(sym('oam_buf') + k, CPUMEM) end
  info('cap_' .. i, rd8('oam_flicker') .. ',' .. rd8('tf_mode') .. ',' .. rd8('bob_an') .. ':' .. table.concat(t, ','))
  i = i + 1
  if PLAN[i] == nil then expect_true('plan done', true); finish() end
end)
"""
def run(built, frames, timeout=120):
    result = run_rom(built.rom, built.sym, lua_plan(frames) + LUA, timeout_s=timeout, allow_lag=True)
    assert result.ok, (result.failed, result.output[-1500:])
    caps = []
    for n in range(1, len(frames) + 1):
        head, data = result.info[f"cap_{n}"].split(":")
        counter, tf_mode, anim = (int(v) for v in head.split(","))
        caps.append((counter, tf_mode, anim, [int(v) for v in data.split(",")]))
    return caps
# ---------------------------------------------------------------------------------------------------- the model of the two categories
def boss_anim(b: BossPlan):
    if b.lc in (LC_STUNNED, LC_KNOCKED_BACK):
        return HURT
    if b.lc == LC_DYING:
        return DEATH
    return WALK if b.lc == LC_ACTIVE and b.speed else IDLE
class Model:
    def __init__(self, built):
        self.b = built
        self.state = None                                   # the Boss's Animation state (id, step, frames left)
    def frame_of(self, spr, wanted):
        sd = self.b.sprites[spr]
        if len(sd.frames) == 1:
            return 0                                        # one frame: no Animation state is kept
        by_id = {a[0]: a for a in sd.animations}
        aid, loop, steps = by_id.get(wanted) or by_id[IDLE]
        st = self.state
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
        self.state = st
        return frame
    def draw(self, spr, frame, x, y, left, rem):
        sd = self.b.sprites[spr]
        out = []
        for tile, dx, dy in sd.frames[frame]:
            if rem[0] == 0:
                break
            if left:
                dx = -dx - 8
            sx, sy = x + dx, y + dy
            if not (0 <= sx <= 255 and 0 <= sy < PLAYFIELD_ROWS):
                continue
            out.append((sy + 31, tile, sd.palette | (0x40 if left else 0), sx))
            rem[0] -= 1
        return out
    def frame(self, f: Frame, counter: int):
        b = self.b
        if f.reset:
            self.state = None
        x, y, left = f.player
        player = self.draw(HERO, 0, x, y, left, [b.budget[0]])
        boss = []
        if f.boss is not None and b.budget[2]:
            bp = f.boss
            origins = [(bp.x, bp.y)] + bp.parts
            frame_no = self.frame_of(bp.spr_sprite if hasattr(bp, "spr_sprite") else (FOE if bp.spr == WARDEN else GIANT), boss_anim(bp))
            spr = FOE if bp.spr == WARDEN else GIANT
            n = len(origins)
            rem = [b.budget[2]]
            start = 0 if b.exempt else counter % n
            for k in range(n):
                ox, oy = origins[(start + k) % n]
                boss += self.draw(spr, frame_no, ox - f.cam, oy, bp.left, rem)
                if rem[0] == 0:
                    break
        shown = [s for s in f.items if s.id != 0xFF and not hidden_by_blink(s, b.blink)]
        items = []
        if shown and b.budget[5]:
            rem = [b.budget[5]]
            start = counter % len(shown)
            for k in range(len(shown)):
                s = shown[(start + k) % len(shown)]
                items += self.draw(GIANT if s.id == GEM else SPARK, 0, s.x - f.cam, s.y, False, rem)
                if rem[0] == 0:
                    break
        return player, boss, items
def hidden_by_blink(s: Slot, blink: int) -> bool:
    return bool(s.fl & IF_EXPIRE) and s.t <= blink and s.t & 1 == 1
def expect_oam(built, frames, caps):
    m = Model(built)
    result = []
    for n, (f, (counter, tf_mode, anim, oam)) in enumerate(zip(frames, caps)):
        assert tf_mode == 0, f"frame {n}: tf_mode {tf_mode}: the plan needs a quiet loop"
        player, boss, items = m.frame(f, counter)
        want = player + boss + items
        got = entries(oam)
        assert got[:len(want)] == want, f"frame {n} (counter {counter}):\n got {got[:len(want)]}\nwant {want}"
        assert all(e[0] >= HIDDEN for e in got[len(want):]), f"frame {n}: unused entries are not hidden (R30.9): {got[len(want):]}"
        result.append((player, boss, items))
    return result
def spark_items(n, x0=20, y=170):
    return [item(HEART, x0 + 12 * i, y) for i in range(n)]
def gems(n, x0=20, y=150):
    return [item(GEM, x0 + 24 * i, y) for i in range(n)]
# ---------------------------------------------------------------------------------------------------- the tests
@emulator
def test_the_table_and_the_demo_definitions_are_as_the_tests_assume(built):
    foe, giant, hero, spark = (built.sprites[i] for i in (FOE, GIANT, HERO, SPARK))
    assert (foe.sprite_count, foe.palette, len(foe.frames), giant.sprite_count, giant.palette, hero.sprite_count, spark.sprite_count, spark.palette) == (6, 1, 2, 4, 0, 6, 1, 1)
    assert {a[0] for a in foe.animations} == {IDLE, WALK, HURT, DEATH}
    assert foe.frames[0] != foe.frames[1]
    assert built.budget == [8, 8, 12, 20, 8, 4, 4] and built.exempt                 # R30.1 defaults and R30.15
    names = sorted(s["name"] for s in yaml.safe_load((PROJECT / "config" / "sprites.yaml").read_text())["sprites"])
    assert names == ["foe", "giant", "hero", "spark"]
    assert [b["name"] for b in sorted(yaml.safe_load((PROJECT / "config" / "bosses.yaml").read_text())["bosses"], key=lambda b: b["name"])] == ["colossus", "warden"]
    assert [i["name"] for i in sorted(yaml.safe_load((PROJECT / "config" / "items.yaml").read_text())["items"], key=lambda i: i["name"])] == ["gem", "heart", "life", "relic"]      # task 13.4 part D2: life and relic (extra life, Ability) sort after heart, so the indexes of gem and heart stay
@emulator
def test_the_boss_is_drawn_from_its_sprite_table_entry_at_its_position_less_the_camera_mirrored_by_facing(built):
    frames = [Frame(boss=BossPlan(x=150, y=40), reset=True), Frame(boss=BossPlan(x=150, y=40)), Frame(boss=BossPlan(x=150, y=40, left=True)),
              Frame(boss=BossPlan(x=330, y=40), cam=200), Frame(boss=BossPlan(x=330, y=40, left=True), cam=200), Frame(boss=BossPlan(x=150, y=-8)), Frame(boss=BossPlan(x=300, y=40))]
    caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    right, left = res[1][1], res[2][1]
    assert len(right) == 6 and {e[2] for e in right} == {1} and {e[2] for e in left} == {1 | 0x40}        # the palette of the definition (R30.25), the flip bit when facing left (R30.26)
    assert sorted(e[3] for e in right) == sorted(150 + dx for _, dx, _ in built.sprites[FOE].frames[0])
    assert sorted(e[3] for e in res[3][1]) == sorted(130 + dx for _, dx, _ in built.sprites[FOE].frames[0])        # Camera 200: the Room x 330 is the screen x 130
    assert len(res[5][1]) < 6 and len(res[6][1]) == 0                                    # a Sprite row above the Playfield is not written (R30.22); x 300 is off the screen
@emulator
def test_the_boss_animation_follows_its_lifecycle_state(built):
    plan = [(LC_SPAWNING, 0), (LC_ACTIVE, 0), (LC_ACTIVE, 16), (LC_ACTIVE, 16), (LC_ACTIVE, 16), (LC_STUNNED, 16), (LC_KNOCKED_BACK, 16), (LC_DYING, 16), (LC_DYING, 16), (LC_ACTIVE, 0)]
    frames = [Frame(boss=BossPlan(lc=lc, speed=sp), reset=(k == 0)) for k, (lc, sp) in enumerate(plan)]
    caps = run(built, frames)
    expect_oam(built, frames, caps)
    assert [c[2] for c in caps] == [boss_anim(f.boss) for f in frames] == [IDLE, IDLE, WALK, WALK, WALK, HURT, HURT, DEATH, DEATH, IDLE]    # the Animation id of the state (R3.11)
    walk_frames = [entries(c[3])[6:12] for c in caps[2:5]]
    assert len({tuple(w) for w in walk_frames}) == 1                                    # the first walk step lasts 8 frames: the same Sprites
@emulator
def test_a_segmented_boss_draws_every_part_from_the_bosses_budget_and_the_budget_stops_the_rest(built):
    parts2 = BossPlan(spr=COLOSSUS, x=40, y=60, parts=[(70, 60), (100, 60)])           # 3 parts of 4 Sprites: 12 = the whole Bosses budget
    parts3 = BossPlan(spr=COLOSSUS, x=40, y=60, parts=[(70, 60), (100, 60), (130, 60)])     # 4 parts: 16 Sprites for a budget of 12: the fourth is not drawn
    frames = [Frame(boss=BossPlan(spr=COLOSSUS, x=40, y=60), reset=True), Frame(boss=parts2), Frame(boss=parts2, counter=7), Frame(boss=parts3), Frame(boss=parts3, counter=3)]
    caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    assert [len(r[1]) for r in res] == [4, 12, 12, 12, 12]
    xs = [sorted({e[3] for e in r[1]}) for r in res]
    assert xs[1] == [40, 48, 70, 78, 100, 108] and xs[3] == xs[1]                       # every part once; part 4 (x 130) is cut by the budget (R30.8)
    assert len({tuple(e) for e in entries(caps[1][3])[6:18]}) == 12                     # every Sprite once
@emulator
def test_the_bosses_category_is_exempt_from_rotation_by_default(built):
    parts = BossPlan(spr=COLOSSUS, x=40, y=60, parts=[(70, 60), (100, 60)])
    frames = [Frame(boss=parts, counter=0)] + [Frame(boss=parts) for _ in range(5)] + [Frame(boss=parts, counter=2)]
    caps = run(built, frames)
    expect_oam(built, frames, caps)
    assert len({tuple(c[3][24:72]) for c in caps}) == 1                                  # the same OAM in every frame whatever the counter (R30.15)
    assert entries(caps[0][3])[6][3] == 40 and entries(caps[-1][3])[6][3] == 40          # the first part first, whatever the counter
@emulator
def test_the_bosses_category_rotates_when_the_exemption_is_off(built_rotating):
    assert not built_rotating.exempt
    parts = BossPlan(spr=COLOSSUS, x=40, y=60, parts=[(70, 60), (100, 60)])
    frames = [Frame(boss=parts, counter=0)] + [Frame(boss=parts) for _ in range(5)] + [Frame(boss=parts, counter=2)]
    caps = run(built_rotating, frames)
    expect_oam(built_rotating, frames, caps)
    firsts = [entries(c[3])[6][3] for c in caps]
    assert firsts[:4] == [40, 70, 100, 40] and firsts[-1] == 100 and firsts[0] != firsts[1]       # part (counter mod 3) first (R30.16)
    assert caps[0][3] != caps[1][3] and sorted(entries(caps[0][3])[6:18]) == sorted(entries(caps[1][3])[6:18])    # the same Sprites in another order
@emulator
def test_an_item_is_drawn_whole_from_its_sprite_definition(built):
    frames = [Frame(items=[item(GEM, 60, 150), item(HEART, 120, 170)]), Frame(items=[item(GEM, 60, 150), item(HEART, 120, 170)], counter=1), Frame(items=[item(GEM, 400, 150)], cam=300)]
    caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    assert sorted(e[3] for e in res[0][2]) == [60, 60, 68, 68] and {e[2] for e in res[0][2]} == {0}   # counter 0: the gem first, all four Sprites (item_a.s drew the first Sprite only); the budget of 4 ends there
    assert [e[3] for e in res[1][2]][:1] == [120] and res[1][2][0][2] == 1 and len(res[1][2]) == 4    # counter 1: the heart first (its own palette, R30.25), then the gem up to the budget
    assert len(res[2][2]) == 4 and {e[3] for e in res[2][2]} == {100, 108}                         # Camera 300: the Room x 400 is the screen x 100
@emulator
def test_items_over_the_budget_are_clamped_and_each_frame_drops_different_ones(built):
    frames = [Frame(items=spark_items(6), counter=0)] + [Frame(items=spark_items(6)) for _ in range(7)] + [Frame(items=gems(3), counter=0), Frame(items=gems(3)), Frame(items=gems(3))]
    caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    assert [len(r[2]) for r in res] == [4] * 8 + [4, 4, 4]                               # six Sprites or twelve for a budget of 4 (R30.8)
    shown = [tuple(sorted(e[3] for e in r[2])) for r in res[:8]]
    assert len(set(shown)) == 6                                                          # a different four of the six hearts, each frame of six
    assert len({tuple(sorted(e[3] for e in r[2])) for r in res[8:]}) == 3                # a different gem each frame
@emulator
def test_an_expiring_item_blinks_on_odd_timer_frames_below_item_blink_and_a_free_entry_is_not_drawn(built):
    b = built.blink
    cases = [item(HEART, 40, 170, IF_DROP | IF_EXPIRE, b + 1), item(HEART, 60, 170, IF_DROP | IF_EXPIRE, b), item(HEART, 80, 170, IF_DROP | IF_EXPIRE, b - 1),
             item(HEART, 100, 170, IF_PROTECTED, 3), Slot()]
    frames = [Frame(items=cases)]
    caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    xs = sorted(e[3] for e in res[0][2])
    for x, timer in ((40, b + 1), (60, b), (80, b - 1)):
        assert (x in xs) == (timer & 1 == 0 or timer > b)                                 # an odd timer at or below item_blink is not drawn (R42.4), as item_a.s did
    assert 40 in xs and 100 in xs and 120 not in xs                                       # above item_blink: drawn; a protected Item never blinks; the free entry is not drawn
@emulator
def test_p20_every_sprite_once_the_player_first_then_the_boss_then_the_items_each_within_its_budget(built):
    boss = BossPlan(spr=COLOSSUS, x=30, y=40, parts=[(60, 40), (90, 40)])
    items = [item(HEART, 150, 120), item(HEART, 190, 120), item(HEART, 200, 120), item(HEART, 210, 120)]       # 4 Sprites: the whole drops and Items budget
    frames = [Frame(boss=boss, items=items, counter=k) for k in range(9)]
    caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    for (counter, _, _, oam), (player, b, i) in zip(caps, res):
        got = entries(oam)
        assert got[:6] == player and len(b) == 12 and len(i) == 4
        assert sorted(got[6:18]) == sorted(b) and sorted(got[18:22]) == sorted(i)        # the Bosses before the Items (R30.6)
        used = [e for e in got if e[0] < HIDDEN]
        assert len(used) == 6 + 12 + 4 and len(set(used)) == len(used)                   # every Sprite exactly once
    assert all(e[0] >= HIDDEN for e in entries(caps[0][3])[22:])
@emulator
def test_no_boss_and_no_item_means_only_the_player_and_the_unused_entries_are_hidden(built):
    frames = [Frame(), Frame(boss=BossPlan(), items=[item(GEM, 50, 50)]), Frame()]
    caps = run(built, frames)
    res = expect_oam(built, frames, caps)
    assert len(res[0][1]) == 0 == len(res[0][2]) and len(res[1][1]) == 6 and len(res[1][2]) == 4 and len(res[2][1]) == 0
# ---------------------------------------------------------------------------------------------------- the cycle cost
def measure(built, frames):
    result = run_rom(built.rom, built.sym, lua_plan(frames) + COST_LUA, timeout_s=120, allow_lag=True)
    assert result.ok, (result.failed, result.output[-1500:])
    pairs = [tuple(int(v) for v in s.split("/")) for s in result.info["samples"].split(",")]
    return [c for c, _ in pairs], [r for _, r in pairs]
@emulator
def test_the_cycle_cost_of_one_build_with_a_boss_and_items(built):
    one = BossPlan(x=150, y=40, speed=16)
    seg = BossPlan(spr=COLOSSUS, x=30, y=40, parts=[(60, 40), (90, 40)])
    items = [item(GEM, 150, 120), item(HEART, 190, 120), item(HEART, 200, 120), item(HEART, 210, 120)]
    player, raw_player = measure(built, [Frame() for _ in range(40)])
    boss, raw_boss = measure(built, [Frame(boss=one, counter=(k * 7) % 256) for k in range(40)])
    segm, raw_seg = measure(built, [Frame(boss=seg, items=items, counter=(k * 7) % 256) for k in range(40)])
    flip, raw_flip = measure(built, [Frame(boss=BossPlan(spr=COLOSSUS, x=30, y=40, parts=[(60, 40), (90, 40)], left=True), items=items, counter=(k * 7) % 256) for k in range(40)])
    print(f"oam_build cycles (boss sprite ROM): Player only {min(player)} to {max(player)} (raw max {max(raw_player)}); Player and warden {min(boss)} to {max(boss)} (raw max {max(raw_boss)}); "
          f"Player, 3 parts and 4 Items {min(segm)} to {max(segm)} (raw max {max(raw_seg)}); the same facing left {min(flip)} to {max(flip)} (raw max {max(raw_flip)})")
    assert max(player) <= PLAYER_LIMIT and max(boss) <= BOSS_LIMIT and max(segm) <= SEG_LIMIT and max(flip) <= FLIP_LIMIT
PLAYER_LIMIT, BOSS_LIMIT, SEG_LIMIT, FLIP_LIMIT = 3000, 5000, 7000, 7000          # regression limits above the figures (Player only 1,620 to 2,306; with the warden 2,628 to 4,042; 3 parts and 4 Items 4,484 to 5,646)

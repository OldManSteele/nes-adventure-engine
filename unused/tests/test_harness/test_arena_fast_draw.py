"""Task 10.8 part 4: the assembler draws of the arena ROM (`nesbuild build games/arena --arena`) against a model computed here. swing_draw (engine/src/arena_draw_a.s, was arena_draw.c and
swing_tiles; task 13.3 part F2: it leaves the Melee_Hitbox of the frame in ob_swing and the OAM builder draws its Tiles, so the model checks the box and then the Tiles of the same pass), the projectiles (proj_draw and proj_draw_enemy of engine/src/proj.s until task 13.3 part F1; since then the OAM builder, oam_build.s, against its own model below) and the status line entries of pt_draw_hud (arena_draw_a.s, was playtest.c) were moved to
assembler for the cycle budget; what they draw must not change. One emulator run (test_harness/lua/arena_fast_draw.lua) records every call: its inputs at the entry and the OAM bytes (or the PPU
queue entries) at its return. Forced cases set the inputs of one call and put the game's values back after it: the Swing of every Weapon row in both facings at screen edges, scrolled, in a
Vertical_Scrolling Camera; 0 to 4 live projectiles of every kind at the screen edges, with Sprite_Definitions of 0 to 3 Sprites written into the PRG ROM for one
call (signed offsets at the 8 bit wrap, a full share); the Health, the vertical velocity (at the 16 bit wrap of the tenths), every Player_State and the pause. The natural calls (real Swings of
the thin_blade and the melee Special_Item with a pause, rapid_fire shots) are checked by the same model. The model is the rule of the routines' comments, written from the C code they replaced.
Needs cc65 and Mesen like the other harness tests. Long tests: none (one run, about half a minute)."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
MAINS = WEAPONS["main_weapons"]
SPECIALS = WEAPONS["special_items"]
TEMPS = sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"])
N_ROWS = len(MAINS) + len(SPECIALS) + len(TEMPS)
RAPID_ROW = [w["name"] for w in TEMPS].index("rapid_fire")
THIN_ROW = [w["name"] for w in sorted(MAINS, key=lambda w: w["name"])].index("thin_blade")
HIDDEN, TOP = 0xFF, 31
SW_ATTR, SW_TILE, SW_BAR = 3, 0x5B, 0x5C      # chr.s, ARENA: Tiles $01 and $06 until task 13.3 part F1 mapped the Shared_Sprite_Bank to Tiles 0 to 63
PLAYFIELD_TOP = 32
# ---- the forced cases
SW_PLACES = [(100, 140, 0, 0), (2, 150, 0, 0), (236, 150, 0, 0), (600, 40, 520, 0), (100, 0, 0, 0), (100, 192, 0, 0), (100, 300, 150, 2), (40, 2, 0, 2), (65530, 100, 0, 0),
             (100, 183, 0, 0), (100, 184, 0, 0), (232, 120, 0, 0), (233, 120, 0, 0), (480, 383, 200, 2), (264, 120, 32, 0), (265, 120, 32, 0)]      # the y limit 200 and the x limit 248
SW_MASKS = [0xFF, 0xAA, 0x0F, 0x01, 0x00, 0xF0, 0x7E]
SW_CASES = ([(wid, x, y, left, cam, typ, SW_MASKS[n % len(SW_MASKS)], 2, n % 7, 0, 0)                          # the active phase: `after` is the row's active frames
             for n, (wid, (x, y, cam, typ), left) in enumerate((w, p, f) for w in range(N_ROWS) for p in SW_PLACES for f in (0, 1))]
            + [(1, 100, 140, left, 0, 0, 0xFF, phase, after, paused, state)                                         # after the phase: count down, held by the pause, ended by a new
               for phase in (0, 1, 3) for after in (0, 1, 5) for paused in (0, 1) for state in (0, 6) for left in (0, 1)])   # Swing or the Player's death
def slot(kind, px, py, fx=0, fy=0):
    return (kind, (px * 16 + fx) & 0xFFFF, (py * 16 + fy) & 0xFFFF)
PD_CASES = [
    dict(cam=0, vcam=0, slots=[None] * 4),
    *[dict(cam=0, vcam=0, slots=[slot(1 + k % 3, 60 + 20 * k, 100) if j == k else None for j in range(4)]) for k in range(4)],
    dict(cam=0, vcam=0, slots=[slot(1, 50, 90), None, slot(2, 120, 100, 7, 9), slot(3, 200, 120, 15, 15)]),
    dict(cam=0, vcam=0, slots=[slot(1, 10, 60), slot(1, 30, 70), slot(1, 50, 80), slot(1, 70, 90)]),
    dict(cam=0, vcam=0, slots=[slot(2, 10, 60), slot(1, 30, 70), slot(3, 50, 80), slot(1, 70, 90)]),
    dict(cam=100, vcam=0, slots=[slot(1, 103, 100), slot(1, 104, 100), slot(1, 359, 100), slot(1, 360, 100)]),       # x edges: the Sprite x is the center - cam - 4
    dict(cam=0, vcam=0, slots=[slot(1, 80, 3), slot(1, 80, 4), slot(1, 80, 211), slot(1, 80, 212)]),                # y edges: OAM y = the center - vcam + 27, 31 to 238
    dict(cam=3000, vcam=0, slots=[slot(1, 3100, 100), slot(2, 4095, 100), slot(3, 2990, 100), slot(1, 3255, 100)]),
    dict(cam=0, vcam=400, slots=[slot(1, 50, 500), slot(1, 60, 403), slot(1, 70, 612), slot(1, 80, 390)]),
    dict(cam=65500, vcam=0, slots=[slot(1, 10, 100), None, None, slot(1, 4000, 100)]),
    dict(cam=0, vcam=0, slots=[slot(1, 50, 90), slot(1, 90, 100), None, slot(1, 150, 140)], sprites=[(5, 0, 0), (5, 8, 0), (5, 0, 8)]),
    dict(cam=0, vcam=0, slots=[slot(1, 50, 90), slot(1, 90, 100), slot(1, 130, 110), slot(1, 150, 140)], sprites=[(5, 0, 0), (5, 8, 0), (5, 0, 8)]),   # 12 Sprites: the share is full
    dict(cam=0, vcam=0, slots=[slot(1, 5, 6), slot(1, 250, 220), slot(1, 128, 120), None], sprites=[(5, 0xF8, 0xF0), (5, 0x80, 0x7F), (5, 0x02, 0x83)]),
    dict(cam=0, vcam=0, slots=[slot(1, 60, 90), slot(1, 100, 100), None, None], sprites=[(7, 4, 4), (6, 0xFF, 0x01)]),
    dict(cam=0, vcam=0, slots=[slot(1, 60, 90), slot(2, 100, 100), None, None], sprites=[]),
]
HUD_CASES = [(hp, vy, st, pz) for hp, vy, st, pz in [
    (0, 0, 0, 0), (9, 1, 1, 0), (10, -1, 2, 0), (99, 25, 3, 0), (100, 26, 4, 0), (199, -26, 5, 0), (200, 255, 6, 0), (255, 256, 7, 0), (7, -256, 8, 0), (42, 2559, 9, 0),
    (1, 2560, 0, 1), (250, 32767, 1, 0), (128, -32768, 2, 0), (77, -32767, 3, 1), (3, 6553, 0, 0), (4, 6554, 0, 0), (5, -6554, 9, 0), (6, 1000, 6, 1)]]
def lua_table(rows):
    def one(v):
        if v is None:
            return "false"
        if isinstance(v, dict):
            return "{" + ", ".join(f"{k} = {one(x)}" for k, x in v.items()) + "}"
        if isinstance(v, (list, tuple)):
            return "{" + ", ".join(one(x) for x in v) + "}"
        return str(int(v))
    return one(rows)
LUA = (f"local RAPID_ROW = {RAPID_ROW}\nlocal SW_CASES = {lua_table(SW_CASES)}\nlocal PD_CASES = {lua_table(PD_CASES)}\nlocal HUD_CASES = {lua_table(HUD_CASES)}\n"
       + (HARNESS_DIR / "lua" / "arena_fast_draw.lua").read_text())
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_fast_draw")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def s8(v):
    return v - 256 if v > 127 else v
def records(run, prefix):
    n = {"sw": 0, "pd": 1, "hd": 2}[prefix]
    count = int(run.info["counts"].split(",")[n])
    return [run.info[f"{prefix}{i}"] for i in range(1, count + 1)]
def rows(run):
    return [tuple(int(v) for v in r.split(",")) for r in run.info["rows"].split(";")]
# ---- the Swing model (arena_draw.c swing_draw and swing_tiles before task 10.8 part 4; part F2 splits it: swing_draw makes the box, the builder the Tiles)
def clamp(o, size):
    return o if o + 8 <= size else (size - 8 if size >= 9 else 0)
def swing_model(inp, row):
    """(the returned frame count, the box (x, y minus the Camera, 16 bit; width; height) or None when nothing is drawn) from the inputs of swing_draw."""
    after, phase, _wid, px, py, flags, cam, typ, paused, state, hbx, hby, hbw, hbh = inp
    w, h, ox, oy, active = row
    if phase != 2:
        if after == 0 or phase == 1 or state == 6:
            return 0, None
        if not paused:
            after -= 1
    else:
        after = active
    cx = px + hbx + (hbw >> 1)
    cy = (py + hby + (hbh >> 1) + s8(oy)) & 0xFFFF
    x = (cx - s8(ox) - w if flags & 2 else cx + s8(ox)) & 0xFFFF
    camx, camy = (0, cam) if typ == 2 else (cam, 0)
    return after, ((x - camx) & 0xFFFF, (cy - camy) & 0xFFFF, w, h)
def swing_tiles(box):
    """The Tiles of the builder for a box: row by row, the last Tile of a row or column at the edge of the box; a Tile with y above 200 or x above 248 (16 bit) is not drawn; y, x, Tile of each."""
    x, y, w, h = box
    tile = SW_BAR if h <= 4 else SW_TILE
    out = []
    for ro in range(0, h, 8):
        ty = (y + clamp(ro, h)) & 0xFFFF
        for co in range(0, w, 8):
            tx = (x + clamp(co, w)) & 0xFFFF
            if ty <= 200 and tx <= 248:
                out.append((ty + TOP, tx, tile))
    return out
def parse_sw(rec):
    kind, inp, a, o = rec.split("|")
    vals = [int(v) for v in inp.split(",")]
    box = [int(v) for v in o.split(",")]
    return kind, vals[:14], int(a), (box[0] | box[1] << 8, box[2] | box[3] << 8, box[4], box[5])
def tiles_of(run, n):
    return sorted(tuple(int(v) for v in e.split("/")) for e in run.info[f"swt{n}"].split())
@emulator
def test_the_weapon_rows_are_the_melee_hitboxes_of_weapons_yaml(run):
    r = rows(run)
    assert len(r) == N_ROWS
    for wid, w in enumerate(MAINS + SPECIALS + TEMPS):
        box = w.get("melee_hitbox") or (w.get("weapon") or {}).get("melee_hitbox")
        if box:
            assert r[wid][:4] == (box["width"], box["height"], box["offset_x"] & 255, box["offset_y"] & 255), w["name"]
    assert r[THIN_ROW][:2] == (24, 4)
def check_swing(run, n, rec, row, case=None):
    kind, inp, a, box = rec
    want_a, want_box = swing_model(inp, row)
    assert a == want_a, (case, inp, a, want_a)
    if want_box is None or want_box[2] == 0 or want_box[3] == 0:
        assert box[2] == 0 or want_box is None or want_box[3] == 0                             # swing_draw left a width of 0, or a box without area: nothing is drawn
        assert tiles_of(run, n) == [], (case, inp, tiles_of(run, n))
        return 0
    assert box == want_box, (case, inp, box, want_box)
    want = swing_tiles(want_box)
    assert tiles_of(run, n) == sorted(want), (case, inp, tiles_of(run, n), want)               # each Tile once (at most 6 of them fit the category's budget of 10 with the 4 shot slots)
    return len(want)
@emulator
def test_every_forced_swing_draws_the_model(run):
    recs = [(n, parse_sw(r)) for n, r in enumerate(records(run, "sw"), 1)]
    forced = [(n, r) for n, r in recs if r[0] == "F"]
    assert len(forced) == len(SW_CASES)
    r = rows(run)
    drawn = set()
    for (n, rec), case in zip(forced, SW_CASES):
        inp = rec[1]
        assert inp[:5] == [case[8], case[7], case[0], case[1], case[2]] and (inp[5] & 2 != 0) == bool(case[3]) and inp[8:10] == [case[9], case[10]], (inp, case)
        if check_swing(run, n, rec, r[case[0]], case):
            drawn.add((case[0], case[3]))
    assert {(w, f) for w in range(N_ROWS) for f in (0, 1) if r[w][0] and r[w][1]} <= drawn     # every Weapon row with a Melee_Hitbox drew tiles in both facings
@emulator
def test_every_natural_swing_call_draws_the_model(run):
    recs = [(n, parse_sw(r)) for n, r in enumerate(records(run, "sw"), 1) if r.startswith("N")]
    r = rows(run)
    assert len(recs) > 10
    assert any(rec[1][1] != 2 and rec[1][0] > 0 for _, rec in recs)            # frames after the active phase
    assert sum(check_swing(run, n, rec, r[rec[1][2]]) for n, rec in recs) > 10
# ---- the projectile model: the OAM builder (task 13.3 part F1; it replaces proj_draw and proj_draw_enemy, whose rules were 8 bit offsets around the hitbox center)
BUILDER_FIRST, BUILDER_END, PLAYFIELD_ROWS = 6, 64, 208      # the Player's 6 entries come first; the builder owns all 64 (part F2)
BUDGET = {"player": 10, "enemy": 4}                             # games/arena physics.yaml: player_projectiles 10, enemy_projectiles 4
def proj_model(inp, spr, sprites, counter, budget):
    """The entries of one projectile category (the other is empty and the Enemy_Pool is empty in a forced build): the live slots in order from the one at `counter mod n` (R30.11), each Sprite of the
    definition at the projectile's 12 bit pixel (12.4 fixed point >> 4) minus the hitbox center (an 8 bit sum of the hitbox offset and half the width, read as signed) minus the Camera, plus the
    Sprite's signed offset, all in 16 bits; a Sprite with x outside 0 to 255 or y outside the Playfield rows 0 to 207 takes no entry; the category stops at its budget (R30.8)."""
    cam, vcam = inp[0], inp[1]
    count, pal = spr[0], spr[4] & 3
    hbw, hbh, hbx, hby = spr[6], spr[7], spr[8], spr[9]
    hcx, hcy = s8((hbx + (hbw >> 1)) & 255), s8((hby + (hbh >> 1)) & 255)
    live = [inp[2 + 3 * k:5 + 3 * k] for k in range(4) if inp[2 + 3 * k]]
    out = []
    if not live or count == 0:
        return out
    start = counter % len(live)
    for kind, x16, y16 in live[start:] + live[:start]:
        ex, ey = (x16 >> 4) - hcx - cam, (y16 >> 4) - hcy - vcam
        for tile, dx, dy in sprites[:count]:
            sx, sy = (ex + s8(dx)) & 0xFFFF, (ey + s8(dy)) & 0xFFFF
            if sx > 255 or sy >= PLAYFIELD_ROWS:
                continue
            out.append([sy + PLAYFIELD_TOP - 1, tile, pal, sx])
            if len(out) == budget:
                return out
    return out
def parse_pd(rec):
    name, kind, inp, spr, sp, o, counter = rec.split("|")
    sp = [int(v) for v in sp.split(",")] if sp else []
    return (name, kind, [int(v) for v in inp.split(",")], [int(v) for v in spr.split(",")], [tuple(sp[i:i + 3]) for i in range(0, len(sp), 3)], [int(v) for v in o.split(",")], int(counter))
@emulator
def test_the_projectile_sprite_definition_is_the_spark_of_sprites_yaml(run):
    spr, box = run.info["spark"].split("|")
    spr = [int(v) for v in spr.split(",")]
    assert spr[0] == 1 and spr[4] & 3 == 1 and spr[6:10] == [2, 2, 3, 3] and spr[10:13] == [spr[10], 0, 0]
    assert len(set(box.split(","))) == 1                                                        # bullet, grenade and zap use the one definition
@emulator
@pytest.mark.parametrize("name", ["player", "enemy"])
def test_every_projectile_build_writes_the_model(run, name):
    """Every forced case (for the Player projectiles and again for the Enemy projectiles) and every natural build with a Player shot: the builder's entries after the Player's (6 to 39) are the
    category's entries of the model, and the rest of them are hidden (a natural build: the yard's walker follows; only the shot entries are compared)."""
    recs = [parse_pd(r) for r in records(run, "pd") if r.startswith(name + "|")]
    forced = [r for r in recs if r[1] == "F"]
    assert len(forced) == len(PD_CASES)
    assert any(r[1] == "N" for r in recs) or name == "enemy"                                  # the pistol shots of the route
    natural = [r for r in recs if r[1] == "N" and not any(r[5][4 * e + 2] == SW_ATTR and r[5][4 * e + 1] in (SW_TILE, SW_BAR) and r[5][4 * e] != HIDDEN for e in range(BUILDER_END - BUILDER_FIRST))]
    assert natural or name == "enemy"                                                        # (a build with a Swing too has one more entity in the category: the flicker start is another one; test_sprites_arena.py models that)
    for (_, kind, inp, spr, sprites, o, counter), case in zip(forced + natural, PD_CASES + [None] * len(recs)):
        if case is not None:
            assert inp[0] == case["cam"] and inp[1] == case["vcam"], case
            assert spr[0] == len(case.get("sprites", [(5, 0, 0)])), case
        want = proj_model(inp, spr, sprites, counter, BUDGET[name])
        ents = [o[e * 4:e * 4 + 4] for e in range(BUILDER_END - BUILDER_FIRST)]
        assert ents[:len(want)] == want, (case, counter, ents[:len(want) + 1], want)
        if case is not None:
            assert all(e[0] == HIDDEN for e in ents[len(want):]), (case, ents[len(want):])
    assert any(len(proj_model(r[2], r[3], r[4], r[6], BUDGET[name])) == BUDGET[name] and sum(1 for k in range(4) if r[2][2 + 3 * k]) * r[3][0] > BUDGET[name] for r in forced)    # a full share stops the draw
# ---- the status line model (playtest.c before task 10.8 part 4)
STATES = ["GROUND", "AIR", "RSVD2", "CLIMB", "RSVD4", "HURT", "DEAD", "FROZEN", "TRANS", "GRAPPL", "PAUSE"]
def weapon_field(warn, sel, typ, val, ammo):
    """Task 13.1 part H: the status line no longer has a weapon field (the Weapon_Meter of hud_a.s is drawn by hud_update, test_arena_hud.py); its 9 Tiles stay spaces."""
    return " " * 9
def line_model(hp, vy, st, paused, warn, sel, typ, val, ammo):
    a = (-vy if vy < 0 else vy) & 0xFFFF
    t = min(((a * 10) & 0xFFFF) >> 8, 99)
    sign = "U" if vy < 0 else "D" if vy > 0 else " "
    return (STATES[10 if paused else st].ljust(6) + " H" + f"{hp:03d}" + " V" + sign + f"{t:02d}" + " " + weapon_field(warn, sel, typ, val, ammo) + " ")
def parse_hd(rec):
    kind, inp, q = rec.split("|")
    v = [int(x) for x in inp.split(",")]
    hp, vy, st, pz, warn, sel, typ, val, a0, a1, a2, a3, hud_all, frames = v
    vy = vy - 65536 if vy >= 32768 else vy
    q = [int(x) for x in q.split(",")]
    entries, i = [], 0
    while i < len(q):
        n = q[i]
        entries.append(((q[i + 1] << 8 | q[i + 2]) - 0x2042, q[i + 3:i + 3 + n]))
        i += 3 + n
    return kind, line_model(hp, vy, st, pz, warn, sel, typ, val, [a0, a1, a2, a3]), hud_all, entries
@emulator
def test_every_status_line_entry_is_the_model_text(run):
    recs = [parse_hd(r) for r in records(run, "hd")]
    fields = set()
    for kind, line, hud_all, entries in recs:
        assert len(entries) == 1                                                                # one entry a frame in the arena
        for off, tiles in entries:
            assert len(line) == 27 and 0 <= off and off + len(tiles) <= 27
            if hud_all:
                continue                                                                        # the first full line: built in its first frame, sent over three
            assert "".join(chr(t + 32) for t in tiles) == line[off:off + len(tiles)], (kind, off, line)
            fields.add((off, len(tiles), kind))
    assert {(0, 6, "F"), (8, 3, "F"), (13, 3, "F"), (0, 6, "N"), (8, 3, "N"), (13, 3, "N")} <= fields
    assert all(off + n <= 17 for off, n, _ in fields)                                           # nothing is queued for the Tiles of the old weapon field (offset 17 on)
@emulator
def test_every_forced_status_value_was_queued(run):
    recs = [parse_hd(r) for r in records(run, "hd") if r.startswith("F")]
    sent = {(off, "".join(chr(t + 32) for t in tiles)) for _, _, _, e in recs for off, tiles in e}
    for hp, vy, st, pz in HUD_CASES:
        line = line_model(hp, vy, st, pz, 0, 0, 0xFF, 0, [0] * 4)
        assert (8, line[8:11]) in sent and (vy == 0 or (13, line[13:16]) in sent), (hp, vy)      # vy 0 is the standing Player's own value: nothing to queue
    every = {(off, "".join(chr(t + 32) for t in tiles)) for _, _, _, e in (parse_hd(r) for r in records(run, "hd")) for off, tiles in e}
    assert {line_model(0, 0, s, 0, 0, 0, 0xFF, 0, [0] * 4)[:6] for s in range(10)} | {"PAUSE "} <= {t for off, t in every if off == 0}     # GROUND: the Player's own state

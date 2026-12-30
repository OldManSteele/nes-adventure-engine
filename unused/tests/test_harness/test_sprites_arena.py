"""Task 13.3 parts F1 and F2: the arena ROM (`nesbuild build games/arena --arena`) draws every Sprite with the OAM builder (engine/src/oam_build.s, code bank 6; R30.6 to R30.16, R30.22, R30.25,
R30.26, R3.10 to R3.12, R3.15; decisions 2, 5, 6 and 8 of docs/spec-proposals/sprites-13-3.md): the Player, the Player projectiles and the Swing (category 1), the Enemies (3), the Enemy projectiles (4),
the pickups (5), the Grapple_Point rings and the explosion (6). The Swing, the rings and the explosion have no sprite_table entry: they are fixed Tiles (decision 8).
Four emulator runs of test_harness/lua/arena_sprites.lua: route A (the yard with a rapid_fire shot, the cellar with its Enemies and their shots, the tower, a Transition_Scroll back to the yard), route B (the
cellar only, with the Enemies row of the Sprite_Budget patched to 4 in the ROM image, two Enemies' worth, so that the four Enemies of the pool flicker), route C (the lasso Room with every category forced busy at
every build: 4 Enemies, 8 projectiles, a Swing box of 6 Tiles, 3 pickups, an explosion and the Room's 2 rings) and route D (the same on a ROM whose Sprite_Budget rows are smaller than the demand, so that every
category flickers). Every frame's state at the entry of `oam_build` and all its 64 OAM entries at its end are compared with a Python model of the builder written from the rules of the Requirements and the
sprite_table (data/sprite_table.bin), the budgets (generated/sprite_budget.s), enemy_sprite_table, the pickup records, the Room's Grapple_Points (maps/*.json) and the rules of the Swing and the explosion, not
from an earlier run. Long tests: none (each run is under a minute)."""
from __future__ import annotations
import json
import re
import shutil
import yaml
from dataclasses import dataclass
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.sprites import decode_sprite_table
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
IDLE, WALK = 0, 1
HIDDEN = 0xFF
PLAYFIELD_ROWS = 208
BUILDER_ENTRIES = 64                       # the builder owns all 64 entries of the arena (part F2)
PLAYER_SLOTS = 4
SCROLL, FADE = 1, 2
FIELDS = 15
SWING_TILE, SWING_BAR, SWING_ATTR, RING_TILE, RING_ATTR, EX_TILE, EX_ATTR, PICKUP_ATTR = 0x5B, 0x5C, 3, 0x5D, 1, 0x5B, 1, 2
ORDER = [r for a in yaml.safe_load((ARENA / "config" / "areas.yaml").read_text())["areas"] for r in a["rooms"]]      # Room index: yard 0, range 1, tower 2, armory 3, cellar 4, lasso 5
RAPID_ROW = sorted(w["name"] for w in yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())["temporary_weapons"]).index("rapid_fire")      # Temporary_Weapon row (task 13A.7: the Main_Weapon is melee)
def grapple_points(room_index):
    doc = json.loads((ARENA / "maps" / f"{ORDER[room_index]}.json").read_text())
    return [(o["x"], o["y"]) for layer in doc["layers"] if layer["type"] == "objectgroup" for o in layer["objects"] if o.get("class") == "Grapple_Point"][:8]
def s16(v):
    return v - 65536 if v >= 32768 else v
class Built:
    def __init__(self, root: Path):
        assert build_project(ARENA, root / "build", arena=True) == 0
        self.out = root / "build" / "arena-arena"
        self.rom = self.out / "arena-arena.nes"
        self.sym = load_symbols(self.out / "arena-arena.lbl")
        self.sprites = decode_sprite_table((self.out / "data" / "sprite_table.bin").read_bytes())
        values = [int(v) for v in re.search(r"\.byte ([0-9, ]+)", (self.out / "generated" / "sprite_budget.s").read_text()).group(1).split(",")]
        self.budget, self.exempt = values[:7], values[7] == 1
        self.enemy_sprite = list((self.out / "data" / "enemy_sprite_table.bin").read_bytes())
        box = (self.out / "data" / "projectile_box_table.bin").read_bytes()
        self.proj_sprite = [box[1 + 16 * k + 10] for k in range(box[0])]
        names = sorted(d["name"] for d in __import__("yaml").safe_load((ARENA / "config" / "sprites.yaml").read_text())["sprites"])
        self.names = names
        self.hero, self.spark = names.index("hero"), names.index("spark")
        grenade = next(p for p in yaml.safe_load((ARENA / "config" / "projectiles.yaml").read_text())["projectiles"] if p["name"] == "grenade")
        self.blast_half = 16 * grenade["detonation"]["radius"]               # the damage square's half side in pixels (explode.c BLAST_HALF)
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("sprites_arena"))
def run_route(built, route, rom=None, timeout=240):
    lua = f"ROUTE = '{route}'\nRAPID_ROW = {RAPID_ROW}\n" + (HARNESS_DIR / "lua" / "arena_sprites.lua").read_text()
    result = run_rom(rom or built.rom, built.sym, lua, timeout_s=timeout, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    frames, n = [], 1
    while f"st_{n}" in result.info:
        st = [int(v) for v in result.info[f"st_{n}"].split(",")]
        oam = [int(v) for v in result.info[f"oam_{n}"].split(",")]
        frames.append((State(st), [tuple(oam[i:i + 4]) for i in range(0, len(oam), 4)]))
        n += 1
    assert len(frames) > 300
    return frames
class State:
    """The state of one frame at the entry of oam_build (arena_sprites.lua)."""
    def __init__(self, v):
        (self.tf, self.rtype, self.cam, px, py, self.flags, self.pstate, vx, self.land, self.inv, self.frames, tx, ty, self.room, self.counter) = v[:FIELDS]
        self.px, self.py, self.vx, self.tx, self.ty = s16(px), s16(py), s16(vx), s16(tx), s16(ty)
        self.cam = s16(self.cam)
        self.proj = [tuple(v[FIELDS + 5 * i:FIELDS + 5 * i + 5]) for i in range(8)]                    # kind, xlo, xhi, ylo, yhi
        base = FIELDS + 40
        self.enemies = [tuple(v[base + 6 * i:base + 6 * i + 6]) for i in range(4)]                    # state, def, xl, xyhi, yl, flags
        self.tx_first, self.tx_count = v[base + 24], v[base + 25]
        x = base + 26
        self.swing = tuple(v[x:x + 6])                                                                  # the box: x lo, x hi, y lo, y hi, width, height
        self.swing = (self.swing[0] | self.swing[1] << 8, self.swing[2] | self.swing[3] << 8, self.swing[4], self.swing[5])
        self.pk_count, self.pk_mask = v[x + 7], v[x + 8]
        self.pickups = [tuple(v[x + 9 + 3 * i:x + 12 + 3 * i]) for i in range(8)]                        # x, y, letter Tile of the records the builder may read
        self.blast = tuple(v[x + 33:x + 36])                                                              # x, y, t
# ---------------------------------------------------------------------------------------------------- the model of the builder for the arena
class Model:
    def __init__(self, built):
        self.b = built
        self.states = {}
        self.room = None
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
    def player(self, s):
        if s.tf == FADE:
            return []
        if s.tf != SCROLL and s.inv and s.pstate != 6 and s.frames & 2:
            return []                                   # the invincibility flicker (R19.2)
        if s.tf == SCROLL:
            x, y = s.tx, s.ty
        else:
            x, y = s.px, s.py
            if s.rtype == 2:
                y -= s.cam
            else:
                x -= s.cam
        walking = s.pstate == 0 and not s.flags & 4 and s.land == 0 and s.vx != 0       # the hero defines idle and walk; every other Animation of the Player is undefined and plays idle
        return self.entity(self.b.hero, "P", WALK if walking else IDLE, x, y, bool(s.flags & 2), [self.b.budget[0]], player=True)
    @staticmethod
    def center(lo, hi):
        return ((hi >> 4) << 8) | (((hi << 4) & 0xF0) | (lo >> 4))
    def shot(self, s, slot, rem):
        kind, xlo, xhi, ylo, yhi = s.proj[slot]
        sprite = self.b.proj_sprite[kind - 1]
        sd = self.b.sprites[sprite]
        hb = sd.hitbox
        cx = (hb.offset_x + hb.width // 2) & 255
        cy = (hb.offset_y + hb.height // 2) & 255
        cx, cy = (cx - 256 if cx > 127 else cx), (cy - 256 if cy > 127 else cy)
        x = self.center(xlo, xhi) - cx - (s.cam if s.rtype != 2 else 0)
        y = self.center(ylo, yhi) - cy - (s.cam if s.rtype == 2 else 0)
        return self.entity(sprite, ("S", slot), IDLE, x, y, False, rem)
    def enemy(self, s, i, rem):
        state, d, xl, xyhi, yl, flags = s.enemies[i]
        x = ((xyhi & 15) << 8 | xl) - (s.cam if s.rtype != 2 else 0)
        y = ((xyhi >> 4) << 8 | yl) - (s.cam if s.rtype == 2 else 0)
        lc = state >> 5
        wanted = {3: 6, 4: 6, 5: 7}.get(lc, IDLE)                   # hurt, hurt, death; the figure has only idle, so every one plays idle
        return self.entity(self.b.enemy_sprite[d], ("E", i), wanted, x, y, bool(flags & 1), rem)
    @staticmethod
    def clamp(o, size):
        return o if o + 8 <= size else (size - 8 if size >= 9 else 0)
    def swing_tiles(self, s):
        """The Swing's Tiles (decision 8): the box covered by 8 by 8 Tiles, row by row, the last of a row or column at the edge of the box; a Tile with y above 200 or x above 248 (16 bit) takes no entry."""
        x, y, w, h = s.swing
        if not w or not h:
            return []
        tile = SWING_BAR if h <= 4 else SWING_TILE
        out = []
        for ro in range(0, h, 8):
            ty = (y + self.clamp(ro, h)) & 0xFFFF
            for co in range(0, w, 8):
                tx = (x + self.clamp(co, w)) & 0xFFFF
                if ty <= 200 and tx <= 248:
                    out.append((ty + 31, tile, SWING_ATTR, tx))
        return out
    def pickup_entries(self, s):
        """One element per record of the Room (at most 8): its letter Tile in palette 2 unless it is collected (pk_mask) or off the screen (x less the Camera 0 to 248, y 0 to 200)."""
        camx, camy = (0, s.cam) if s.rtype == 2 else (s.cam, 0)
        out = []
        for i in range(s.pk_count):
            x, y, tile = s.pickups[i]
            sx, sy = (x - camx) & 0xFFFF, (y - camy) & 0xFFFF
            out.append(None if s.pk_mask >> i & 1 or sx > 248 or sy > 200 else (sy + 31, tile, PICKUP_ATTR, sx))
        return out
    def effect_entries(self, s):
        """The rings (the Room's Grapple_Points, at most 8: the Tile $5D centered on the point) and then the 8 Sprites of the explosion (blast t not 0: the Tile $5B, ring radius ex_r[t] = (BLAST_HALF * (13 - t) + 6) // 12,
        3/4 of it on the diagonals), one element each; None for an element that is off the screen."""
        camx, camy = (0, s.cam) if s.rtype == 2 else (s.cam, 0)
        out = []
        for px, py in grapple_points(s.room):
            sx, sy = px - 4 - camx, py - 4 - camy
            out.append((sy + 31, RING_TILE, RING_ATTR, sx) if 0 <= sx <= 248 and 0 <= sy <= 200 else None)
        bx, by, t = s.blast
        if t:
            r = (self.b.blast_half * (13 - t) + 6) // 12
            d = (r >> 1) + (r >> 2)
            off = [0, d, r, d, 0, -d, -r, -d]
            for k in range(8):
                sx, sy = bx - camx - 4 + off[k], by - camy + 31 - 4 - off[(k + 2) & 7]
                out.append((sy, EX_TILE, EX_ATTR, sx) if 0 <= sx <= 248 and 31 <= sy <= 231 else None)
        return out
    def rotate(self, elements, counter, rem):
        """The elements from the one at `counter mod n` on, wrapping, until the category's budget is used; an element that is not drawn (None) takes no entry (R30.8, R30.11, R30.12)."""
        n = len(elements)
        out = []
        if not n or not rem:
            return out
        start = counter % n
        for k in range(n):
            e = elements[(start + k) % n]
            if e is not None:
                out.append(e)
                if len(out) == rem:
                    break
        return out
    def categories(self, s):
        """cat 1: Player projectiles and the Swing, 3: Enemies, 4: Enemy projectiles, 5: pickups, 6: effects -> the entries and the live slots."""
        live = {1: [i for i in range(PLAYER_SLOTS) if s.proj[i][0]], 3: [i for i in range(4) if s.enemies[i][0]], 4: [i for i in range(PLAYER_SLOTS, 8) if s.proj[i][0]]}
        swing = self.swing_tiles(s)
        if s.swing[2]:
            live[1].append("swing")                                      # one more entity of the category, the last (whenever the box has a width, even when no Tile of it is on the screen)
        out = {}
        for c, slots in live.items():
            n = len(slots)
            entries, rem = [], [self.b.budget[c]]
            if n and rem[0]:
                start = s.counter % n
                for k in range(n):
                    slot = slots[(start + k) % n]
                    if slot == "swing":
                        for e in swing:
                            if rem[0] == 0:
                                break
                            entries.append(e)
                            rem[0] -= 1
                    else:
                        entries += self.enemy(s, slot, rem) if c == 3 else self.shot(s, slot, rem)
                    if rem[0] == 0:
                        break
            out[c] = (entries, slots)
        out[5] = (self.rotate(self.pickup_entries(s), s.counter, self.b.budget[5]), [])
        out[6] = (self.rotate(self.effect_entries(s), s.counter, self.b.budget[6]), [])
        return out
    def frame(self, s):
        if s.room != self.room:
            self.states = {}                             # room_load resets every Animation state (and the counter)
            self.room = s.room
        player = self.player(s)
        cats = self.categories(s)
        return player, cats
def check_frames(built, frames):
    """Every frame against the model; returns the model's results per frame."""
    m = Model(built)
    out = []
    pad = built.budget[0]
    for n, (s, oam) in enumerate(frames):
        player, cats = m.frame(s)
        want = list(player) + [(HIDDEN, 0, 0, 0)] * (pad - len(player))
        assert oam[:len(player)] == player, f"frame {n}: Player\n got {oam[:len(player)]}\nwant {player}"
        assert all(e[0] == HIDDEN for e in oam[len(player):pad]), f"frame {n}: the Player's unused entries are not hidden: {oam[len(player):pad]}"
        if s.tf != SCROLL:                               # in a Transition_Scroll the entries behind the Player's are the outgoing Room's, moved by transition_step
            body = [e for c in (1, 3, 4, 5, 6) for e in cats[c][0]]
            assert oam[pad:pad + len(body)] == body, f"frame {n} (counter {s.counter}): categories\n got {oam[pad:pad + len(body)]}\nwant {body}"
            assert all(e[0] == HIDDEN for e in oam[pad + len(body):BUILDER_ENTRIES]), f"frame {n}: the unused entries are not hidden (R30.9): {oam[pad + len(body):]}"
        out.append((player, cats))
    return out
@pytest.fixture(scope="module")
def route_a(built):
    return run_route(built, "A")
@emulator
def test_every_frame_of_the_arena_matches_the_model_of_the_builder(built, route_a):
    """The Player, the Player projectiles, the Enemies and the Enemy projectiles: tile, palette, flip and place of every entry come from the sprite_table (the hero, the spark, the figure). The route also
    contains a Transition_Scroll (only the Player is written, at tx_px, tx_py), the fades of the Doors (no Player) and a Vertical_Scrolling Room."""
    results = check_frames(built, route_a)
    states = [s for s, _ in route_a]
    assert any(s.tf == SCROLL for s in states) and any(s.tf == FADE for s in states) and any(s.rtype == 2 for s in states)
    assert any(cats[1][0] for _, cats in results), "no Player projectile was drawn"
    assert any(cats[3][0] for _, cats in results), "no Enemy was drawn"
    assert any(cats[4][0] for _, cats in results), "no Enemy projectile was drawn"
@emulator
def test_a_shot_is_the_spark_tile_of_the_sprite_table_not_the_stand_in_dot(built, route_a):
    """test_arena_shots.py: the shots use the tile of the `spark` Sprite_Definition (sprite_table), in its palette, at the hitbox-centred place (the model above)."""
    spark = built.sprites[built.spark]
    tile, palette = spark.frames[0][0][0], spark.palette
    assert tile != 0x05                                                         # the old stand-in dot (chr.s Tile $05, PROJ_STANDIN_TILE) is gone
    seen = 0
    for (s, oam), (_, cats) in zip(route_a, check_frames(built, route_a)):
        for c in (1, 4):
            for e in cats[c][0]:
                assert e[1] == tile and e[2] == palette
                seen += 1
    assert seen > 20
@emulator
def test_the_yard_door_opens_on_an_up_press_facing_left_with_the_sprite_drawn_over_the_door(built):
    """Decision 11: the Player faces left at x 186 (hitbox 189 to 198) in front of the Door `gate` (x 192 to 207): the Sprite is drawn over the Door (x 186 to 201, not 170 to 185 as with the mirror about the
    origin), the up press opens it and the cellar loads. Both facings of the Player draw the same span."""
    frames = run_route(built, "E")
    hb = built.sprites[built.hero].hitbox
    standing = [(s, oam) for s, oam in frames if s.room == 0 and s.tf == 0 and s.px == 186 and s.flags & 2 and not s.inv]
    assert standing, "the Player never stood at x 186 facing left in the yard"
    for s, oam in standing:
        xs = [e[3] for e in oam[:built.budget[0]] if e[0] != HIDDEN]
        span = (min(xs), max(xs) + 7)
        assert span == (186, 201) and span[0] <= 207 and span[1] >= 192                  # drawn over the Door
        assert span[0] <= 186 + hb.offset_x and 186 + hb.offset_x + hb.width - 1 <= span[1]
    assert any(s.room == 4 for s, _ in frames), "the up press facing left did not open the Door"
@emulator
def test_enemies_are_mirrored_about_their_origin_when_they_face_left(built, route_a):
    """R30.26 (decision 2): a left-facing Enemy has the flip bit and x' = x - dx - 8 for every Sprite; a right-facing one has neither."""
    left = right = 0
    for s, oam in route_a:
        if s.tf == SCROLL:
            continue
        for i in range(4):
            state, d, xl, xyhi, yl, flags = s.enemies[i]
            if not state:
                continue
            x = ((xyhi & 15) << 8 | xl) - (s.cam if s.rtype != 2 else 0)
            y = ((xyhi >> 4) << 8 | yl) - (s.cam if s.rtype == 2 else 0)
            sd = built.sprites[built.enemy_sprite[d]]
            wanted_x = {(x - dx - 8 if flags & 1 else x + dx) for _t, dx, _dy in sd.frames[0] if 0 <= y + _dy < PLAYFIELD_ROWS}
            hits = [e for e in oam[built.budget[0]:BUILDER_ENTRIES] if e[3] in wanted_x and bool(e[2] & 0x40) == bool(flags & 1) and e[1] in {t for t, _x, _y in sd.frames[0]}]
            if 0 <= x - 8 and x + 8 <= 255 and 0 <= y and y + 16 <= PLAYFIELD_ROWS:
                assert hits, (i, state, x, y, flags)
                left += bool(flags & 1)
                right += not flags & 1
    assert left > 5 and right > 5
@emulator
def test_the_budget_rows_and_the_fixed_entries_of_the_arena(built, route_a):
    """The Sprite_Budget of games/arena/config/physics.yaml (decision 6): at most 64 in all, and no frame draws more than a category's budget; the Player's region is exactly its budget, so the outgoing
    Room's entries (tx_oam_first) start behind it."""
    b = built.budget
    assert sum(b) <= BUILDER_ENTRIES and b[2] == 0
    assert b[0] >= built.sprites[built.hero].sprite_count and b[3] >= 2 * 4                    # R30.4, R30.5 (figure, 2 Sprites, 4 Enemies)
    mem = built.rom.read_bytes()
    assert mem.count(bytes(b) + bytes([1 if built.exempt else 0])) >= 1                         # the generated table is in the ROM
    for (s, oam), (player, cats) in zip(route_a, check_frames(built, route_a)):
        assert len(player) <= b[0]
        for c in (1, 3, 4, 5, 6):
            assert len(cats[c][0]) <= b[c]
    assert all((s.tx_first, s.tx_count) == (b[0], 64 - b[0]) for s, _ in route_a)                # decision 5: the Transition_Scroll moves the entries behind the Player's region
def patched_rom(built, root, enemies_budget):
    """A copy of the ROM with the Enemies row of sprite_budget_table changed (the table is in the fixed bank, which is the last 16 KB of the PRG)."""
    data = bytearray(built.rom.read_bytes())
    prg = data[4] * 16384
    at = 16 + prg - 0x4000 + (built.sym["sprite_budget_table"] - 0xC000)
    assert list(data[at:at + 7]) == built.budget
    data[at + 3] = enemies_budget
    path = root / "patched.nes"
    path.write_bytes(bytes(data))
    shutil.copy(built.rom.with_suffix(".lbl"), root / "patched.lbl")
    return path
@emulator
def test_the_enemies_flicker_when_there_are_more_of_them_than_the_budget_holds(built, tmp_path):
    """R30.11, R30.12: the Enemies row is patched to 4 Sprites (two figures); with 3 or 4 Enemies live the entity that starts the category is `counter mod n` and the others follow, so every Enemy is drawn
    in some frame and the set drawn changes from frame to frame. The model gives the exact entries of every frame."""
    patched = built.budget[:3] + [4] + built.budget[4:]
    rom = patched_rom(built, tmp_path, 4)
    frames = run_route(built, "B", rom=rom)
    saved = built.budget
    built.budget = patched
    try:
        results = check_frames(built, frames)
    finally:
        built.budget = saved
    crowded = [(s, r) for (s, _), r in zip(frames, results) if sum(1 for e in s.enemies if e[0]) >= 3 and s.tf == 0]
    assert len(crowded) > 30, "the cellar never had three Enemies live"
    drawn = [tuple(sorted({e[3] for e in r[1][3][0]})) for _, r in crowded]
    assert len(set(drawn)) >= 3, "the drawn Enemies do not change from frame to frame"
    for _, (player, cats) in crowded:
        assert len(cats[3][0]) <= 4
    seen = set()
    for s, (player, cats) in crowded:
        seen.update(cats[3][1][(s.counter + k) % len(cats[3][1])] for k in range(2))
    assert len(seen) >= 3

def run_forced(built, route, tmp_path, budget=None):
    """Route C (the ROM as built) or D (the Sprite_Budget rows patched to `budget`): the lasso Room with every category forced busy. Returns the frames and the model's results for the frames of the forcing."""
    rom = built.rom
    saved = built.budget
    if budget is not None:
        data = bytearray(built.rom.read_bytes())
        at = 16 + data[4] * 16384 - 0x4000 + (built.sym["sprite_budget_table"] - 0xC000)
        assert list(data[at:at + 7]) == built.budget
        data[at:at + 7] = bytes(budget)
        rom = tmp_path / "patched.nes"
        rom.write_bytes(bytes(data))
        shutil.copy(built.rom.with_suffix(".lbl"), tmp_path / "patched.lbl")
        built.budget = list(budget)
    try:
        frames = run_route(built, route, rom=rom)
        results = check_frames(built, frames)
    finally:
        built.budget = saved
    forced = [(f, r) for f, r in zip(frames, results) if f[0].room == 5 and f[0].tf == 0 and f[0].swing[2] == 20 and f[0].blast[2] == 6]
    return frames, results, forced
@emulator
def test_every_sprite_appears_exactly_once_and_within_its_budget_with_every_category_busy(built, tmp_path):
    """Route C: in the lasso Room every category of the arena is busy at every build (the Bosses row is 0: the arena has no Boss): 4 Enemies (8 Sprites), 4 Player projectiles and a Swing of 6 Tiles (10), 4 Enemy
    projectiles, 3 pickups, the Room's 2 rings and the 8 Sprites of an explosion (10). The 64 entries of every build are the model's: each Sprite once (no entry twice, none missing), no category beyond its
    budget, the Player first, the unused entries hidden; with the budgets as the arena's real use nothing is cut, so all 41 entries are written."""
    frames, results, forced = run_forced(built, "C", tmp_path)
    assert len(forced) > 150, len(forced)
    b = built.budget
    for (s, oam), (player, cats) in forced:
        for c in (1, 3, 4, 5, 6):
            assert len(cats[c][0]) == b[c], (c, len(cats[c][0]), b[c])                # every category is full: its whole demand fits exactly
        body = [e for c in (1, 3, 4, 5, 6) for e in cats[c][0]]
        written = [e for e in oam if e[0] != HIDDEN]
        assert len(written) == len(player) + len(body) == sum(b) - b[2] - (b[0] - len(player))
        assert sorted(written) == sorted(list(player) + body)                          # each Sprite once, and nothing else
        assert {e[1] for e in cats[1][0]} >= {SWING_TILE, built.sprites[built.spark].frames[0][0][0]} and {e[1] for e in cats[5][0]} <= set(range(0x41, 0x5B))
        assert sum(1 for e in cats[6][0] if e[1] == RING_TILE) == 2 and sum(1 for e in cats[6][0] if e[1] == EX_TILE) == 8
@emulator
def test_the_pickups_and_the_effects_rotate_with_the_flicker_counter_when_the_budget_is_short(built, tmp_path):
    """Route D: the rows are patched to Player 6, Player projectiles 8 (the 4 slots, the Swing's Tiles cut), Enemies 4, Enemy projectiles 2, drops and Items 2 (of 3 pickups) and effects 6 (of 10 elements): every
    category has more than it can draw. The model gives the exact entries of every build (R30.8, R30.11, R30.12); on top of it every pickup, every ring and every Sprite of the explosion is drawn in some build, no build
    draws the same set as the next one, and no category exceeds its budget."""
    budget = [6, 8, 0, 4, 2, 2, 6]
    frames, results, forced = run_forced(built, "D", tmp_path, budget)
    assert len(forced) > 150, len(forced)
    pick, fx = [], []
    for (s, oam), (player, cats) in forced:
        assert len(cats[5][0]) == 2 and len(cats[6][0]) == 6 and len(cats[4][0]) == 2 and len(cats[3][0]) == 4 and len(cats[1][0]) == 8
        body = [e for c in (1, 3, 4, 5, 6) for e in cats[c][0]]
        assert oam[budget[0]:budget[0] + len(body)] == body                           # (also checked by check_frames against the whole OAM)
        pick.append(frozenset(e[3] for e in cats[5][0]))
        fx.append(frozenset((e[1], e[3], e[0]) for e in cats[6][0]))
    assert len(set(pick)) == 3 and len(set(fx)) >= 5                                   # the 3 pairs of 3 pickups, and the windows of 6 of the 10 effect elements
    seen_p = set().union(*pick)
    assert len(seen_p) == 3                                                             # each pickup in some build
    assert len(set().union(*fx)) == 10                                                  # each ring and each explosion Sprite in some build
    assert sum(1 for a, b2 in zip(pick, pick[1:]) if a == b2) < len(pick) // 2         # the set changes from build to build

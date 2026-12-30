"""Engine fix list item 13: the dynamite of the arena ROM (`nesbuild build games/arena --arena`). The arena's grenade is thrown with speed 48 and lift 48 (projectiles.yaml, written by
make_arena.py), dynamite_blast allows one live stick (max_projectiles 1), and the detonation is tracked by explode.c and drawn by the OAM builder (task 13.3 part F2: the effects
category of oam_build.s; OAM entries 56 to 63 until then): 8 Sprites on a ring that grows to the edge of the damage square (16 x radius pixels from the centre), for BLAST_FRAMES - 1 = 11 passes, then none;
a Sprite outside the screen takes no entry, and the entries come in the order of the flicker start, so each pass is compared as a set; a pause holds it. One emulator run (test_harness/lua/arena_blast.lua).
Expected values come from projectiles.yaml and weapons.yaml, not from an earlier run. Needs cc65 and Mesen like the other harness tests. Long tests: none."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
EX_TILE = 0x5B                                  # chr.s, ARENA: the solid colour 2 Tile (Tile $01 until task 13.3 part F1, which maps the Shared_Sprite_Bank to Tiles 0 to 63)
emulator = pytest.mark.emulator
PROJ = {p["name"]: p for p in yaml.safe_load((ARENA / "config" / "projectiles.yaml").read_text())["projectiles"]}
GRENADE = PROJ["grenade"]
KIND = sorted(PROJ).index("grenade") + 1                                 # proj_kind: the projectile_table index (sorted names) plus 1
HALF = 16 * GRENADE["detonation"]["radius"]
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
SPECIALS = [s["name"] for s in WEAPONS["special_items"]]
DYN = next(s for s in WEAPONS["special_items"] if s["name"] == "dynamite_blast")
ABILITIES = yaml.safe_load((ARENA / "config" / "abilities.yaml").read_text())
DRAWN, TOP, HIDDEN, AMMO = 11, 31, 255, 3


def ability_bit():
    return 1 << next(a["id"] for a in ABILITIES["abilities"] if a["name"] == DYN["ability"])         # Ability_Mask bit = the Ability id


LUA = f"local DYN_SEL = {SPECIALS.index('dynamite_blast') + 1}\nlocal DYN_ABILITY = {ability_bit()}\nlocal KIND = {KIND}\n" + (HARNESS_DIR / "lua" / "arena_blast.lua").read_text()


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_blast")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result


def parse(v):
    slots, oam, ammo, cam = v.split("|")
    slots = [tuple(int(x) for x in s.replace(":", ",").split(",")) for s in slots.split()]
    oam = [tuple(int(x) for x in e.split("/")) for e in oam.split()]
    cx, cy, paused = (int(x) for x in cam.split(","))
    return slots, oam, int(ammo), (cx, cy), paused


def recs(run, prefix, n):
    return [parse(run.info[f"{prefix}_{k}"]) for k in range(1, n + 1)]


def shown(rec):
    return any(e[0] != HIDDEN for e in rec[1])


def test_the_arena_grenade_is_thrown_further_and_one_stick_at_a_time():
    assert (GRENADE["speed"], GRENADE["lift"]) == (48, 48) and DYN["weapon"]["max_projectiles"] == 1


@emulator
def test_the_stick_flies_far_one_at_a_time_and_the_explosion_is_drawn_on_the_damage_ring(run):
    r = recs(run, "f", 60)
    live = [k for k, rec in enumerate(r) if any(s[0] == KIND for s in rec[0])]
    assert live and live[0] == 0 and live == list(range(len(live)))                 # one flight from the press on
    path = [next(s for s in r[k][0] if s[0] == KIND) for k in live]
    assert path[-1][1] - path[0][1] >= 64                                          # about 84 px on the yard floor (it was about 15)
    assert min(p[2] for p in path) <= path[0][2] - 12                              # it rises before it falls
    assert all(sum(1 for s in r[k][0] if s[0]) == 1 for k in live)                 # the second press (pass 6) made no second stick
    assert r[0][2] == r[10][2] == AMMO - 1                                         # one stick spent; the refused press spent nothing
    cx, cy = path[-1][1], path[-1][2]                                              # the last centre before the detonation
    boom = live[-1] + 1
    drawn = [k for k in range(boom, 60) if shown(r[k])]
    assert drawn == list(range(boom, boom + DRAWN))                                # 11 passes, then hidden
    for j, k in enumerate(drawn):
        _slots, oam, _a, (camx, camy), _p = r[k]
        radius = (HALF * (j + 2) + 6) // 12
        assert all(e[2] == EX_TILE and e[3] == 1 for e in oam if e[0] != HIDDEN)     # the solid Tile, palette 1
        got = {(e[0], e[1]) for e in oam}
        top, right = (cx - camx - 4, cy - camy + TOP - 4 - radius), (cx - camx - 4 + radius, cy - camy + TOP - 4)           # x, y of the Sprites at the top and at the right of the ring
        assert (top in {(x, y) for y, x in got}) or not (0 <= top[0] <= 248 and TOP <= top[1] <= 231), (j, top, got)
        assert (right in {(x, y) for y, x in got}) or not (0 <= right[0] <= 248 and TOP <= right[1] <= 231), (j, right, got)
    assert (HALF * 12 + 6) // 12 == HALF                                           # the last ring is the edge of the damage square


@emulator
def test_no_brk_runs_while_shooting_and_throwing(run):
    """A BRK enters the IRQ handler like the split IRQ and moves the Playfield scroll for a frame (the user saw another Room flicker on every shot): none may run."""
    assert run.info["brk"] == "0"


@emulator
def test_a_pause_holds_the_explosion(run):
    r = recs(run, "p", 90)
    drawn = [k for k in range(90) if shown(r[k])]
    paused = [k for k in drawn if r[k][4] == 1]
    assert len(paused) >= 18                                                       # held on screen through the pause
    assert len({tuple(sorted(r[k][1])) for k in paused}) == 1                      # the same picture every paused pass (the entries come in the order of the flicker start, which moves)
    assert drawn == list(range(drawn[0], drawn[0] + len(drawn))) and len(drawn) == DRAWN + len(paused)

CASES = [f"y{i}" for i in range(1, 10)] + [f"r{i}" for i in range(1, 7)] + [f"t{i}" for i in range(1, 7)]
def model(cx, cy, camx, camy, j):
    """explode.c / explode_a.s as the documented rules: the drawn pass j (0 to 10) has t = 11 - j; the ring radius is the edge of the damage square times (13 - t) / 12 (rounded); 8 Sprites from the
    top, clockwise, the diagonals at 3/4 of the radius; a Sprite outside x 0 to 248 or y 31 to 231 (Room pixels less the Camera, the top left of the 8 by 8 Tile) is hidden (Y $FF)."""
    r = (HALF * (j + 2) + 6) // 12
    d = (r >> 1) + (r >> 2)
    off = [0, d, r, d, 0, -d, -r, -d]
    out = []
    for k in range(8):
        sx = cx - camx - 4 + off[k]
        sy = cy - camy + TOP - 4 - off[(k + 2) & 7]
        out.append(None if sx < 0 or sx > 248 or sy < TOP or sy > 231 else (sy, sx))
    return out
def case(run, tag, n=13):
    assert f"{tag}_dead" not in run.info, (tag, run.info.get(f"{tag}_dead"))
    cx, cy, room = (int(v) for v in run.info[f"{tag}_c"].split(","))
    passes = []
    for m in range(1, n + 1):
        oam, rest = run.info[f"{tag}_{m}"].split("|")
        passes.append(([tuple(int(x) for x in e.split("/")) for e in oam.split()], tuple(int(x) for x in rest.split(","))))
    return cx, cy, room, passes
@emulator
def test_the_explosion_is_drawn_as_the_model_says_at_every_radius_edge_and_camera(run):
    """Forced detonations (arena_blast.lua) in the yard (Camera 0: the middle, the Room edges and corners), the scrolled range (Horizontal_Scrolling) and the tower (Vertical_Scrolling): the 8 OAM
    explosion entries of every one of the 11 drawn passes equal the model's (Y, X; the solid Tile EX_TILE, palette 1; the Sprites outside the screen have no entry), and the passes after them have none."""
    assert run.info["forced_cases"] == "done"
    shown_total, hidden_total, scrolled = 0, 0, set()
    for tag in CASES:
        cx, cy, _room, passes = case(run, tag)
        drawn = [k for k, (oam, _r) in enumerate(passes) if any(e[0] != HIDDEN for e in oam)]
        # the stick is freed after the pass that follows the teleport: the first recorded pass is the detonation pass (t 12 -> 11)
        for j in range(DRAWN):
            oam, (camx, camy, paused, _rl, _tf) = passes[j]
            assert paused == 0
            if tag[0] != "y":
                scrolled.add((tag[0], camx, camy))
            want = [w for w in model(cx, cy, camx, camy, j) if w is not None]
            got = sorted((e[0], e[1], e[2], e[3]) for e in oam)
            assert got == sorted((w[0], w[1], EX_TILE, 1) for w in want), (tag, j, got, want, cx, cy, camx, camy)       # the Sprites that are inside the screen, each once; none for the others
            shown_total += len(want)
            hidden_total += 8 - len(want)
        assert passes[DRAWN][0] == [] and passes[DRAWN + 1][0] == [], tag                                                  # 11 passes, then none
    assert shown_total > 400 and hidden_total > 40                                  # the Room edges hid some Sprites, the rest were drawn
    assert any(c[0] == "r" and c[1] > 0 for c in scrolled) and any(c[0] == "t" and c[2] > 0 for c in scrolled)      # the Camera was scrolled in both Rooms
@emulator
def test_a_room_change_ends_the_explosion(run):
    cx, cy, room, passes = case(run, "rc", 90)
    assert room == 0
    early = [oam for oam, rest in passes[:3] if rest[3] == 0]
    assert early and all(oam for oam in early)                                       # drawn in the yard before the Door
    after = [(oam, rest) for oam, rest in passes if rest[3] == 4 and rest[4] == 0]
    assert len(after) > 20 and all(not oam for oam, _r in after[1:])                 # the Room load pass (the first record of the cellar) may still show the old picture; the first gameplay pass ends it and nothing is drawn again

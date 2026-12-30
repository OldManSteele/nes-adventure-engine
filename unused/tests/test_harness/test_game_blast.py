"""Task 15 part B2: the explosion of a detonating projectile is drawn in the game ROM (`nesbuild build games/dust_and_iron --game`). Before this part `game.c` passed the OAM builder a blast_t of t = 0
and the Dynamite blast damaged but drew nothing. dynamite_blast throws the grenade (projectiles.yaml: a detonation of radius 2 Metatiles, a 32 pixel half side); explode_frame (code bank 7) follows it
and the builder (code bank 9) draws the 8 Sprites (Tile $5B, palette 1) of a ring that grows to the edge of the damage square, for BLAST_FRAMES - 1 = 11 passes, then none; the Sprites outside the screen take
no entry. The slice's effects budget (config_generated.h SPRITE_BUDGET_EFFECTS, 4: the 64 OAM entries are all given out, R30.2) lets 4 of the 8 Sprites through a pass, starting at the flicker counter (R30.12), so
each pass is compared as a subset of the model's ring and its size is the budget (or the visible Sprites if fewer); a pause holds the ring (the arena's rules, test_arena_blast.py, with its budget of 10). The Dynamite is thrown in the street at
the start (Camera 0) and in the scrolled part (Camera above 0); the expected entries come from projectiles.yaml and weapons.yaml. No pass above 29,780 cycles is allowed from the throw on (the boot frames are not measured). The Player's own throw is
the only input. Needs cc65 and Mesen. Long tests: none (about a minute each run)."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
EX_TILE, DRAWN, TOP, HIDDEN = 0x5B, 11, 31, 255
pytestmark = pytest.mark.emulator
PROJ = {p["name"]: p for p in yaml.safe_load((PROJECT / "config" / "projectiles.yaml").read_text())["projectiles"]}
GRENADE = PROJ["grenade"]
KIND = sorted(PROJ).index("grenade") + 1                                 # proj_kind: the projectile_table index (sorted names) plus 1
HALF = 16 * GRENADE["detonation"]["radius"]
WEAPONS = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())
SPECIALS = [s["name"] for s in WEAPONS["special_items"]]
DYN = next(s for s in WEAPONS["special_items"] if s["name"] == "dynamite_blast")
ABILITIES = yaml.safe_load((PROJECT / "config" / "abilities.yaml").read_text())
DYN_ABILITY = 1 << next(a["id"] for a in ABILITIES["abilities"] if a["name"] == DYN["ability"])      # Ability_Mask byte 0 (the id is below 8)
LUA = (HARNESS_DIR / "lua" / "game_blast.lua").read_text()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_blast")
    assert build_project(PROJECT, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    header = (out / "generated" / "config_generated.h").read_text()
    budget = int(next(l.split()[2] for l in header.splitlines() if l.startswith("#define SPRITE_BUDGET_EFFECTS ")))
    return out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), budget
def play(built, x0, npass, pause, keep=False):
    rom, symbols, _budget = built
    prelude = f"X0 = {x0}\nDYN_SEL = {SPECIALS.index('dynamite_blast') + 1}\nDYN_ABILITY = {DYN_ABILITY}\nNPASS = {npass}\nPAUSE = {1 if pause else 0}\nKEEP = {1 if keep else 0}\n"
    result = run_rom(rom, symbols, prelude + LUA, timeout_s=250, allow_lag=True, save_ram=bytes(8192))      # an erased Save_Slot: Mesen keeps a .sav per ROM name, and a Save_Record left by an earlier test would make the title CONTINUE instead of a New Game
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    assert result.info["over"] == "0", (result.info["over"], result.info["maxpass"])             # no lag frame from the throw on (the boot frames are not measured)
    print(f"BLAST x0={x0}: worst pass {result.info['maxpass']}, worst with the explosion drawn {result.info['maxex']}")
    recs = []
    for k in range(1, npass + 1):
        proj, oam, rest = result.info[f"f_{k}"].split("|")
        kind, px, py = (int(v) for v in proj.split(":"))
        entries = [tuple(int(v) for v in e.split("/")) for e in oam.split()]
        camx, camy, paused, room, state = (int(v) for v in rest.split(","))
        recs.append((kind, px, py, entries, camx, camy, paused, room, state))
    return recs
def model(cx, cy, camx, camy, j):
    """explode.c / explode_a.s as documented: the drawn pass j (0 to 10) has t = 11 - j; the ring radius is the edge of the damage square times (j + 2) / 12 (rounded); 8 Sprites from the top, clockwise,
    the diagonals at 3/4 of the radius; a Sprite outside x 0 to 248 or y 31 to 231 (Room pixels less the Camera, the top left of the 8 by 8 Tile) has no entry."""
    r = (HALF * (j + 2) + 6) // 12
    d = (r >> 1) + (r >> 2)
    off = [0, d, r, d, 0, -d, -r, -d]
    out = []
    for k in range(8):
        sx = cx - camx - 4 + off[k]
        sy = cy - camy + TOP - 4 - off[(k + 2) & 7]
        if 0 <= sx <= 248 and TOP <= sy <= 231:
            out.append((sy, sx, EX_TILE, 1))
    return sorted(out)
def detonation(recs):
    live = [k for k, r in enumerate(recs) if r[0] == KIND]
    assert live and live == list(range(live[0], live[0] + len(live))), live          # one flight
    return live[-1] + 1, (recs[live[-1]][1], recs[live[-1]][2])
@pytest.mark.parametrize("x0", [24, 300], ids=["camera_0", "scrolled"])
def test_the_dynamite_blast_is_drawn_on_the_damage_ring(built, x0):
    recs = play(built, x0, 90, False)
    boom, (cx, cy) = detonation(recs)
    for j in range(DRAWN):
        kind, _px, _py, oam, camx, camy, paused, _room, state = recs[boom + j]
        assert paused == 0 and state != 6
        want = model(cx, cy, camx, camy, j)
        assert len(oam) == min(built[2], len(want)) and set(oam) <= set(want) and len(set(oam)) == len(oam), (j, sorted(oam), want, cx, cy, camx, camy)
    assert all(not r[3] for r in recs[boom + DRAWN:])                                 # 11 passes, then none
    assert all(not r[3] for r in recs[:boom])                                         # nothing before the detonation
    assert sum(len(model(cx, cy, recs[boom + j][4], recs[boom + j][5], j)) for j in range(DRAWN)) >= 60     # most Sprites are on the screen
    assert (HALF * 12 + 6) // 12 == HALF                                              # the last ring is the edge of the damage square
def test_a_pause_holds_the_explosion(built):
    recs = play(built, 24, 90, True)
    drawn = [k for k, r in enumerate(recs) if r[3]]
    paused = [k for k in drawn if recs[k][6] == 1]
    assert len(paused) >= 18                                                          # held on screen through the pause
    ring = {e for k in paused for e in recs[k][3]}
    assert len(ring) <= 8 and all(len(recs[k][3]) == min(built[2], len(ring)) for k in paused)         # the same ring every paused pass, the budget's share of it, the share moving with the flicker
    assert len(ring) > built[2]
    assert drawn == list(range(drawn[0], drawn[0] + len(drawn))) and len(drawn) == DRAWN + len(paused)
@pytest.mark.parametrize("x0", [24, 300, 600, 900], ids=["x24", "x300", "x600", "x900"])
def test_a_detonation_with_the_enemies_alive_has_no_lag_frame(built, x0):
    """The Enemy_Pool is left as the street fills it (the Player is kept alive): play() fails on a pass above 29,780 cycles from the throw on, and the picture is still drawn."""
    recs = play(built, x0, 90, False, keep=True)
    boom, _c = detonation(recs)
    assert any(r[3] for r in recs[boom:boom + DRAWN])

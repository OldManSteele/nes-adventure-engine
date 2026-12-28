"""Task 10.7 part G1: the recorded session of the arena (test_harness/recordings/arena.txt; property P21). The recording plays the whole arena with controller input only (no state was
ever written to the ROM; test_harness/record_arena.py made it): every Weapon fired at every Archetype, a kill of each Archetype, the cap of 4 in the cellar, a timed and use limited
Temporary_Weapon run out, an Item_Ammo Special_Item run to the Ammo_Warning, the SELECT cycle, both Grapple_Points of the lasso Room, a death and the respawn, and Rooms of all three types.
This test replays it twice (test_harness/lua/arena_session.lua): the per-frame state hashes of the two runs must be equal (P21) and every mark must exist.
Part G2 checks, on the replayed per-frame state, the rule of every mark class (the table is derived from games/arena: weapons.yaml, abilities.yaml, pickups.txt, the Rooms' maps and
starting_state.yaml; see MARK_RULES below) and, over the whole replay, the pool of Enemies (never above Max_Active_Enemies), the Health, the SELECT cycle order and the cycles of every
main-loop pass (the frame figure of test_arena_cycles.py: from the NMI that released the pass to frame_end, limit 29,780 of engine/docs/cpu-budget.md).
LAG ALLOWANCE (decision 22 of docs/spec-proposals/combat-10-7.md, carried to task 10.8): the three shooting cases that lag (the cellar while shooting with live Enemies, the 4 Enemy projectiles live (8 before task 10.8 decision 37),
a melee_special Swing in the cellar) are all passes in the cellar with a live Enemy, so a pass in the cellar with at least one live Enemy may lag; every lag frame is printed with its Room.
Task 10.8 removes the allowance (ALLOWED_LAG_ROOMS) when it brings those cases under 29,780. Load passes (a Room or tf_mode change in the pass, and the boot pass) are outside the limit.
The FOURTH CASE of decision 27 (a wisp_pair shot in range) is gone: engine fix list item 5 removed wisp_pair from the arena (wisp followed in Minibosses and homing removed).
SIXTH CASE (decision 31) REMOVED in task 10.8 part 3a: with at most 4 Enemy projectiles (decision 37) and the arena recording made again (test_harness/record_arena.py), no pass in range lags, so only
the cellar allowance is left. The Enemy-projectile part of the allowance is tighter by one case; the cellar part stays until the other cases are under 29,780.
Any other lag frame fails the test. Needs cc65 and Mesen like the other harness tests. Long tests: none (a replay takes about half a minute; the two replays about one minute)."""
import json
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, parse_recording, run_rom
from harness.statehash import compare, record_from_info
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
ARENA = REPO / "games" / "arena"
RECORDING = HARNESS_DIR / "recordings" / "arena.txt"
LUA = (HARNESS_DIR / "lua" / "arena_session.lua").read_text()
emulator = pytest.mark.emulator
FRAME_LIMIT = 20000                       # the target of task 10.7 part G1
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
PICKUPS = [w["name"] for w in WEAPONS["temporary_weapons"]] + [s["name"] for s in WEAPONS["special_items"]]
FIRED = [yaml.safe_load((ARENA / "config" / "starting_state.yaml").read_text())["main_weapon"]] + [w["name"] for w in WEAPONS["temporary_weapons"]] + [s["name"] for s in WEAPONS["special_items"] if s["name"] != "lasso"]
ARCHETYPES = ["patrol", "shooter", "flyer"]
ROOMS = [r for a in yaml.safe_load((ARENA / "config" / "areas.yaml").read_text())["areas"] for r in a["rooms"]]
WANT = (["boot"] + [f"pickup_{n}" for n in PICKUPS] + [f"fire_{w}_{a}" for w in FIRED for a in ARCHETYPES] + ["fire_lasso", "grapple_landed_1", "grapple_landed_2"]
        + [f"kill_{a}" for a in ARCHETYPES] + ["cap_reached", "runout_buckshot", "runout_rapid_fire", "expired_timed_burst", "ammo_warning", "ammo_warning_dynamite_blast", "select_cycle",
                                              "death", "respawned", "death_weapon_cleared"] + [f"room_{r}" for r in ROOMS] + ["final"])
def read_marks(path=RECORDING):
    """(the controller bytes of the frames, {mark name: number of frames before the mark})."""
    frames, marks, n = parse_recording(path), {}, 0
    for line in path.read_text().splitlines():
        text = line.strip()
        m = re.fullmatch(r"#\s*mark:\s*(\w+)", text)
        if m:
            marks[m.group(1)] = n
        elif text and not text.startswith("#"):
            n += 1
    return frames, marks
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_session")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    return out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl")
def play(built):
    """One replay: the RunResult (the per-frame state and the cycle figures are in its info)."""
    rom, sym = built
    frames, _ = read_marks()
    n = len(frames) + 3
    result = run_rom(rom, sym, f"RUN_FRAMES = {n}\n" + LUA, recording=frames + [0, 0, 0], timeout_s=280, allow_lag=True)     # the Room loads lag by design; G2 checks the cycles
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    return result
@pytest.fixture(scope="module")
def runs(built):
    return play(built), play(built)
@pytest.fixture(scope="module")
def session(runs):
    """Two replays of the recording (P21): their per-frame state."""
    return record_from_info(runs[0].info), record_from_info(runs[1].info)
@emulator
def test_the_recording_replays_twice_with_equal_per_frame_state_hashes(session):
    a, b = session
    assert len(a.frames) == len(read_marks()[0]) + 3
    assert compare(a, b) is None
    assert a.final_hash == b.final_hash
    print("frames", len(a.frames), "final hash", f"{a.final_hash:08X}")
def test_the_recording_has_every_mark_in_order_and_fits_the_frame_target():
    frames, marks = read_marks()
    assert [m for m in WANT if m not in marks] == []
    assert list(marks.values()) == sorted(marks.values()) and marks["boot"] > 0 and marks["final"] <= len(frames)
    assert len(frames) < FRAME_LIMIT, len(frames)
    text = RECORDING.read_text()
    assert "poke" not in text.lower() and all(not l.strip().startswith("ph_") for l in text.splitlines())      # a recording has buttons only (recording.py rejects anything else)

@emulator
def test_a_death_removes_the_temporary_weapon_and_keeps_the_special_items_and_their_item_ammo(session):
    """Decision 25 (R23.31): the arena loop calls wpn_death on the frame the Player dies. Checked on the replayed per-frame state: before the death the Temporary_Weapon is held, after the
    respawn it is none (255) and Item_Ammo of every Special_Item and the Ability mask are what they were."""
    a, _ = session
    _, marks = read_marks()
    col = {n: i for i, n in enumerate(a.names)}
    before, after = a.frames[marks["death"] - 4], a.frames[marks["death_weapon_cleared"] - 1]
    assert before[col["state"]] != 6 and before[col["tmptype"]] != 255
    assert after[col["tmptype"]] == 255 and after[col["tmpval"]] == 0 and after[col["state"]] != 6
    for name in ("ammo0", "ammo1", "ammo2", "abil"):
        assert after[col[name]] == before[col[name]], name
    assert any(before[col[n]] for n in ("ammo0", "ammo1", "ammo2")) or before[col["abil"]]      # something was there to keep
# ===================================================================================================================================================== part G2: the state at the marks
# Everything below is derived from the arena's data (weapons.yaml, abilities.yaml, starting_state.yaml, physics.yaml, enemies.yaml, pickups.txt, the Rooms' maps), not from observed values.
ABILITY_ID = {a["name"]: a["id"] for a in yaml.safe_load((ARENA / "config" / "abilities.yaml").read_text())["abilities"]}
START = yaml.safe_load((ARENA / "config" / "starting_state.yaml").read_text())
MAX_HEALTH = int(START["max_health"])
PHYSICS = yaml.safe_load((ARENA / "config" / "physics.yaml").read_text()) or {}
MAX_ACTIVE = int(PHYSICS.get("max_active_enemies", 5))                    # R29.1: Max_Active_Enemies, the Enemy_Pool size
ENEMY_DEFS = sorted(yaml.safe_load((ARENA / "config" / "enemies.yaml").read_text())["enemies"], key=lambda e: e["name"])      # the definition index is the sorted position
ARCH = {"Patrol": "patrol", "Shooter": "shooter", "Sine_Flyer": "flyer"}
DEF_ARCH = [ARCH[e["archetype"]] for e in ENEMY_DEFS]
AREA_OF = {r: a["name"] for a in yaml.safe_load((ARENA / "config" / "areas.yaml").read_text())["areas"] for r in a["rooms"]}
TEMP = {w["name"]: w for w in WEAPONS["temporary_weapons"]}
TEMP_ROW = {name: i for i, name in enumerate(sorted(TEMP))}                  # temp_weapon_table row: sorted by name
SPECIAL_ORDER = [s["name"] for s in WEAPONS["special_items"]]               # the file order is the SELECT order; wpn_sel is the position plus 1
SPECIAL = {s["name"]: (i, s) for i, s in enumerate(WEAPONS["special_items"])}
ST_GROUNDED, ST_DEAD, ST_TRANSITION, ST_GRAPPLING, NONE = 0, 6, 8, 9, 255
PAD_SELECT, PAD_B, TIMED, FPS = 0x20, 0x40, 0x8000, 60
def map_objects(room):
    data = json.loads((ARENA / "maps" / f"{room}.json").read_text())
    return [o for layer in data["layers"] for o in layer.get("objects", [])]
def prop(o, name):
    return next(p["value"] for p in o.get("properties", []) if p["name"] == name)
ENEMY_PLACED = {r: [next(e for e in ENEMY_DEFS if e["name"] == o["name"]) for o in map_objects(r) if o["class"] == "Enemy"] for r in ROOMS}
PLACED_ARCH = {r: {ARCH[e["archetype"]] for e in es} for r, es in ENEMY_PLACED.items()}
_HERO_HB = next(sp for sp in yaml.safe_load((ARENA / "config" / "sprites.yaml").read_text())["sprites"] if sp["name"] == "hero")["hitbox"]
GRAPPLE_POINTS = [(o["x"] - _HERO_HB["offset_x"] - _HERO_HB["width"] // 2, o["y"] - _HERO_HB["offset_y"] - _HERO_HB["height"])      # the landings: engine fix list item 7 computes them,
                  for o in map_objects("lasso") if o["class"] == "Grapple_Point"]                                                 # the hero's hitbox centred on the point, standing on it
PICKUP_ROOM, PICKUP_AMOUNT = {}, {}
for _line in (ARENA / "pickups.txt").read_text().splitlines():            # `<room> <x> <y> temp <weapon> <amount>` or `<room> <x> <y> special <weapon>`
    _t = _line.split()
    if _t and not _t[0].startswith("#"):
        PICKUP_ROOM[_t[4]] = _t[0]
        if _t[3] == "temp":
            PICKUP_AMOUNT[_t[4]] = int(_t[5])
class Replay:
    """Field access to the replayed per-frame state: `at(n, name)` is the state after frame n (a mark written after n frames has the state of frame n; frames count from 1)."""
    def __init__(self, record):
        self.col = {n: i for i, n in enumerate(record.names)}
        self.rows = record.frames
        self.pool = [self.col[f"e{i}"] for i in range(MAX_ACTIVE)]
    def at(self, n, name):
        return self.rows[n - 1][self.col[name]]
    def life(self, n, i):                                                  # the Lifecycle_State: the upper 3 bits of enemy_state (0 free, 5 dying)
        return (self.rows[n - 1][self.pool[i]] >> 24) >> 5
    def defn(self, n, i):
        return (self.rows[n - 1][self.pool[i]] >> 20) & 15
    def live(self, n):
        return sum(1 for c in self.pool if self.rows[n - 1][c] != 0)
    def archetypes(self, n):
        return {DEF_ARCH[self.defn(n, i)] for i in range(MAX_ACTIVE) if self.life(n, i)}
    def amount(self, n, weapon):
        """What shrinks when `weapon` is used: uses or frames left (Temporary_Weapon), Item_Ammo (a Special_Item with item_ammo_max); None when it has none."""
        if weapon in TEMP:
            return self.at(n, "tmpval") & 0x7FFF if self.at(n, "tmptype") == TEMP_ROW[weapon] else None
        i, spec = SPECIAL[weapon]
        return self.at(n, f"ammo{i}") if "item_ammo_max" in spec and i < 3 else None
    def held(self, n, weapon):
        return (self.at(n, "abil") >> ABILITY_ID[SPECIAL[weapon][1]["ability"]]) & 1
def respawn_room(rp, upto):
    """The Respawn_Location Room (R13.8, tour.c, fade.c): the Starting_State Room, replaced by the destination of every Fade_Transition into another Area."""
    room = last = ROOMS.index(START["room"])
    for n in range(1, upto + 1):
        if rp.at(n, "tf") == 0 and rp.at(n, "state") != ST_TRANSITION and rp.at(n, "room") != last:
            if AREA_OF[ROOMS[rp.at(n, "room")]] != AREA_OF[ROOMS[last]]:
                room = rp.at(n, "room")
            last = rp.at(n, "room")
    return room
# ---- the rule of each mark class: rule(rp, name, n, marks) asserts on the replayed state; MARK_RULES maps the mark names to them (the table of the plan, section 18)
def rule_boot(rp, name, n, marks):
    assert (rp.at(n, "room"), rp.at(n, "hp"), rp.at(n, "sel"), rp.at(n, "tmptype")) == (ROOMS.index(START["room"]), MAX_HEALTH, 0, NONE)       # the Starting_State and the Main_Weapon
    assert [rp.at(n, f"ammo{i}") for i in range(3)] == [SPECIAL[s][1]["item_ammo_start"] for s in SPECIAL_ORDER[:2]] + [0]
def rule_room(rp, name, n, marks):
    assert rp.at(n, "room") == ROOMS.index(name[len("room_"):]) and rp.at(n, "tf") == 0 and rp.at(n, "state") != ST_TRANSITION
def rule_pickup(rp, name, n, marks):
    w = name[len("pickup_"):]
    assert ROOMS[rp.at(n, "room")] == PICKUP_ROOM[w], (name, ROOMS[rp.at(n, "room")])
    if w in TEMP:                                                          # the Temporary_Weapon is w with the amount of pickups.txt (frames for a time limit)
        spec, scale = TEMP[w], (FPS if "seconds" in TEMP[w] else 1)
        assert rp.at(n, "tmptype") == TEMP_ROW[w] and rp.at(n, "sel") == 0
        assert PICKUP_AMOUNT[w] == spec.get("uses", spec.get("seconds")) and PICKUP_AMOUNT[w] * scale <= spec["max"] * scale
        assert rp.at(n, "tmpval") == PICKUP_AMOUNT[w] * scale | (TIMED if "seconds" in spec else 0), (name, rp.at(n, "tmpval"))
    else:                                                                  # a Special_Item: its Ability bit appears on this frame and its Item_Ammo is the start value
        assert rp.held(n, w) and not rp.held(n - 1, w)
        i, spec = SPECIAL[w]
        if "item_ammo_max" in spec and i < 3:
            assert rp.at(n, f"ammo{i}") == spec["item_ammo_start"]
def rule_fire(rp, name, n, marks):
    w, a = re.fullmatch(r"fire_(\w+)_(patrol|shooter|flyer)", name).groups()
    assert a in PLACED_ARCH[ROOMS[rp.at(n, "room")]], (name, "the Room places no such Enemy")
    assert any(a in rp.archetypes(k) for k in range(max(1, n - 2), n + 1)), (name, "no Enemy of the Archetype in the pool")
    if w == START["main_weapon"]:                                          # the Main_Weapon of the Starting_State is equipped (no count)
        assert rp.at(n, "sel") == 0 and rp.at(n, "tmptype") == NONE
    elif w in TEMP:                                                        # the Temporary_Weapon is equipped; one use less, or the time limit is counting down
        assert rp.at(n, "sel") == 0 and rp.at(n, "tmptype") == TEMP_ROW[w]
        now, before = rp.amount(n, w), rp.amount(n - 1, w)
        if "seconds" in TEMP[w]:
            assert rp.at(n, "tmpval") & TIMED and now < TEMP[w]["seconds"] * FPS and now <= before, (name, now, before)
        else:
            assert now == before - 1, (name, now, before)
    else:                                                                  # a Special_Item is selected; one Item_Ammo less when it has Item_Ammo
        i, spec = SPECIAL[w]
        assert rp.at(n, "sel") == i + 1 and rp.held(n, w)
        if "item_ammo_max" in spec:
            assert rp.amount(n, w) == rp.amount(n - 1, w) - 1, (name, rp.amount(n, w), rp.amount(n - 1, w))
def rule_fire_lasso(rp, name, n, marks):                                   # the press starts the pull (GRAPPLING) with the Lasso selected
    assert rp.at(n, "state") == ST_GRAPPLING and rp.at(n, "sel") == SPECIAL["lasso"][0] + 1 and ROOMS[rp.at(n, "room")] == "lasso"
def rule_kill(rp, name, n, marks):                                         # a pool entry of the Archetype turned dying (or was freed) in the last 3 frames
    a = name[len("kill_"):]
    for k in range(max(2, n - 2), n + 1):
        for i in range(MAX_ACTIVE):
            dying = rp.life(k, i) == 5 and rp.life(k - 1, i) not in (0, 5) and DEF_ARCH[rp.defn(k, i)] == a
            freed = rp.life(k, i) == 0 and rp.life(k - 1, i) not in (0, 5) and DEF_ARCH[rp.defn(k - 1, i)] == a
            if dying or freed:
                return
    raise AssertionError(f"{name}: no pool entry of that Archetype ended in frames {n - 2} to {n}")
def rule_cap(rp, name, n, marks):                                          # the cellar places more Enemies than the cap and the pool is full: 4 = Max_Active_Enemies
    assert ROOMS[rp.at(n, "room")] == "cellar" and len(ENEMY_PLACED["cellar"]) > MAX_ACTIVE
    assert rp.live(n) == MAX_ACTIVE == 4
def rule_runout(rp, name, n, marks):                                       # use limited: the last use had 1 left, the Main_Weapon is back
    w = name[len("runout_"):]
    assert "uses" in TEMP[w] and rp.at(n, "tmptype") == NONE and rp.at(n, "sel") == 0
    k = max(j for j in range(1, n) if rp.at(j, "tmptype") == TEMP_ROW[w])
    assert rp.at(k, "tmpval") == 1 and n - k <= 3, (name, rp.at(k, "tmpval"), n - k)
def rule_expired(rp, name, n, marks):                                      # time limited: the frames ran out (1 or 0 left on the last frame) and the Main_Weapon is back
    w = name[len("expired_"):]
    assert "seconds" in TEMP[w] and rp.at(n, "tmptype") == NONE and rp.at(n, "sel") == 0
    k = max(j for j in range(1, n) if rp.at(j, "tmptype") == TEMP_ROW[w])
    assert rp.at(k, "tmpval") & TIMED and rp.at(k, "tmpval") & 0x7FFF <= 1 and n - k <= 3 and rp.at(k, "state") != ST_DEAD, (name, rp.at(k, "tmpval"), n - k)
def rule_ammo_warning(rp, name, n, marks):                                 # Item_Ammo 0; the Special_Item was selected just before; the Main_Weapon is equipped until the next SELECT
    w = "dynamite_blast" if name == "ammo_warning" else name[len("ammo_warning_"):]
    i, spec = SPECIAL[w]
    assert rp.at(n, f"ammo{i}") == 0 and rp.held(n, w) and rp.at(n, "sel") == 0
    assert any(rp.at(k, "sel") == i + 1 and rp.at(k, f"ammo{i}") == 0 for k in range(max(1, n - 6), n)), (name, "the weapon was not selected just before")
    k = n
    while k <= len(rp.rows) and not rp.at(k, "pad") & PAD_SELECT and rp.at(k, "state") != ST_DEAD:
        assert rp.at(k, "sel") == 0, (name, k)
        k += 1
def rule_select_cycle(rp, name, n, marks):                                 # from the Main_Weapon the first SELECT reaches the first held Special_Item of the weapons file
    assert rp.at(n, "sel") == next(i + 1 for i, s in enumerate(SPECIAL_ORDER) if rp.held(n, s)) and rp.at(n - 2, "sel") == 0
def rule_grapple(rp, name, n, marks):                                      # the pull ended on the landing of the Grapple_Point and the Player is GROUNDED
    k = int(name.rsplit("_", 1)[1])
    assert ROOMS[rp.at(n, "room")] == "lasso" and rp.at(n, "state") == ST_GROUNDED and rp.at(n - 1, "state") == ST_GRAPPLING
    assert (rp.at(n, "x"), rp.at(n, "y")) == GRAPPLE_POINTS[k - 1], (name, rp.at(n, "x"), rp.at(n, "y"))
def rule_death(rp, name, n, marks):
    assert rp.at(n, "state") == ST_DEAD and rp.at(n, "hp") == 0 and rp.at(n - 2, "hp") > 0
def rule_respawned(rp, name, n, marks):                                    # full Health, in the Respawn_Location Room (the last Area change before the death: lasso to armory)
    assert rp.at(n, "state") == ST_GROUNDED and rp.at(n, "tf") == 0 and rp.at(n, "hp") == MAX_HEALTH
    assert rp.at(n, "room") == respawn_room(rp, marks["death"]) == ROOMS.index("armory")
def rule_weapon_cleared(rp, name, n, marks):                               # R23.31: the Temporary_Weapon is gone, Special_Items and Item_Ammo stay
    d = marks["death"]
    assert rp.at(d, "tmptype") != NONE and rp.at(n, "tmptype") == NONE and rp.at(n, "tmpval") == 0
    for f in ("ammo0", "ammo1", "ammo2", "abil"):
        assert rp.at(n, f) == rp.at(d, f), f
def rule_none(rp, name, n, marks):
    pass
MARK_RULES = [(r"boot", rule_boot), (r"room_\w+", rule_room), (r"pickup_\w+", rule_pickup), (r"fire_lasso", rule_fire_lasso), (r"fire_\w+_(patrol|shooter|flyer)", rule_fire),
              (r"kill_(patrol|shooter|flyer)", rule_kill), (r"cap_reached", rule_cap), (r"runout_\w+", rule_runout), (r"expired_\w+", rule_expired), (r"ammo_warning(_\w+)?", rule_ammo_warning),
              (r"select_cycle", rule_select_cycle), (r"grapple_landed_\d", rule_grapple), (r"death", rule_death), (r"respawned", rule_respawned),
              (r"death_weapon_cleared", rule_weapon_cleared), (r"door_in|final", rule_none)]
def rule_for(name):
    return next(rule for pattern, rule in MARK_RULES if re.fullmatch(pattern, name))
@emulator
def test_the_state_at_every_mark_follows_the_rule_of_its_class(session):
    rp, marks = Replay(session[0]), read_marks()[1]
    for name, n in marks.items():
        rule_for(name)(rp, name, n, marks)
        assert (0 < rp.at(n, "hp") <= MAX_HEALTH) or (name == "death" and rp.at(n, "hp") == 0), name         # Health at every mark
        assert 0 <= rp.at(n, "room") < len(ROOMS)                                                          # the Room at every mark (the room_<r> marks check which)
        assert rp.live(n) <= min(len(ENEMY_PLACED[ROOMS[rp.at(n, "room")]]), MAX_ACTIVE), (name, "more Enemies than the Room places or the cap allows")
def test_the_mark_classes_cover_every_mark_and_every_weapon():
    _, marks = read_marks()
    assert all(any(re.fullmatch(p, m) for p, _ in MARK_RULES) for m in marks)
    assert all(f"pickup_{w}" in marks for w in list(TEMP) + list(SPECIAL))
    assert all(f"fire_{w}_{a}" in marks for w in FIRED for a in ARCHETYPES)
@emulator
def test_the_pool_never_holds_more_than_the_cap_and_a_room_never_more_than_it_places(session):
    rp = Replay(session[0])
    assert len(rp.pool) == MAX_ACTIVE == 4 and f"e{MAX_ACTIVE}" not in rp.col                              # the recorded columns are the whole pool
    top = max(rp.live(n) for n in range(1, len(rp.rows) + 1))
    print("most live Enemies in any frame:", top)
    assert top == MAX_ACTIVE                                                                              # the cap is reached and never passed
    for n in range(2, len(rp.rows) + 1):
        if rp.at(n, "tf") == 0 and rp.at(n - 1, "tf") == 0 and rp.at(n, "room") == rp.at(n - 1, "room") and rp.at(n, "state") != ST_TRANSITION:
            assert rp.live(n) <= min(len(ENEMY_PLACED[ROOMS[rp.at(n, "room")]]), MAX_ACTIVE), (n, ROOMS[rp.at(n, "room")], rp.live(n))
@emulator
def test_health_only_falls_until_the_respawn_which_restores_it(session):
    rp, marks = Replay(session[0]), read_marks()[1]
    frames = range(marks["boot"], len(rp.rows) + 1)                                                        # the Health is set up by the boot (frame 14)
    rises = [n for n in frames if rp.at(n, "hp") > rp.at(n - 1, "hp")]
    assert all(rp.at(n, "hp") <= MAX_HEALTH for n in frames)
    assert len(rises) == 1 and rp.at(rises[0], "hp") == MAX_HEALTH and marks["death"] < rises[0] <= marks["respawned"], rises       # no healing item in the arena
@emulator
def test_the_select_cycle_goes_main_then_the_held_special_items_in_file_order_then_main(session):
    rp = Replay(session[0])
    wraps = 0
    for n in range(2, len(rp.rows) + 1):
        old, new = rp.at(n - 1, "sel"), rp.at(n, "sel")
        if old == new:
            continue
        if rp.at(n, "pad") & PAD_SELECT and rp.at(n, "state") != ST_DEAD:
            held = [i + 1 for i, s in enumerate(SPECIAL_ORDER) if rp.held(n, s)]
            assert new == next((k for k in held if k > old), 0), (n, old, new, held)                       # the next held Special_Item, or the Main_Weapon after the last
            wraps += new == 0
        else:                                                                                              # only a Temporary_Weapon pickup or the Ammo_Warning equips the Main or Temporary_Weapon
            assert new == 0 and (rp.at(n, "tmptype") != rp.at(n - 1, "tmptype") or rp.at(n, "pad") & PAD_B), (n, old, new)
    assert wraps >= 2
# ===================================================================================================================================================== part G2: the cycles of every pass
ALLOWED_LAG_ROOMS = {"cellar"}      # decision 22, carried to 10.8: a pass in these Rooms with a live Enemy may lag (the three shooting cases). Task 10.8 empties this set.
FRAME_CYCLES, LOGIC_ROW = 29780, 23980
def slow_passes(info, marks):
    """The slow passes of the replay. `load`: outside the limit (a Room or tf_mode change in the pass, or the boot pass before the `boot` mark)."""
    rows = []
    for text in filter(None, info["slow"].split("/")):
        f, tot, logic, load, room, live, eproj, proj, swing, pad = map(int, text.split(";"))
        rows.append(dict(frame=f, tot=tot, logic=logic, load=bool(load) or f <= marks["boot"], room=ROOMS[room], live=live, eproj=eproj, proj=proj, swing=swing, pad=pad))
    return rows
def classify(r):
    """True when the lag pass r is in the allowance: the cellar with a live Enemy. The fourth case (a wisp_pair shot in range) went with wisp_pair in engine fix list item 5, the sixth (range
    with a live Enemy and a live Enemy shot) in task 10.8 part 3a."""
    if r["load"]:
        return False
    if r["room"] in ALLOWED_LAG_ROOMS and r["live"] > 0:
        return True
    return False
def test_the_allowance_classification_rejects_a_pass_outside_the_cellar():
    base = dict(frame=5008, tot=31983, logic=29793, load=False, room="cellar", live=2, eproj=1, proj=2, swing=0, pad=0)
    assert classify(base)
    assert not classify({**base, "live": 0}) and not classify({**base, "room": "tower"}) and not classify({**base, "load": True})
    rng = {**base, "frame": 4993, "tot": 32029, "room": "range", "live": 3, "eproj": 2, "proj": 0}
    assert not classify(rng)                                                                 # the sixth case (decision 31) is gone (task 10.8 part 3a)
def allowed(r):
    return classify(r)
def show(rows, title):
    print(f"{title}: {len(rows)}")
    for r in rows:
        print(f"  frame {r['frame']:6} room {r['room']:7} frame figure {r['tot']:6} logic {r['logic']:6} live Enemies {r['live']} Enemy shots {r['eproj']} Player shots {r['proj']} Swing {r['swing']} pad {r['pad']:3}")
@emulator
def test_the_lag_frames_are_printed_and_only_load_frames_and_the_allowance_lag(runs):
    """Decision 22, narrowed by decision 38 (docs/spec-proposals/combat-10-7.md): every lag frame (frame figure over 29,780) is printed with its Room. Outside the load frames, a lag frame must be
    a cellar pass with a live Enemy, at most 5 of them and none over 34,000. Decision 38 with Max_Active_Enemies capped at 4: the recording (10,453 frames, made again with a pool of 4) shows 3 such
    passes, the dearest at 33,350. Task 15 removes the allowance."""
    info, marks = runs[0].info, read_marks()[1]
    lag = [r for r in slow_passes(info, marks) if r["tot"] > FRAME_CYCLES]
    print(f"passes {info['passes']}; lag passes {len(lag)}; ROM lag_count at the end {record_from_info(info).frames[-1][-1]}")
    show([r for r in lag if r["load"]], "lag in load passes (outside the limit)")
    show([r for r in lag if allowed(r)], "lag in the allowance (cellar, live Enemies; carried to 10.8)")
    outside = [r for r in lag if not r["load"] and not allowed(r)]
    show(outside, "LAG OUTSIDE the load frames and the allowance")
    assert outside == []
    in_allowance = [r for r in lag if allowed(r)]
    assert all(r["room"] == "cellar" for r in in_allowance)
    assert len(in_allowance) <= 5 and max((r["tot"] for r in in_allowance), default=0) <= 34000      # decision 38; task 15 removes it
@emulator
def test_the_frame_cycles_stay_inside_the_frame_outside_the_allowance(runs):
    """The frame figure (NMI to frame_end, the figure of test_arena_cycles.py) of every pass outside the load passes and the allowance is at most 29,780 (engine/docs/cpu-budget.md, one frame)."""
    info, marks = runs[0].info, read_marks()[1]
    rows = [r for r in slow_passes(info, marks) if not r["load"]]
    inside = [r for r in rows if allowed(r)]
    print("allowance (cellar, live Enemies): slow passes", len(inside), "max frame figure", max((r["tot"] for r in inside), default=0), "(the 10.8 target is 29,780)")
    outside = [r for r in rows if not allowed(r)]
    print("outside the allowance: max frame figure", max((r["tot"] for r in outside), default=0),)
    assert [r for r in outside if r["tot"] > FRAME_CYCLES] == []
@emulator
def test_the_logic_row_of_the_tour_is_reported(runs):
    """engine/docs/cpu-budget.md, 'The tour, whole route': the main loop has 23,980 (29,780 less the NMI 1,900, the Sound_Engine 3,700 and the IRQs 200). That row is the tour's. The arena adds
    Enemy, combat and Weapon work and exceeds it in the cellar (the 10.8 cases) and in a few single passes elsewhere. The whole frame, NMI and audio included, is the asserted figure above;
    this test prints the passes over the row so that the 10.8 bullet has the list, and asserts only that the figures were recorded."""
    info, marks = runs[0].info, read_marks()[1]
    over = [r for r in slow_passes(info, marks) if not r["load"] and r["logic"] > LOGIC_ROW]
    print("passes with logic over", LOGIC_ROW, "outside load passes:", len(over), "| in the allowance:", sum(allowed(r) for r in over))
    show([r for r in over if not allowed(r)], "over the logic row outside the allowance")
    assert int(info["passes"]) > 10000

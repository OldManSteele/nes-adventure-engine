"""Task 11.5: the property tests for Items, Drops, flags and rewards (R42.20 to R42.22, R43.13 to R43.16, R32.5; P29 to P31; design 8).
Both ROM runs use the Boss test ROM of games/boss_probe and the helpers of test_item.py (Seq, player, parse_pool, the probe ops). Every sequence is seeded and bounded.
  * pool run (R42.20, R42.21, R42.22): two eviction segments of 120 random steps (Drop creations, Protected creations, collections, frames) and one expiry segment with Drops created at random
    times, about 640 steps. A Python model walks the records: the Sprites in use never exceed the six pool entries, every Protected_Item stays in the pool or the pending list until collected,
    each eviction removes the earliest spawn order, and a Drop leaves exactly Drop_Lifetime frames after its creation.
  * flag run (R43.13 to R43.16, R32.5, P30, P31): three random scripts of loads (a death is a Room reload without boss_new_game), fights, defeats, collections and new games, checked
    against a model of the Collected_Flags and the Defeated_Flag.
Long tests: none (about 900 steps and about 150 steps)."""
from __future__ import annotations
import random
import pytest
from harness import run_rom
import test_item as ti
from test_item import (NONE, HEART, IF_DROP, IF_PROTECTED, IF_FLAGGED, OP_NEW, OP_CREATE, OP_FRAME, OP_LOAD, OP_SPAWN, OP_DEFEAT, LIFETIME, FAR, Seq, player, lua_steps, parse_pool, POOL,
                       PF, OAM_FIRST, live, rewards_of, FLAGGED, CLIMB, START, HUB, ONE_UP)

POOL_SIZE = 6
PENDING_SIZE = 4


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return ti.Built(tmp_path_factory.mktemp("item_props"))


def run_script(built, steps, reads):
    script = lua_steps(steps, slot=reads, entries='{"_item_frame"}')
    plain = "READS = {" + ",".join(f'{{"{n}",0,{c}}}' for n, c in reads) + "}"
    assert plain in script
    script = script.replace(plain, plain[:-1] + f',{{"oam_buf",{OAM_FIRST * 4},24}}' + "}", 1)
    res = run_rom(built.rom, built.sym, script, timeout_s=300, allow_lag=True)
    assert res.ok, (res.failed, res.output[-800:])
    rec = parse_pool(res.info["records"], reads)
    assert len(rec) == len(steps)
    return rec


# ---------------------------------------------------------------------------------------------------- the pool run
ROWS = [40, 70, 100, 130, 160, 190]


def overlaps(px, py, x, y):
    """The Player_Hitbox (8 by 16 at px, py) against the Item hitbox (4 by 4 at x + 2, y + 2)."""
    return px < x + 6 and x + 2 < px + 8 and py < y + 6 and y + 2 < py + 16


def pool_script(seed):
    rng = random.Random(seed)
    s, meta, count = Seq(), [], [0]

    def new():
        s.add(None, OP_NEW, w=player(FAR) + [("ph_paused", 0, 0, 1), ("ph_health", 0, 20, 1)])
        meta.append(("new",))

    def create(kind):
        k = count[0]
        count[0] += 1
        x, y = 8 + (13 * k) % 240, rng.choice(ROWS)          # unique low byte per Item inside a segment
        s.create(None, HEART, x, y, IF_DROP if kind == "drop" else IF_PROTECTED)
        s.steps[-1].w.extend(player(FAR))
        meta.append((kind, x, y))

    def frame(at=None):
        s.add(None, OP_FRAME, w=player(*at) if at else player(FAR))
        meta.append(("frame", at))

    def collect():
        # the Player goes to the (x, y) of a random Item created in this segment (it may be gone already: then nothing is collected)
        past = [m for m in meta[seg_start[0]:] if m[0] in ("drop", "prot")]
        if past:
            _, x, y = rng.choice(past)
            frame((x - 5, y))
        else:
            frame()

    seg_start = [0]
    for _ in range(2):                                          # eviction segments
        seg_start[0] = len(meta)
        count[0] = 0
        new()
        for _ in range(120):
            act = rng.choices(["drop", "prot", "collect", "frame"], [45, 12, 8, 35])[0]
            if act == "prot" and sum(1 for m in meta[seg_start[0]:] if m[0] == "prot") >= POOL_SIZE + PENDING_SIZE - 1:
                act = "frame"
            create(act) if act in ("drop", "prot") else (collect() if act == "collect" else frame())
    seg_start[0] = len(meta)                                    # the expiry segment: Drops at random times
    count[0] = 0
    new()
    create("prot")
    for _ in range(4):
        for _ in range(rng.randrange(0, 50)):
            frame()
        create("drop")
    for n in range(LIFETIME + 30):
        if n == 200:
            collect()                                           # one random Item is collected on the way
        else:
            frame()
    return s, meta


@pytest.fixture(scope="module")
def pool_run(built):
    s, meta = pool_script(2022)
    return meta, run_script(built, s.steps, POOL)


def entries(row):
    return {i: (row["x"][i], row["item_fl"][i]) for i in range(POOL_SIZE) if row["item_id"][i] != NONE}


def pending_xs(row):
    return [row["pend_xlo"][i] for i in range(PENDING_SIZE) if row["pend_id"][i] != NONE]


def analyse(pool_run):
    """Walks the records; returns the violations by property and some counters."""
    meta, rec = pool_run
    bad = {"budget": [], "protected": [], "evict": [], "expiry": [], "model": []}
    stat = {"evictions": 0, "expiries": 0, "refused": 0, "pending": 0, "collected": 0, "retry_evictions": 0}
    created, prot, order = {}, set(), 0                          # x -> [order, frames], protected xs
    prev = None
    for n, (m, cur) in enumerate(zip(meta, rec)):
        kind = m[0]
        live_now = entries(cur)
        if kind == "new":
            if live_now or pending_xs(cur):
                bad["model"].append((n, "new left Items"))
            created, prot, order = {}, set(), 0
            prev = cur
            continue
        before = entries(prev)
        before_x = {x for x, _ in before.values()}
        evictable = {i: x for i, (x, fl) in before.items() if not fl & IF_PROTECTED}
        if kind in ("drop", "prot"):
            x = m[1]
            idx = cur["cp_r"][0]
            free = [i for i in range(POOL_SIZE) if i not in before]
            if kind == "prot":
                prot.add(x)
            if idx == NONE:
                if free or (kind == "drop" and evictable) or (kind == "prot" and evictable):
                    bad["model"].append((n, "refused with room", free, evictable))
                if kind == "drop":
                    stat["refused"] += 1
                    prot_only = all(fl & IF_PROTECTED for _, fl in before.values()) and len(before) == POOL_SIZE
                    if not prot_only:
                        bad["model"].append((n, "drop refused"))
                else:
                    stat["pending"] += 1
                    if x not in pending_xs(cur):
                        bad["protected"].append((n, "not pending", x))
                if entries(cur) != before:
                    bad["model"].append((n, "refused create changed the pool"))
            else:
                if free:
                    if idx not in free:
                        bad["model"].append((n, "took a used entry", idx))
                else:
                    stat["evictions"] += 1
                    want = min(evictable, key=lambda i: created[evictable[i]][0])
                    if idx != want:
                        bad["evict"].append((n, "evicted", idx, "earliest", want))
                    if before[want][0] in {x for x, _ in live_now.values()} and want != idx:
                        bad["evict"].append((n, "earliest still alive"))
                gone = before_x - {x for x, _ in live_now.values()}
                if len(gone) != (0 if free else 1):
                    bad["evict"].append((n, "removed", gone))
                if kind == "drop":
                    created[x] = [order, 0]
                    order += 1
        else:                                                     # a frame
            at = m[1]
            # the positions of the entries come from the previous record
            collected = {before[i][0] for i in before if at and overlaps(at[0], at[1], before[i][0], prev["y"][i])}
            expired = set()
            for i, (x, fl) in before.items():
                if x in created and not fl & IF_PROTECTED:
                    created[x][1] += 1
                    if created[x][1] == LIFETIME:
                        expired.add(x)
            now_x = {x for x, _ in live_now.values()}
            removed = before_x - now_x
            added = now_x - before_x
            stat["collected"] += len(collected)
            stat["expiries"] += len(expired - collected)
            pend_before = pending_xs(prev)
            if not collected <= removed:
                bad["model"].append((n, "collected Item stayed", collected - removed))
            if not (expired - collected) <= removed:
                bad["expiry"].append((n, "Drop outlived Drop_Lifetime", expired - collected))
            if not added <= set(pend_before):
                bad["model"].append((n, "appeared from nowhere", added))
            extra = removed - collected - expired
            if extra:
                stat["retry_evictions"] += len(extra)
                rest = sorted((created[x][0], x) for x in before_x - collected - expired if x in created and x not in prot)
                if len(extra) > len(added) or {x for _, x in rest[:len(extra)]} != extra:
                    bad["evict"].append((n, "extra removal", extra, "earliest", rest[:len(extra)]))
            prot -= collected
            for x in collected | expired | extra:
                created.pop(x, None)
        # P29: the Sprites in use, and every Protected_Item stays until collected
        if len(live_now) > POOL_SIZE or sum(1 for b in cur["oam"][0::4] if b != 0xFF) > POOL_SIZE:
            bad["budget"].append((n, len(live_now)))
        have = {x for x, fl in live_now.values() if fl & IF_PROTECTED} | set(pending_xs(cur))
        if have != prot:
            bad["protected"].append((n, "have", sorted(have), "want", sorted(prot)))
        prev = cur
    return bad, stat


def test_p29_the_sprites_in_use_never_exceed_the_pool_and_a_protected_item_stays_until_collected(pool_run):
    bad, stat = analyse(pool_run)
    assert bad["budget"] == [] and bad["protected"] == [] and bad["model"] == [], (bad["budget"][:3], bad["protected"][:3], bad["model"][:3])
    assert stat["pending"] >= 1 and stat["collected"] >= 1 and stat["refused"] >= 1, stat
    meta, rec = pool_run
    assert max(len(entries(r)) for r in rec) == POOL_SIZE                  # the pool was full at some point
    assert any(r["item_fl"][i] & IF_PROTECTED for r in rec for i in range(POOL_SIZE) if r["item_id"][i] != NONE)


def test_r42_21_every_eviction_removes_the_earliest_spawn_order(pool_run):
    bad, stat = analyse(pool_run)
    assert bad["evict"] == [], bad["evict"][:3]
    assert stat["evictions"] >= 20, stat


def test_r42_22_a_drop_leaves_exactly_drop_lifetime_frames_after_its_creation(pool_run):
    bad, stat = analyse(pool_run)
    assert bad["expiry"] == [], bad["expiry"][:3]
    assert stat["expiries"] >= 2, stat
    meta, rec = pool_run
    # the Protected_Item created first in the expiry segment is still there after Drop_Lifetime + 30 frames
    assert any(fl & IF_PROTECTED for _, fl in entries(rec[-1]).values())


def test_the_property_run_is_deterministic():
    a, _ = pool_script(2022)
    b, _ = pool_script(2022)
    assert [(x.op, x.a, x.b, x.w) for x in a.steps] == [(x.op, x.a, x.b, x.w) for x in b.steps]


# ---------------------------------------------------------------------------------------------------- the flag run
# Room 0 (START) has the Boss warden (Defeated_Flag 0, reward heart, Collected_Flag 0); Room 1 (CLIMB) has the Placed heart (96, 400, flag 1) and one_up (144, 400, flag 2); Room 2 (HUB) none.
# A death is a Room reload without boss_new_game (the probe has no Player death); a new game (op 40) clears every flag.
HEAL, MAX_HEALTH = 10, 50
SCRIPTS = [(29, 45), (31, 45), (4243, 45)]


def flag_script():
    s, checks = Seq(), []                                       # checks: (index of the last step, action, model state)
    for seed, length in SCRIPTS:
        rng = random.Random(seed)
        far = player(FAR)
        s.add(None, OP_NEW, w=far + [("ph_paused", 0, 0, 1), ("ph_health", 0, 20, 1)])
        st = dict(room=None, defeated=False, collected=set(), pos=None, health=20)
        checks.append((len(s.steps) - 1, "new", dict(st, collected=set())))
        for _ in range(length):
            act = rng.choices(["load", "reloads", "away", "climb", "defeat", "redefeat", "collect_reward", "collect_heart", "collect_oneup", "newgame"],
                              [14, 14, 8, 8, 14, 5, 12, 8, 8, 4])[0]
            if act == "load":
                s.add(None, OP_LOAD, START, 1, w=far)
                st["room"] = START
            elif act == "reloads":                              # N deaths in a row, N from 2 to 6
                for _ in range(rng.randrange(2, 7)):
                    s.add(None, OP_LOAD, START, 1, w=far)
                st["room"] = START
            elif act == "away":
                s.add(None, OP_LOAD, HUB, 1, w=far)
                st["room"] = HUB
            elif act == "climb":
                s.add(None, OP_LOAD, CLIMB, 1, w=far)
                st["room"] = CLIMB
            elif act in ("defeat", "redefeat") and st["room"] == START and (act == "defeat") != st["defeated"]:
                x = rng.randrange(40, 600)
                s.add(None, OP_SPAWN, 0, 0, w=far + [("cp_x", 0, x, 2), ("cp_y", 0, 120, 2)])
                s.add(None, OP_DEFEAT, w=[("boss_x", 0, x, 2), ("boss_y", 0, 120, 2)])
                if act == "defeat":
                    st["defeated"], st["pos"] = True, (x, 120)
            elif act == "collect_reward" and st["room"] == START and st["defeated"]:
                s.add(None, OP_FRAME, w=player(st["pos"][0] - 5, py=120))
                if 0 not in st["collected"]:
                    st["collected"].add(0)
                    st["health"] = min(MAX_HEALTH, st["health"] + HEAL)
            elif act == "collect_heart" and st["room"] == CLIMB:
                s.add(None, OP_FRAME, w=player(91, py=400))
                if 1 not in st["collected"]:
                    st["collected"].add(1)
                    st["health"] = min(MAX_HEALTH, st["health"] + HEAL)
            elif act == "collect_oneup" and st["room"] == CLIMB:
                s.add(None, OP_FRAME, w=player(139, py=400))
                st["collected"].add(2)
            elif act == "newgame":
                s.add(None, OP_NEW, w=far + [("ph_health", 0, 20, 1)])
                st = dict(room=None, defeated=False, collected=set(), pos=None, health=20)
            else:
                continue
            checks.append((len(s.steps) - 1, act, dict(st, collected=set(st["collected"]))))
    return s, checks


@pytest.fixture(scope="module")
def flag_run(built):
    s, checks = flag_script()
    return checks, run_script(built, s.steps, POOL[:-1] + PF + POOL[-1:])


def test_p30_p31_the_flags_follow_the_model_and_a_death_changes_none(flag_run):
    checks, rec = flag_run
    acts = {a for _, a, _ in checks}
    assert {"reloads", "defeat", "collect_reward", "collect_heart", "newgame", "load", "away"} <= acts, acts
    last = None
    for n, act, st in checks:
        row = rec[n]
        bits = row["collected_flags"][0]
        assert {i for i in range(3) if bits >> i & 1} == st["collected"], (n, act)             # R43.13, R43.14: a collected Item stays collected, and nothing else is set
        assert row["collected_flags"][1:] == [0] * 31, (n, act)
        assert row["defeated_flags"][0] == int(st["defeated"]), (n, act)                          # R43.16, P31: the Defeated_Flag persists through deaths and Room loads
        if act in ("load", "reloads", "away", "climb") and last is not None and last[1]["room"] is not None:
            assert (row["collected_flags"], row["defeated_flags"]) == (last[0]["collected_flags"], last[0]["defeated_flags"]), (n, act)     # a death leaves the flags unchanged
        if act != "new":
            assert row["ph_health"] == [st["health"]], (n, act)                                   # each effect was applied once
        last = (row, st)


def test_p30_the_reward_and_the_placed_items_exist_once_and_never_after_collection(flag_run):
    checks, rec = flag_run
    seen = {"reward": 0, "placed": 0}
    for n, act, st in checks:
        row = rec[n]
        got = live(row)
        reward = [e for e in got if e[3] == 0]
        placed = [e for e in got if e[3] != 0]
        want_reward = st["room"] == START and st["defeated"] and 0 not in st["collected"] and act != "collect_reward"
        assert len(reward) == int(want_reward), (n, act, got)                                      # R43.15: exactly one instance until collected, none after
        want_placed = [e for e in ((HEART, 96, 400, 1, FLAGGED), (ONE_UP, 144, 400, 2, FLAGGED)) if e[3] not in st["collected"]] if st["room"] == CLIMB else []
        assert placed == want_placed, (n, act, got)                                                # R43.16: zero instances of a collected Placed_Item
        seen["reward"] += len(reward)
        seen["placed"] += len(placed)
    assert seen["reward"] > 0 and seen["placed"] > 0


def test_r32_5_a_defeated_boss_is_never_created_again_over_random_reload_counts(flag_run):
    checks, rec = flag_run
    after_defeat = reloads = 0
    for n, act, st in checks:
        if st["room"] != START:
            continue
        boss = rec[n]["boss_state"][0]
        if st["defeated"]:
            assert boss == 0, (n, act)
            if act in ("load", "reloads"):
                after_defeat += 1
                reloads += 1
        elif act in ("load", "reloads"):
            assert boss != 0, (n, act)                                                             # the flag is clear: a death in the fight recreates the Boss
    assert after_defeat >= 4, after_defeat


def test_a_new_game_clears_the_flags_after_the_script_has_set_them(flag_run):
    checks, rec = flag_run
    cleared = [(n, st) for n, act, st in checks if act == "newgame"]
    assert cleared
    for n, st in cleared:
        assert rec[n]["collected_flags"] == [0] * 32 and rec[n]["defeated_flags"] == [0]

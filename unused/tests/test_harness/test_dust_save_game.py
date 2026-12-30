"""Task 14.2 part C2b (carried from 13A.6): the save of games/dust_and_iron in the game ROM (`nesbuild build games/dust_and_iron --game`), in the emulator. The H10 hardware item is the user's own test on the
slice ROM; these tests cover the same values (R49.21). A reset of the emulator stands for the power cycle (crt0 clears CPU RAM, the PRG-RAM stays); lua/dust_save.lua plays each run. Project copies start in
the Room under test (starting_state.yaml).
1. Room `stream`: the state is set (Abilities Dynamite, Lasso, Canteen, Lantern, Red_Key, Item_Ammo 7 of 9, maximum Health 25, the Bowie knife, two Collected_Flag bytes), the Player walks into `square`,
   whose Checkpoint is recorded when it opens (the real save request), the Save_Record is written; after a reset and CONTINUE the Ability_Mask, Item_Ammo, maximum Health, Main_Weapon, Collected_Flags, Defeated_Flags and the Respawn_Location are
   the same, the ammo maxima in the record are the weapons.yaml values, and CONTINUE starts in `square` with full Health and the starting lives.
2. Room `boss`: the Bandit Chief dies to the Player's pocketknife (the real hit path); the Defeated_Flag is saved (the defeat requests the record); after a reset and CONTINUE the Boss Room loads with no Boss, open
   seal, the flag set and the reward (health_upgrade, its Collected_Flag clear) in the Items pool; the Player collects it (maximum Health 25), the record is written again (the script sets sv_req: the Boss Room
   has no Checkpoint) and after a second reset and CONTINUE the maximum Health is 25, there is no Boss and no reward.
3. The Boss Room fight: the title card shows 120 frames with the Player still and the exits sealed; the second phase starts at 20 Health (50 percent of 40); the defeat plays sound event 7 (AEV_BOSS_DEFEAT) and
   the Boss music request returns the Area song, the seal opens, the reward is in the pool; no lag frame in the gameplay frames of the fight.
4. A walk RIGHT from the street over the Doorways street, store, stream, square: each Room change is a Transition_Scroll (about 64 frames of tf_mode 1) and no frame lags; a second walk RIGHT from `square`
   (x 200, up pressed in front of the Door) takes the town gate Door and reaches the desert (a Fade_Transition). Findings (task 14.2 part C2b, measured with test_harness/lag_dust_arrival.py): the doorway columns of `square` and `boss` were closed by adobe (fixed in
   make_dust_and_iron.py, checked for every Doorway and Door by test_dust_and_iron_passages.py); the arrival pass of a Transition_Scroll created every Item of the Room (about 1,800 + 2,550 cycles an Item), so
   `store` (3 Items) took 34,432 cycles and `square` (2 Items) 32,050: `dynamite_box` and `lasso_item` moved to `powder`. The first transition pass into `desert` took 31,585 cycles (the Engine's
   gate_room_open and the gate Sprites: 4,985 + 789 + 2,644 against 2,065 + 464 + 1,156 in a Room without a gate), so every entry to a Room with an Ability_Gate (desert, mine_tunnel) is a Door
   (Fade_Transition, a black screen, no frame limit): town_gate, mine_road, mine_door, boss_door (config/connections.yaml).
Not provable here: the battery RAM and power-off behaviour of the cartridge (the H10 hardware run on the slice ROM), and the sound heard (the harness sees the event call, not the audio).
Long tests: none (about 25 seconds: four builds, four runs)."""
from __future__ import annotations
import io
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild import save
from nesbuild.build import BuildContext, build_project, stage_load
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
LUA = (HARNESS_DIR / "lua" / "dust_save.lua").read_text()
pytestmark = pytest.mark.emulator
START = {"state": ("stream", 900, 144), "boss": ("boss", 24, 144), "walk": ("street", 24, 144), "walk_east": ("square", 200, 144), "walk_mine": ("desert", 900, 144)}
ROOMS = ["street", "store", "stream", "square", "well", "cache", "desert", "mine_entrance", "mine_tunnel", "powder", "lockbox", "boss"]
UP_DOORS = "{[3] = {202, 214}, [6] = {970, 982}, [7] = {458, 470}, [8] = {714, 726}}"      # the x range of the forward Door in square, desert, mine_entrance, mine_tunnel (Door x - 6 to x + 6)
BOSS_ROOM, SQUARE, DESERT, AEV_BOSS_DEFEAT, CARD_FRAMES, BM_BOSS, BM_AREA, TF_M_SCROLL = 11, 3, 6, 7, 120, 1, 3, 1
MAINS = [w["name"] for w in yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())["main_weapons"]]
@pytest.fixture(scope="module")
def builds(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_save")
    out = {}
    for name, (room, x, y) in START.items():
        dst = root / name / "dust_and_iron"
        shutil.copytree(PROJECT, dst)
        (dst / "config" / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {x}\nentry_y: {y}\nmax_health: 20\nmain_weapon: pocketknife\n")
        err = io.StringIO()
        assert build_project(dst, root / name / "build", game=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
        out[name] = root / name / "build" / "dust_and_iron-game"
    ctx = BuildContext(project=PROJECT.resolve(), out_dir=root / "ctx")
    stage_load(ctx)
    out["layout"] = save.layout_of(ctx.models, ctx.rooms)
    out["maxima"] = tuple(save.special_ammo_maxima(ctx.models))
    return out
def go(builds, name, mode, **extra):
    built = builds[name]
    prelude = {"MODE": f"'{mode}'", "SETTLE": 20, "SLOT_SIZE": builds["layout"].slot_size, "BOWIE_ROW": MAINS.index("bowie_knife"), "TARGET": SQUARE, "WALK_FRAMES": 6000, "WALK_DIR": 1}
    prelude.update(extra)
    script = "".join(f"{k} = {v}\n" for k, v in prelude.items()) + LUA
    result = run_rom(built / "dust_and_iron-game.nes", load_symbols(built / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=600, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
def parse(s):
    """snap(): ability_mask(2) wpn_ammo(6) max_health collected(32) defeated(4) wpn_main rs_room, hex fields separated by spaces."""
    f = s.split(" ")
    return {"abilities": bytes.fromhex(f[0]), "ammo": bytes.fromhex(f[1]), "max_health": int(f[2], 16), "collected": bytes.fromhex(f[3]), "defeated": bytes.fromhex(f[4]),
            "wpn_main": int(f[5], 16), "rs_room": int(f[6], 16)}
def record(builds, hexslot):
    got = save.read_slot(builds["layout"], bytes.fromhex(hexslot))
    assert got is not None, hexslot
    return got[1]
# ------------------------------------------------------------------------------------------------ 1. the full state
@pytest.fixture(scope="module")
def state(builds):
    return go(builds, "state", "state")
def test_continue_restores_abilities_ammo_maxima_flags_and_weapon(builds, state):
    assert state["rec0"] == "0" and state["rec1"] == "1" and state["tsel1"] == "0", state          # no record at the first title; CONTINUE is offered and selected after the reset
    pre, post = parse(state["pre"]), parse(state["cont1_snap"])
    assert pre["abilities"] == bytes([0x18, 0x1C]), pre                          # Dynamite and Lasso (byte 0), Canteen (the real pickup), Lantern and Red_Key (byte 1)
    assert pre["ammo"][0] == 7 and pre["max_health"] == 25 and pre["wpn_main"] == MAINS.index("bowie_knife"), pre
    assert builds["layout"].flag_bits == 14, builds["layout"]                       # the poked flags 0, 7, 9, 11 and 13 are Collected_Flags of real Items (a flag past flag_bits has no Item and is not saved)
    assert pre["collected"][0] == 0x81 and pre["collected"][1] == 0x2A and not any(pre["collected"][2:]), pre
    assert post == pre, (pre, post)                                              # every value is the same after the power cycle and CONTINUE
def test_the_save_record_holds_the_values_and_the_ammo_maxima(builds, state):
    rec = record(builds, state["slot"])
    assert rec.max_health == 25 and rec.ammo[0] == 7 and tuple(rec.max_ammo) == builds["maxima"], (rec, builds["maxima"])
    assert builds["maxima"][0] == 9                                              # dynamite_blast: item_ammo_max 9
    assert rec.abilities[0] == 0x18 and rec.abilities[1] == 0x1C and rec.wpn_main == MAINS.index("bowie_knife")
    assert (rec.rs_room, rec.rs_x, rec.rs_y) == (SQUARE, 192, 144), rec           # the Checkpoint of `square`, recorded when the Room opened (the save request)
    assert state["save_room"] == str(SQUARE), state
def test_continue_starts_in_the_saved_room_with_full_health_and_the_starting_lives(builds, state):
    assert state["cont1_room"] == str(SQUARE), state
    assert state["cont1_health"] == "25", state                                  # full Health: the saved maximum
    assert state["cont1_lives"] == "3", state
# ------------------------------------------------------------------------------------------------ 2 and 3. the Boss
@pytest.fixture(scope="module")
def boss(builds):
    return go(builds, "boss", "boss")
def test_the_title_card_shows_two_seconds_with_the_player_still_and_the_exits_sealed(boss):
    assert int(boss["card_tick"]) + 1 == CARD_FRAMES, boss                      # boss_timer counted 120 frames down (the last step, 1 to 0, is the frame the Boss turns active)
    assert CARD_FRAMES - 1 <= int(boss["card_view"]) <= CARD_FRAMES + 1, boss   # BS_CARD after the fade-in: the card on screen about 2 s (the 30 frames before are the fade-in of the Room load)
    assert boss["card_x_same"] == "1" and boss["sealed_card"] == "1" and boss["mu_card"] == str(BM_BOSS), boss      # the Player frozen, the exits sealed, the Boss music requested
def test_the_second_phase_starts_at_half_health(boss):
    assert int(boss["phase_f"]) > 0 and boss["phase_h"] == "20", boss             # health_threshold 20 of 40: phase 1 is first seen at Health 20 (pocketknife damage 2 from 40)
    assert boss["boss_min"] == "2", boss                                         # the last Health before the killing hit (2 - 2 = 0)
def test_the_defeat_plays_the_sound_opens_the_seal_flags_the_boss_and_spawns_the_reward(boss):
    events = [e.split(":") for e in boss["sounds"].split(",") if e]
    assert any(int(a) == AEV_BOSS_DEFEAT and int(f) >= int(boss["defeat_f"]) - 2 for f, a in events), boss["sounds"]
    assert boss["defeat_sealed"] == "0" and int(boss["defeat_flag"]) & 1 and boss["mu_req"] == str(BM_AREA), boss      # the seal opens, the Defeated_Flag, the Area song again
    assert boss["defeat_reward"] != "", boss                                     # health_upgrade is in the Items pool
    assert boss["refills"] == "0", boss                                          # the Player never fell below 8 Health (the script's refill did not run)
def test_the_fight_has_no_lag_frame(boss):
    assert boss["lag"] == "0" and boss["fight_lag"] == "0" and boss["dead"] == "0", boss
def test_the_defeat_writes_the_record_and_a_defeated_boss_stays_defeated(builds, boss):
    assert 0 <= int(boss["saved_after"]) <= 6, boss                              # the next PLAY frames write the record (R52.5)
    rec = record(builds, boss["slot"])
    assert rec.flags[builds["layout"].collected_bytes] & 1 and rec.rs_room == BOSS_ROOM and boss["rs_fight"] == f"{BOSS_ROOM}:24", (rec, boss["rs_fight"])
    assert boss["cont1_room"] == str(BOSS_ROOM) and boss["cont1_boss"] == "0" and boss["cont1_sealed"] == "0", boss      # no Boss, exits open
    assert parse(boss["cont1_snap"])["defeated"][0] & 1, boss
    assert boss["cont1_reward"] != "" and parse(boss["cont1_snap"])["max_health"] == 20, boss         # the reward is still there (its Collected_Flag is clear)
def test_the_reward_is_collected_once_and_the_boss_and_the_reward_stay_gone_after_the_next_save(builds, boss):
    assert boss["max_before"] == "20" and boss["max_after"] == "25", boss         # health_upgrade: +5 maximum Health
    assert boss["reward_after"] == "", boss
    rec = record(builds, boss["slot2"])
    assert rec.max_health == 25, rec
    assert boss["cont2_room"] == str(BOSS_ROOM) and boss["cont2_boss"] == "0" and boss["cont2_sealed"] == "0" and boss["cont2_reward"] == "", boss
    post = parse(boss["cont2_snap"])
    assert post["max_health"] == 25 and post["defeated"][0] & 1 and post["collected"] != bytes(32), post
    assert post["collected"] != parse(boss["cont1_snap"])["collected"], post       # the reward's Collected_Flag was set
    assert boss["cont2_health"] == "25", boss
# ------------------------------------------------------------------------------------------------ 4. the walk
def scroll_runs(info):
    return [tuple(int(v) for v in r.split(":")) for r in info["scroll"].split(",") if r]
@pytest.fixture(scope="module")
def walk(builds):
    return go(builds, "walk", "walk")
def test_the_walk_street_store_stream_square_uses_transition_scrolls(walk):
    info = walk
    assert [int(r.split(":")[0]) for r in info["rooms"].split(",")] == [0, 1, 2, SQUARE], info      # street, store, stream, square over the three Doorways
    runs = scroll_runs(info)
    assert len(runs) == 3 and all(m == TF_M_SCROLL and 60 <= k <= 70 for m, k in runs), info        # each a Transition_Scroll of about 64 frames, no fade
    assert info["dead"] == "0", info
def test_the_walk_street_store_stream_square_has_no_lag_frame(walk):
    info = walk
    assert info["lag"] == "0", (info.get("lagf"), info["max_pass"], info["max_pass_n"])      # 'frame:room:tf_mode:x:state' of each lag frame; the longest main-loop pass (cycles) and its frame
def test_the_walk_goes_on_from_the_square_east_into_the_desert(builds):
    info = go(builds, "walk_east", "walk", TARGET=DESERT, WALK_FRAMES=600, UP_DOORS=UP_DOORS)
    assert [int(r.split(":")[0]) for r in info["rooms"].split(",")][:2] == [SQUARE, DESERT], (info["rooms"], info["stuck"], info["stuck_x"])
    assert info["lag"] == "0", info.get("lagf")

def test_the_walk_goes_on_from_the_desert_through_the_mine_doors_to_the_boss_room(builds):
    """desert x 900 (past the gate nook, spikes at column 44 are behind it): the mine_road Door, the mine_door Door, the boss_door Door; no lag frame."""
    info = go(builds, "walk_mine", "walk", TARGET=BOSS_ROOM, WALK_FRAMES=3000, UP_DOORS=UP_DOORS)
    assert [int(r.split(":")[0]) for r in info["rooms"].split(",")] == [DESERT, 7, 8, BOSS_ROOM], (info["rooms"], info["stuck"], info["stuck_x"])
    assert info["lag"] == "0", info.get("lagf")

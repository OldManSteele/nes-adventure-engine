"""Task 13.9 part B: the full-feature recording of the presentation group (13.1 HUD, 13.3 sprites, 13.4 audio) on the boss sprite ROM (`nesbuild build games/boss_sprites --boss-sprites`; docs/spec-proposals/group-13-9.md decisions 1, 2, 4, 5).
One emulator run of 3,640 frames (test_harness/lua/group_presentation.lua), replayed twice. In one run, at the same time: the real HUD (Health bar, Weapon_Meter, icons, the Boss bar while the Boss is active), the OAM builder with the Player,
the Bosses category (the three part colossus, 12 Sprites) and the drops and Items category (4 Sprites) at their Sprite_Budget rows (22 entries), and the audio: sound events (extra life, Item collection, Ability acquisition, Boss defeat), the Boss music, both Item
jingles, the Area music again after the Boss defeat. The ROM's own Boss, HUD and music code runs; the route writes only the Item pool, the Boss's drawn definition (restored after every build), Health, the meter's uses and the Boss's last defeat frame.
Not possible in this ROM: the Enemies, Enemy projectiles, Player projectiles and effects categories have no entities here (NOTEST, oam_build.s), so "every category at its budget" means every category that this ROM fills: Player 6 of 8, Bosses 12 of 12, drops and Items 4 of 4.
Zero lag: the Room load of the boot lags by design (as in test_hud_session.py), so the run uses allow_lag=True and the test asserts what allow_lag=False asserts over the window of steady-state frames (WINDOW_START to the end, 3,600 frames):
the lag counter of the ROM does not change, and no frame's main loop plus NMI (frame_begin to frame_end) is over 29,780 cycles. The window is also proved to be busy: the HUD band, the OAM entries and the audio calls are asserted over the same frames.
Per-frame state hashes of the two replays must be equal (Definition of done 5). Long tests: none (about 1 minute for the two replays)."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from harness.statehash import compare, record_from_info
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "boss_sprites"
emulator = pytest.mark.emulator
RUN_FRAMES, WINDOW_START, DEFEAT_FRAME = 3640, 40, 3000
FRAME_PERIOD = 29780
BF_DEFEAT_ANIM, LC_DYING_STATE = 0x02, 5 << 5
HUD = yaml.safe_load((PROJECT / "config" / "hud.yaml").read_text())["elements"]
HEALTH, BOSS_BAR, METER = HUD["health_bar"], HUD["boss_health_bar"], HUD["weapon_meter"]
INV_CELLS = [(x, y) for y in (2, 3) for x in range(23, 31)]       # the key item icon cells (13A.12): this ROM has no key item
BOSS_MAX = yaml.safe_load((PROJECT / "config" / "bosses.yaml").read_text())["bosses"][0]["health"]
ITEMS = sorted(i["name"] for i in yaml.safe_load((PROJECT / "config" / "items.yaml").read_text())["items"])
AUDIO = yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())
TRACKS = [t["name"] for t in AUDIO["tracks"]]
SOUNDS = [s["name"] for s in AUDIO["sounds"]]
OAM_FULL, OAM_NO_BOSS = 22, 10          # Player 6 + Bosses 12 + Items 4; the Player and the Items when the Boss is gone
def lua(name):
    return (HARNESS_DIR / "lua" / name).read_text()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("group_presentation")
    assert build_project(PROJECT, root / "build", boss_sprites=True) == 0
    out = root / "build" / "boss_sprites-bosssprites"
    header = {m.group(1): int(m.group(2)) for m in re.finditer(r"#define (\w+) (\d+)", (out / "generated" / "audio_events.h").read_text())}
    return out / "boss_sprites-bosssprites.nes", load_symbols(out / "boss_sprites-bosssprites.lbl"), header
def play(built):
    rom, sym, _ = built
    consts = (f"RUN_FRAMES, WINDOW_START = {RUN_FRAMES}, {WINDOW_START}\nGEM, HEART, LIFE, RELIC = {ITEMS.index('gem')}, {ITEMS.index('heart')}, {ITEMS.index('life')}, {ITEMS.index('relic')}\n"
              f"BF_DEFEAT_ANIM, LC_DYING_STATE = {BF_DEFEAT_ANIM}, {LC_DYING_STATE}\n")
    result = run_rom(rom, sym, consts + lua("group_presentation.lua"), timeout_s=500, allow_lag=True)     # the boot's Room load lags by design; the window is checked below
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
class Run:
    def __init__(self, result):
        self.result = result
        self.info = result.info
        self.record = record_from_info(result.info)
        self.rows = [dict(zip(self.record.names, r)) for r in self.record.frames]
        self.tiles, current = [], None
        for f in range(1, len(self.rows) + 1):
            if f"ht{f}" in self.info:
                current = [int(self.info[f"ht{f}"][i:i + 2], 16) for i in range(0, 256, 2)]
            self.tiles.append(current)
        self.audio = [tuple(e.split(":")) for e in self.info["audio"].split(";") if e]
    def at(self, f):
        return self.rows[f - 1]
    def window(self):
        return range(WINDOW_START, len(self.rows) + 1)
    def tile(self, f, x, y):
        return self.tiles[f - 1][y * 32 + x]
    def calls(self, kind, lo=0, hi=10 ** 9):
        return [int(a) for k, f, a in self.audio if k == kind and lo <= int(f) <= hi]
@pytest.fixture(scope="module")
def runs(built):
    return Run(play(built)), Run(play(built))
@emulator
def test_the_run_has_the_frames_and_two_replays_have_equal_per_frame_state_hashes(runs):
    a, b = runs
    assert len(a.rows) == len(b.rows) == RUN_FRAMES
    assert compare(a.record, b.record) is None
    assert a.record.final_hash == b.record.final_hash
    print("frames", len(a.rows), "final hash", f"{a.record.final_hash:08X}")
@emulator
def test_no_frame_of_the_window_lags_or_runs_over_the_frame_period(runs):
    for a in runs:
        first = [f for f in range(2, len(a.rows) + 1) if a.at(f)["lag"] != a.at(f - 1)["lag"]]
        loads = [f for f in first if f < WINDOW_START]
        window = a.window()
        cycles = max((a.at(f)["cycles"], f) for f in window)
        nmi = max((a.at(f)["nmicycles"], f) for f in window)
        cost = {k: a.info[f"cost_max_{k}"] for k in ("oam", "hud", "snd")}
        print(f"lag frames {first} (loads before frame {WINDOW_START}: {loads}); window {window.start}..{window.stop - 1}: max frame cycles (main loop plus NMI) {cycles[0]} at frame {cycles[1]} of {FRAME_PERIOD}, max NMI {nmi[0]} at frame {nmi[1]}; "
              f"max cost, cycles@frame (oam_build, hud_update, music tick in the NMI): {cost}; calls {[a.info[f'cost_n_{k}'] for k in ('oam', 'hud', 'snd')]}")
        assert a.at(RUN_FRAMES)["lag"] == a.at(WINDOW_START - 1)["lag"], f"lag frames in the window: {[f for f in first if f >= WINDOW_START]}"      # allow_lag=False: no lag frame
        assert not [f for f in first if f >= WINDOW_START]
        assert cycles[0] <= FRAME_PERIOD, cycles                                                                                                    # allow_lag=False: no frame over the NMI interval
@emulator
def test_the_hud_band_is_drawn_and_shows_the_state_of_the_window(runs):
    a = runs[0]
    window = a.window()
    assert len({tuple(a.tiles[f - 1]) for f in window}) >= 8, "the band changes during the window (Health, meter, icons, Boss bar, messages)"
    def full(value, maximum, bar):
        return [bar["tile"] if i * maximum < value * bar["width"] else bar["tile"] + 1 for i in range(bar["width"])]
    checked_health = checked_boss = 0
    for f in window:
        r = a.at(f)
        if f < WINDOW_START + 30 or any(a.at(g)["health"] != r["health"] or a.at(g)["maxhp"] != r["maxhp"] for g in range(f - 30, f + 1)):
            pass
        else:
            assert [a.tile(f, HEALTH["x"] + i, HEALTH["y"]) for i in range(HEALTH["width"])] == full(r["health"], r["maxhp"], HEALTH), (f, r["health"])
            checked_health += 1
        if f >= WINDOW_START + 30 and r["bstate"] != 0 and all(a.at(g)["bhealth"] == r["bhealth"] and a.at(g)["bstate"] != 0 for g in range(f - 30, f + 1)):
            assert [a.tile(f, BOSS_BAR["x"] + i, BOSS_BAR["y"]) for i in range(BOSS_BAR["width"])] == full(r["bhealth"], BOSS_MAX, BOSS_BAR), (f, r["bhealth"])
            checked_boss += 1
    assert checked_health > 1500 and checked_boss > 1500, (checked_health, checked_boss)
    after = DEFEAT_FRAME + 120
    assert a.at(after)["bstate"] == 0 and all(a.tile(after, BOSS_BAR["x"] + i, BOSS_BAR["y"]) != BOSS_BAR["tile"] for i in range(BOSS_BAR["width"]))        # the Boss bar is gone with the Boss
    meter = [a.tile(1000, METER["x"] + i, METER["y"]) for i in range(METER["width"])]
    assert len(set(meter)) > 1 or meter[0] != 0, meter                                                                                                     # the Weapon_Meter shows a number
    assert a.at(1700)["mask0"] | a.at(1700)["mask1"] << 8 != a.at(2000)["mask0"] | a.at(2000)["mask1"] << 8                                                 # the relic granted Boots
    assert [a.tile(2000, x, y) for x, y in INV_CELLS] == [a.tile(1700, x, y) for x, y in INV_CELLS]                                                          # Boots is not a key item: no icon is drawn (13A.12)
@emulator
def test_the_oam_holds_the_player_the_boss_and_the_items_at_their_budgets_on_every_frame(runs):
    a = runs[0]
    full = hidden_player = 0
    for f in a.window():
        r = a.at(f)
        if r["tf"] != 0 or r["room"] != a.at(WINDOW_START)["room"]:
            continue
        if r["inv"] != 0:
            hidden_player += 1                                      # the Player blinks while invincible (R19.2): fewer entries on purpose
            continue
        want = OAM_FULL if r["bstate"] != 0 else OAM_NO_BOSS
        assert r["oam_n"] == want, (f, r["oam_n"], want, r["bstate"])
        full += r["oam_n"] == OAM_FULL
    print("frames at 22 entries:", full, "frames with the Player blinking:", hidden_player)
    assert full >= 2000
@emulator
def test_the_audio_events_the_music_and_the_jingles_happen_in_the_window(runs, built):
    a = runs[0]
    h = built[2]
    song = lambda name: h["AUDIO_SONG_" + name.upper()]       # noqa: E731
    effect = lambda name: SOUNDS.index(name)                  # noqa: E731
    events = a.calls("ev", WINDOW_START)
    plays = a.calls("sfx", WINDOW_START)
    music = a.calls("mu", WINDOW_START)
    for name in ("extra_life", "item_collect", "ability_acquired", "boss_defeat"):
        assert h["AEV_" + name.upper()] in events, name
    for sound in ("extra_life", "item", "ability", "boss_defeat"):
        assert effect(sound) in plays, sound
    assert song("item_jingle") in music and song("ability_jingle") in music                                                              # both Item jingles
    assert song("theme") in a.calls("mu", DEFEAT_FRAME)                                                                                  # the Area music again after the Boss defeat
    assert song("boss_theme") in a.calls("mu")                                                                                           # the Boss music (played at the Room load, before the window)
    ticks = [(a.at(f)["ticks"] - a.at(f - 1)["ticks"]) & 0xFFFF for f in a.window()]
    assert sum(1 for t in ticks if t == 1) >= len(ticks) - 4, "the Sound_Engine ticks once a frame through the window"
    print("audio calls in the window: events", len(events), "effects", len(plays), "songs", len(music))

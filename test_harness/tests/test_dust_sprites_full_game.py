"""Task 15 part C2 (carried from 13.9): the recording of the slice game ROM (`nesbuild build games/dust_and_iron --game`) with the HUD, the Boss and the Boss music, and every Sprite category at the most that the
content of the slice puts in one frame. test_group_presentation.py is the model (the same per-frame records, the same two replays, the same zero-lag rule). One emulator run of 2,400 active frames
(test_harness/lua/dust_sprites_full.lua) in the Boss Room: the ROM's own HUD (Health bar, Weapon_Meter, Boss bar), Boss (title card, Phase_Runner, his bullets), Boss music, Player, rapid_fire shots, the Dynamite and its explosion. The route
writes Health, the Boss's Health (kept at 40), the rapid_fire uses, the Dynamite's ammo and 4 Items in the Item pool (out of reach); the rest is the ROM's.
Rows (config/physics.yaml sprite_budget: Player 8, Player projectiles 8, Bosses 12, Enemies 20, Enemy projectiles 8, drops and Items 4, effects 4 = 64) and what the content reaches in one frame: Player 8 of 8 (hero 2 x 4 Tiles);
Player projectiles 4 of 8 (PLAYER_SLOTS 4: 3 rapid_fire shots and the Dynamite stick, 1 Sprite each); Bosses 9 of 12 (the chief is 3 x 3 Tiles); Enemy projectiles 1 to 3 of 8 (the Boss's bullets, 4 slots); Items 4 of 4; effects 4 of 4
(the explosion's 8 Sprites, 4 drawn); Enemies 0 of 20 (the Boss Room has no Enemy; a forced Enemy makes the frame lag, see docs/spec-proposals/group-15.md heading C). Every frame's OAM entries equal the model
Player 8 + Player projectiles + Boss 9 + Enemy projectiles + Items + explosion (frames with the Player not invincible; the Player blinks while invincible, R19.2).
Zero lag: the boot's Room load lags by design, so the run uses allow_lag=True and the test asserts what allow_lag=False asserts from the Boss's first active frame: lag_count does not change and no frame's main loop plus NMI is over 29,780 cycles; the worst
frame is printed. Per-frame state hashes of the two replays are equal (Definition of done 5). Long tests: none (about 1 minute for the build and the two replays)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from harness.statehash import compare, record_from_info
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
pytestmark = pytest.mark.emulator
RUN_FRAMES, FRAME_PERIOD = 2400, 29780
TMP_ROW, HEART = 2, 0           # the Temporary_Weapon rapid_fire (sorted names: armor_piercing_ammo, buckshot, rapid_fire) and the Item heart (items.yaml first row), as the sorted indexes of the Build_Tool
PLAYER, BOSS_SPRITES = 8, 9
HUD = yaml.safe_load((PROJECT / "config" / "hud.yaml").read_text())["elements"]
BOSS_BAR = HUD["boss_health_bar"]
TRACKS = [t["name"] for t in yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())["tracks"]]
@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_sprites_full")
    dst = root / "dust_and_iron"
    shutil.copytree(PROJECT, dst)
    (dst / "config" / "starting_state.yaml").write_text("room: boss\nentry_x: 24\nentry_y: 144\nmax_health: 20\nmain_weapon: pocketknife\n")
    assert build_project(dst, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    pre = f"WITH_BOSS = true\nN_ENEMY = 0\nDEF_OUTLAW = 1\nTMP_ROW = {TMP_ROW}\nHEART = {HEART}\nRUN_FRAMES = {RUN_FRAMES}\n"
    results = []
    for _ in range(2):
        res = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), pre + (HARNESS_DIR / "lua" / "dust_sprites_full.lua").read_text(), save_ram=bytes(8192), timeout_s=290, allow_lag=True)
        assert res.exit_code == 0 and not res.failed, (res.failed, res.output[-1500:])
        results.append(res)
    return [Run(r) for r in results]
class Run:
    def __init__(self, result):
        self.info = result.info
        self.record = record_from_info(result.info)
        self.rows = [dict(zip(self.record.names, r)) for r in self.record.frames]
        self.active = int(self.info["active_frame"])
        self.songs = [tuple(int(v) for v in s.split(":")) for s in self.info["songs"].split(";") if s]
        self.band, cur = [], None
        for f in range(1, len(self.rows) + 1):
            if f"ht{f}" in self.info:
                cur = [int(self.info[f"ht{f}"][i:i + 2], 16) for i in range(0, 256, 2)]
            self.band.append(cur)
    def window(self):
        return range(self.active + 70, len(self.rows) + 1)       # 70 frames after the first active frame: the Items are in the pool (60) and have been drawn
def test_two_replays_have_equal_per_frame_state_hashes(runs):
    a, b = runs
    assert len(a.rows) == len(b.rows) > a.active + RUN_FRAMES - 5
    assert compare(a.record, b.record) is None
    assert a.record.final_hash == b.record.final_hash
    print("frames", len(a.rows), "final hash", f"{a.record.final_hash:08X}")
def test_no_frame_lags_or_runs_over_the_frame_period_from_the_boss_start(runs):
    for a in runs:
        rows = a.rows
        first = [f for f in range(a.active, len(rows) + 1) if rows[f - 1]["lag"] != rows[f - 2]["lag"]]
        worst = max((rows[f - 1]["cycles"], f) for f in range(a.active, len(rows) + 1))
        nmi = max((rows[f - 1]["nmicycles"], f) for f in range(a.active, len(rows) + 1))
        print(f"lag frames from the Boss's first active frame ({a.active}): {first}; worst frame (main loop plus NMI) {worst[0]} at frame {worst[1]} of {FRAME_PERIOD}; worst NMI {nmi[0]}")
        assert not first, first
        assert worst[0] <= FRAME_PERIOD, worst
def test_the_hud_the_boss_and_the_boss_music_run_throughout(runs):
    for a in runs:
        rows = a.rows
        assert all((rows[f - 1]["bstate"] >> 5) == 2 and rows[f - 1]["bhealth"] >= 36 for f in a.window()), "the Boss is active (the route keeps his Health at 40; the shots take a few points between two writes)"
        assert TRACKS.index("boss") in [s for _f, s in a.songs], (a.songs, TRACKS)            # the Boss music started (the Room load; the card)
        ticks = [(rows[f - 1]["ticks"] - rows[f - 2]["ticks"]) & 0xFFFF for f in a.window()]
        assert sum(1 for t in ticks if t == 1) >= len(ticks) - 4, "the Sound_Engine ticks once a frame through the window"
        full = [BOSS_BAR["tile"]] * (BOSS_BAR["width"] - 2)               # the bar of a Boss at 36 to 40 of 40: at least its first 8 segments are full
        shown = [f for f in a.window() if [a.band[f - 1][BOSS_BAR["y"] * 32 + BOSS_BAR["x"] + i] for i in range(BOSS_BAR["width"] - 2)] == full]
        assert len(shown) > 0.9 * len(a.window()), len(shown)                                 # the Boss bar of a full Boss, drawn by the HUD
        assert len({tuple(a.band[f - 1]) for f in a.window()}) >= 3, "the band changes (the Weapon_Meter's uses, the Health bar)"
def test_every_category_the_content_fills_reaches_its_most_in_the_window(runs):
    a = runs[0]
    most = {k: max(a.rows[f - 1][k] for f in a.window()) for k in ("n_pshot", "n_eshot", "n_item", "n_fx", "n_enemy")}
    print("most in one frame:", most, "most OAM entries:", max(a.rows[f - 1]["oam_n"] for f in a.window()), "of 64")
    assert most["n_pshot"] == 4 and most["n_item"] == 4 and most["n_fx"] == 4 and most["n_eshot"] >= 1 and most["n_enemy"] == 0, most      # 3 rapid_fire shots and the stick; the Items and the explosion at their rows of 4
    assert max(a.rows[f - 1]["oam_n"] for f in a.window()) >= 29            # 29 of 64 entries in the busiest frame (every replay is the same)
    full = [f for f in a.window() if a.rows[f - 1]["n_pshot"] == 4 and a.rows[f - 1]["n_fx"] == 4 and a.rows[f - 1]["inv"] == 0]
    print("frames with 4 Player projectiles and the 4 explosion Sprites and the Player not invincible:", len(full))
def test_the_oam_entries_equal_the_sum_of_the_categories_on_every_frame(runs):
    for a in runs:
        checked = 0
        for f in a.window():
            r = a.rows[f - 1]
            if r["tf"] != 0 or r["inv"] != 0:
                continue                                                  # the Player blinks while invincible (R19.2): fewer entries on purpose
            want = PLAYER + r["n_pshot"] + BOSS_SPRITES + r["n_eshot"] + r["n_item"] + r["n_fx"]
            assert r["oam_n"] == want, (f, r)
            checked += 1
        assert checked >= 300, checked

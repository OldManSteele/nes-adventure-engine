"""Task 29.5: a Message_Screen holds the Tile animation frame on the mage ROM (R10.29; the test retired with games/message_demo, unused/tests/test_harness/test_tile_animation_message_screen.py).
`nesbuild build <copy of games/mage> --game`; lua/mage_tile_animation_message_screen.lua. The copy starts in Room cave (Area Fire: tile_animation of 2 frames after the tileset, so 3 frames, frame_time 12) and walks east into Room boss_fire.
The Message_Screen is the Boss title card of the pyromancer (ph_state PH_ST_FROZEN). The test checks, from the frame of the Direct_Load on:
  - the frames of the card (a run of PH_ST_FROZEN) have one area_r1, anim_timer, R1 register (as the PPU sees it at irq_window_end) and anim_tick call count, equal to the values before the card;
  - the animation position (frame * frame_time + frame_time - anim_timer) equals the number of anim_tick calls modulo 3 * 12 (plus the position of the first frame) on every frame, so the animation goes on after the card from the frame and timer it held;
  - the animation steps after the card, and the PPU reads each frame's own Tiles (the pattern bytes at $0800 to $0FFF equal the PNG data of the frame).
Long tests: none (about 1 minute)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import mage_copy
from test_tile_animation_rom import area_frames, chr_rows
HARNESS_DIR = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.emulator
FROZEN = 7
@pytest.fixture(scope="module")
def message_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_anim_message")
    project = root / "mage"
    shutil.copytree(mage_copy.MAGE, project)
    mage_copy.start_in(project, "cave", 700, 136)
    assert build_project(project, root / "build", game=True) == 0
    out = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_tile_animation_message_screen.lua").read_text()
    result = run_rom(out / "mage-game.nes", load_symbols(out / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    assert int(result.info["boss_room"]) == 7 and int(result.info["card_over"]) == 2, result.info
    keys = ("state", "r1", "timer", "reg", "ticks")
    rows = [dict(zip(keys, map(int, r.split(":")))) for r in result.info["rows"].split(";")]
    pats = []
    for item in result.info["pats"].split(";"):
        f, r1, data = item.split(",")
        pats.append((int(f), int(r1), bytes.fromhex(data)))
    return dict(rows=rows, pats=pats, chr=chr_rows(out), game=project)
def windows_of(rows):
    """(first, after-last) index of each run of frozen frames (the Message_Screens)."""
    out, start = [], None
    for i, r in enumerate(rows + [{"state": 0}]):
        if r["state"] == FROZEN and start is None:
            start = i
        elif r["state"] != FROZEN and start is not None:
            out.append((start, i))
            start = None
    return out
def test_a_message_screen_holds_the_animation_frame_and_its_timer_and_the_animation_goes_on_after_it(message_run):
    rows = message_run["rows"]
    fire = 1                                                               # Area Fire is the second Area of areas.yaml
    r0, _, count, frame_time = message_run["chr"][fire]
    assert (count, frame_time) == (3, 12)
    wins = windows_of(rows)
    assert len(wins) == 1, wins                                            # the Boss title card
    a, b = wins[0]
    loaded = next(i for i, r in enumerate(rows) if r["r1"] and i >= 0 and r["r1"] >= r0 + 2)
    assert loaded <= a + 1
    def position(r):
        assert r["r1"] >= r0 + 2 and (r["r1"] - r0) % 2 == 0 and 1 <= r["timer"] <= frame_time, r
        return ((r["r1"] - r0 - 2) // 2) * frame_time + frame_time - r["timer"]
    held = rows[a:b]
    assert b - a >= 20, (a, b)
    assert len({(r["r1"], r["timer"], r["reg"], r["ticks"]) for r in held[1:]}) == 1, (a, b)       # the first frame of the card can lack the R1 sample
    assert (held[1]["r1"], held[1]["timer"], held[1]["ticks"]) == (rows[a - 1]["r1"], rows[a - 1]["timer"], rows[a - 1]["ticks"]) or a == loaded
    offset = position(rows[loaded]) - rows[loaded]["ticks"]                # the Direct_Load frame is already one pass into the animation
    for i in range(loaded, len(rows)):
        assert (position(rows[i]) - rows[i]["ticks"] - offset) % (count * frame_time) == 0, (i, rows[i])
    after = rows[b:]
    assert len({r["r1"] for r in after}) >= 2 and rows[-1]["ticks"] > rows[a]["ticks"] + frame_time       # the animation steps after the card
    k_of = {r0 + 2 + 2 * k: k for k in range(count)}
    frames = area_frames(message_run["game"], "Fire")
    assert len(set(frames)) == count
    seen = set()
    for f, r1, data in message_run["pats"]:
        if f > loaded and r1 in k_of:
            assert data == frames[k_of[r1]], (f, r1)
            seen.add(k_of[r1])
    assert len(seen) >= 2

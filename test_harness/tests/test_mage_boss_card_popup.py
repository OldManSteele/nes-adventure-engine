"""The Boss title card of the mage game ROM as a Message_Popup (engine/src/popup.c popup_card; R32.5, R22.8, R39.4, R45.25). Mage version of test_boss_card_popup.py (which stays as it is).
The ROM is `nesbuild build <copy of games/mage whose New Game starts in Room boss_fire> --game` (mage_copy.start_in); the card of the pyromancer (msg.pyromancer, THE PYROMANCER, 90 frames, Phase_Runner) is read as it is.
One emulator run (lua/mage_mage_boss_card_popup.lua): title, START, the fade-in, then the card. The mage has the same 48-pixel HUD_Band as the old game (scanlines 0 to 47), so popup_model.py and the band checks apply unchanged;
what differs is the sprite layout: the OAM ranges of the Player and the Boss are the ones read from the real mage ROM (PLAYER_OAM, BOSS_OAM below).
Checks (the same as the old test): the Room is visible around the box and the Player and the Boss are in the OAM; the box cells hold the card text, the border and the model of popup_model.py; the HUD band is the same during
the card and after; the Player is frozen and the Boss does not move or act while the card shows, the encounter starts on the frame the timer runs out; the picture and the nametables after the card equal the ones before;
no lag frame; a card text line of 27 Tiles stops the build with the exact Config_Error.
Dropped checks: none.
Long tests: none (one build and one run of about 20 seconds)."""
from __future__ import annotations
import io
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from harness.limits import NMI_INTERVAL_CYCLES
from harness.popup_model import render, rom_chr
from nesbuild.build import build_project
from nesbuild.charmap import charmap_of, text_to_tiles
import mage_copy
import test_message_popup as tmp
from test_game_rom import FROZEN
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = mage_copy.MAGE
emulator = pytest.mark.emulator
BS_CARD = 2
ST_SPAWNING, ST_ACTIVE = 32, 64                                    # boss_state: LC_SPAWNING / LC_ACTIVE shifted by LC_SHIFT (boss.c), as the series shows them
DURING_TIMER, AFTER_WAIT = 60, 6                                   # the "during" snapshot is the first hold frame with boss_timer <= 60
CARD_TEXT = "THE PYROMANCER"
CARD_FRAMES = 90
PLAYER_OAM, BOSS_OAM = range(0, 8), range(8, 16)                  # read from the mage ROM: the fire_wizard is 2 by 4 Tiles (8 Sprites, entries 0 to 7) and the pyromancer 2 by 4 Tiles (entries 8 to 15)
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_boss_card_popup")
    dst = root / "mage"
    shutil.copytree(PROJECT, dst)
    mage_copy.start_in(dst, "boss_fire", 24, 136)
    assert "title_card_frames: 90" in (dst / "config" / "bosses.yaml").read_text()
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    out = root / "build" / "mage-game"
    rom = out / "mage-game.nes"
    prelude = f"local DURING_TIMER, AFTER_WAIT = {DURING_TIMER}, {AFTER_WAIT}\n"
    result = run_rom(rom, load_symbols(out / "mage-game.lbl"), prelude + (HARNESS_DIR / "lua" / "mage_boss_card_popup.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result, rom
def shots(run):
    result, rom = run
    return tmp.Shot(result, "before"), tmp.Shot(result, "during"), tmp.Shot(result, "after"), rom
def rows(result):
    keys = ("f", "timer", "seen", "state", "st", "px", "py", "bx", "by", "lag", "pp", "hp", "bhp", "reserve", "oam")
    return [dict(zip(keys, r.split(":"))) for r in result.info["s"].split(";")]
def entries(oam, which):
    return [(oam[4 * i], oam[4 * i + 3]) for i in which]
def visible(oam, which):
    return all(oam[4 * i] < 0xEF for i in which)
def card_lines():
    text = yaml.safe_load((PROJECT / "config" / "text.yaml").read_text())
    return [text_to_tiles(CARD_TEXT, "strings.msg.pyromancer", "text.yaml", charmap_of({"text.yaml": text}))]
def card_rows(result):
    """The rows from the first popup frame to the frame the timer runs out (BS_CARD clear)."""
    fr = rows(result)
    first = int(result.info["first_card_frame"])
    return [r for r in fr if first <= int(r["f"]) and int(r["seen"]) & BS_CARD]
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@emulator
def test_the_room_is_visible_around_the_box_and_the_player_and_the_boss_are_in_the_oam(run):
    before, during, after, rom = shots(run)
    top, bottom = tmp.band_of(during.vars)
    assert 48 < top and bottom < 240 and bottom - top == 4 * 8, (top, bottom)                    # a one line card: a band of 4 whole Tile rows
    assert (before.vars["camera_x"], before.vars["camera_y"], before.vars["camera_nt"]) == (during.vars["camera_x"], during.vars["camera_y"], during.vars["camera_nt"])
    assert during.vars["rl_type"] == 0 and during.vars["vert"] == 0, during.vars                  # the Boss Room is one screen wide (rl_type 0): the popup treats it as a Horizontal Room
    bad = [(x, y) for y in range(48, 240) if not top <= y < bottom for x in range(256) if (x, y) not in during.mask and (x, y) not in after.mask and before.png[y][x] != during.png[y][x]]
    assert not bad, (len(bad), bad[:8])
    assert any(before.png[y][x] != during.png[y][x] for y in range(top, bottom) for x in range(256))      # the box is there
    # the Sprites: the Player (6 entries) and the Boss (6 entries) are in the OAM during the card
    assert visible(during.oam, PLAYER_OAM) and visible(during.oam, BOSS_OAM), entries(during.oam, range(16))
    assert entries(during.oam, PLAYER_OAM) == entries(after.oam, PLAYER_OAM)                     # the Player did not move
    fr = rows(run[0])
    card_x, card_y = (next(r for r in card_rows(run[0]))[k] for k in ("bx", "by"))
    after_row = next(r for r in fr if int(r["f"]) == int(run[0].info["after_frame"]))               # the row of the frame of the "after" snapshot (the first frame from AFTER_WAIT on with the Tile_Animation step of "before")
    dx = int(after_row["bx"]) - int(card_x)                                                      # the Boss walks on after the card: the same Sprites, moved by what boss_x changed
    assert int(after_row["by"]) == int(card_y)
    assert [(y, x - dx) for y, x in entries(after.oam, BOSS_OAM)] == entries(during.oam, BOSS_OAM)
    assert [i for i in range(16, 64) if during.oam[4 * i] < 0xEF] == [i for i in range(16, 64) if after.oam[4 * i] < 0xEF]
@emulator
def test_the_text_tiles_and_the_picture_match_the_model(run):
    before, during, after, rom = shots(run)
    v = during.vars
    assert v["lines"] == 1 and v["state"] == 2, v                                               # one line, the HOLD state
    want = tmp.expected_cells(v, card_lines())
    want.update({o + 0x800: t for o, t in list(want.items())})                                  # the mirrors of the dump (a Horizontal Room)
    assert [(hex(o), during.nt[o], t) for o, t in want.items() if during.nt[o] != t][:6] == []
    assert [o for o in range(4096) if during.nt[o] != before.nt[o] and o not in want and not (o < 0xC0 or 0x400 <= o < 0x4C0)] == []
    model = render(during.nt, during.pal, (v["camera_x"], v["camera_y"], v["camera_nt"]), bool(v["vert"]), rom_chr(rom), v["r0"], v["r1"], band=tmp.band_of(v))
    colours: dict = {}
    bad = [(x, y) for y in range(240) for x in range(256) if (x, y) not in during.mask and colours.setdefault(model[y][x], during.png[y][x]) != during.png[y][x]]
    assert not bad, (len(bad), bad[:8])
@emulator
def test_the_hud_band_is_the_same_during_the_card_and_after(run):
    before, during, after, _ = shots(run)
    bad = [(x, y) for y in range(48) for x in range(256) if (x, y) not in during.mask and (x, y) not in after.mask and during.png[y][x] != after.png[y][x]]
    assert not bad, bad[:8]
    bad = [(x, y) for y in range(48) for x in range(256) if (x, y) not in during.mask and before.png[y][x] != during.png[y][x]]
    assert not bad, bad[:8]
@emulator
def test_the_player_is_frozen_the_boss_waits_and_the_encounter_starts_when_the_timer_runs_out(run):
    result, _ = run
    fr = rows(result)
    card = card_rows(result)
    assert len(card) >= CARD_FRAMES - 1, len(card)                                                          # the 90 frames of the card
    assert all(int(r["st"]) == FROZEN for r in card), [r["f"] for r in card if int(r["st"]) != FROZEN][:5]
    for key in ("px", "py", "bx", "by", "hp", "bhp", "reserve", "state"):
        assert len({r[key] for r in card[:-1]}) == 1, key                                       # nothing of the Player or the Boss changes while the timer counts (the last card row is the frame the timer runs out)
    assert card[0]["state"] == str(ST_SPAWNING)
    timers = [int(r["timer"]) for r in card]
    assert timers == sorted(timers, reverse=True) and timers[-1] == 1, timers[:3] + timers[-3:]
    start = fr[fr.index(card[-1]) + 1]                                                          # the frame the timer has run out
    assert (int(start["timer"]), int(start["seen"]) & BS_CARD, int(start["state"])) == (0, 0, ST_ACTIVE), start
    assert int(card[-1]["state"]) == ST_SPAWNING and int(card[-1]["timer"]) == 1
    free = next(r for r in fr[fr.index(start):] if int(r["pp"]) == 0)                           # the Room is restored, then the Player is free
    assert int(free["st"]) != FROZEN and all(int(r["st"]) == FROZEN for r in fr[fr.index(start):fr.index(free)])
    assert free["px"] == card[0]["px"] and int(free["f"]) == int(card[-1]["f"]) + 21
@emulator
def test_the_room_picture_after_the_card_equals_the_picture_before(run):
    before, during, after, rom = shots(run)
    assert after.vars["state"] == 0 and after.vars["run"] == 0
    assert (before.vars["camera_x"], before.vars["camera_y"], before.vars["camera_nt"]) == (after.vars["camera_x"], after.vars["camera_y"], after.vars["camera_nt"])
    walk = {(o[4 * i + 3] + dx, o[4 * i] + dy) for o in (after.oam,) for i in BOSS_OAM if o[4 * i] < 0xEF for dx in range(-2, 10) for dy in range(1, 9)}   # the pyromancer walks on after the card: the screenshot is one frame older than the OAM read, so its Sprites sit up to 2 pixels aside
    bad = [(x, y) for y in range(48, 240) for x in range(256) if (x, y) not in before.mask and (x, y) not in after.mask and (x, y) not in walk and before.png[y][x] != after.png[y][x]]
    assert not bad, (len(bad), bad[:8])
    changed = [o for o in range(0xC0, 4096) if not (0x400 <= o < 0x4C0) and before.nt[o] and after.nt[o] != before.nt[o]]
    # Decision 9 of 15A.2 left the 33rd box cell and the 9th Attribute_Table byte of each band past the right edge of a one-screen Room, in the other nametable; a later Horizontal Room showed them in
    # palette 3 during its black load (task 29.3, the mage studies). Since 2026-12 a Non_Scrolling Room's band is 32 cells and 8 bytes, so nothing outside the screen changes.
    assert changed == [], [hex(o) for o in changed]
@emulator
def test_the_arrival_frame_and_every_card_frame_finish_inside_one_frame_with_no_lag(run):
    result, _ = run
    fr = rows(result)
    assert not any(int(r["lag"]) for r in fr), [r["f"] for r in fr if int(r["lag"])]
    cyc = {int(f): int(c) for f, c in (x.split(":") for x in result.info["c"].split(";"))}
    first = int(result.info["first_card_frame"])
    last = int(card_rows(result)[-1]["f"])
    window = {f: c for f, c in cyc.items() if 270 <= f <= last + 25}
    assert all(f in window for f in range(first - 1, last + 26)), (first, last, len(window))   # every pass from the arrival pass (first - 1: the pass that opens the popup) through the card (90 frames in the mage game) to 25 frames after it
    assert max(window.values()) < NMI_INTERVAL_CYCLES, sorted(window.items(), key=lambda kv: -kv[1])[:3]
    assert int(result.info["measure_lag_frames"]) == 0, (result.info["measure_lag_frames"], result.info.get("measure_lag_first_frame"))      # no lag frame (the boot load hands over with one wait_frame, 2026-12)
def test_a_card_text_line_of_27_tiles_stops_the_game_build_with_the_exact_config_error(tmp_path):
    dst = tmp_path / "mage"
    shutil.copytree(PROJECT, dst)
    path = dst / "config" / "text.yaml"
    long = "X" * 27
    lines = path.read_text().splitlines()
    n = next(i for i, l in enumerate(lines) if l.strip().startswith("msg.pyromancer:"))
    lines[n] = f"  msg.pyromancer: {long}"
    path.write_text("\n".join(lines) + "\n")
    out, err = io.StringIO(), io.StringIO()
    assert build_project(dst, tmp_path / "build", game=True, out=out, err=err) != 0
    assert f'config/text.yaml:{n + 1}: strings.msg.pyromancer: expected line 1 of at most 26 Tiles, inside the border of the Message_Popup (R45.25), found "{long}" is 27 Tiles wide' in err.getvalue() + out.getvalue()

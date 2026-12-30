"""Task 15A.3 part B2: the Boss title card of the game ROM as a Message_Popup (engine/src/popup.c popup_card, called from game.c game_play; R32.5, R22.8, R39.4, R45.25; docs/spec-proposals/popup-messages-15a.md).
The ROM is `nesbuild build <copy of games/game_hooks whose New Game starts in the Boss Room `hub`> --game` (the trim of 2026-12 retired games/dust_and_iron, where this test first ran); the copy's warden
card shows for 120 frames (the dust_and_iron card's length; the game's own is 30). One emulator run (lua/boss_card_popup.lua): title, START, the fade-in, then the card.
Part B2 fixed an engine bug found here: the card ran its whole display in the first gameplay pass, before the OAM builder had run, so the OAM was empty during the card. game_play now calls oam_build once before
popup_card (when the Player is not dead), so the Player and the Boss are visible (the Boss is drawn in its spawning state).
Checks:
  * the Room is visible around the box, and the Player (OAM entries 0 to 5 of its 8) and the Boss (8 to 13) are in the OAM at their places of after the card (the Boss walks on after it);
  * the box cells hold the card text (through the character map), the border and the model of popup_model.py;
  * the HUD band is the same during the card and after;
  * the Player is frozen and the Boss does not move or act while the card shows; the encounter starts (Boss active, BS_CARD clear) on the frame the timer runs out;
  * the picture and the nametables after the card equal the ones before (except the 33rd box cell and the 9th Attribute_Table byte past the right edge, decision 9 of 15A.2);
  * the frame the Player arrives in the Boss Room and every card frame finish inside one frame (no lag, under 29,780 cycles);
  * a card text line of 27 Tiles stops the game build with the exact Config_Error.
No project has a Vertical_Scrolling Boss Room; the warden's Room hub is Non_Scrolling, so the card is tested in a Non_Scrolling Room.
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
import test_message_popup as tmp
from test_game_rom import FROZEN
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "game_hooks"
emulator = pytest.mark.emulator
BS_CARD = 2
ST_SPAWNING, ST_ACTIVE = 32, 64                                    # boss_state: LC_SPAWNING / LC_ACTIVE shifted by LC_SHIFT (boss.c), as the series shows them
DURING_TIMER, AFTER_WAIT = 60, 6                                   # the "during" snapshot is the first hold frame with boss_timer <= 60
CARD_TEXT = "WARDEN"
PLAYER_OAM, BOSS_OAM = range(0, 6), range(8, 14)                   # game_hooks: the hero is 2 by 3 Tiles (6 Sprites) in the Player budget of 8 entries (6 and 7 hidden); the warden is drawn with the hero Sprite, 6 entries from 8
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("boss_card_popup")
    dst = root / "game_hooks"
    shutil.copytree(PROJECT, dst)
    (dst / "config" / "starting_state.yaml").write_text("room: hub\nentry_x: 96\nentry_y: 136\nmax_health: 20\nmain_weapon: short_blade\n")
    bosses = dst / "config" / "bosses.yaml"
    text = bosses.read_text()
    assert "title_card_frames: 30" in text
    bosses.write_text(text.replace("title_card_frames: 30", "title_card_frames: 120", 1))
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    out = root / "build" / "game_hooks-game"
    rom = out / "game_hooks-game.nes"
    prelude = f"local DURING_TIMER, AFTER_WAIT = {DURING_TIMER}, {AFTER_WAIT}\n"
    result = run_rom(rom, load_symbols(out / "game_hooks-game.lbl"), prelude + (HARNESS_DIR / "lua" / "boss_card_popup.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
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
    return [text_to_tiles(CARD_TEXT, "strings.msg.warden", "text.yaml", charmap_of({"text.yaml": text}))]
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
    assert visible(during.oam, PLAYER_OAM) and visible(during.oam, BOSS_OAM), entries(during.oam, range(14))
    assert entries(during.oam, PLAYER_OAM) == entries(after.oam, PLAYER_OAM)                     # the Player did not move
    fr = rows(run[0])
    card_x, card_y = (next(r for r in card_rows(run[0]))[k] for k in ("bx", "by"))
    done = next(r for r in fr if int(r["f"]) > int(card_rows(run[0])[-1]["f"]) and int(r["pp"]) == 0)
    after_row = fr[fr.index(done) + AFTER_WAIT - 1]
    dx = int(after_row["bx"]) - int(card_x)                                                      # the Boss walks on after the card: the same Sprites, moved by what boss_x changed
    assert int(after_row["by"]) == int(card_y)
    assert [(y, x - dx) for y, x in entries(after.oam, BOSS_OAM)] == entries(during.oam, BOSS_OAM)
    assert [i for i in range(14, 64) if during.oam[4 * i] < 0xEF] == [i for i in range(14, 64) if after.oam[4 * i] < 0xEF]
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
    assert len(card) >= 119, len(card)                                                          # the 120 frames of the card (the first one is the frame the timer runs out minus 119)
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
    bad = [(x, y) for y in range(48, 240) for x in range(256) if (x, y) not in before.mask and (x, y) not in after.mask and before.png[y][x] != after.png[y][x]]
    assert not bad, (len(bad), bad[:8])
    changed = [o for o in range(0xC0, 4096) if not (0x400 <= o < 0x4C0) and before.nt[o] and after.nt[o] != before.nt[o]]
    v = during.vars
    box33 = set(tmp.expected_cells(v, card_lines())) - set(tmp.expected_cells({**v, "vert": 1}, card_lines()))     # decision 9 of 15A.2: the 33rd box cell and the 9th Attribute_Table byte of each band, past the right edge
    box33 |= {o + 0x800 for o in box33}
    assert len(box33) >= 8 and box33 >= set(changed), [hex(o) for o in changed if o not in box33]
    assert set(changed) == box33 - {o for o in box33 if before.nt[o] == after.nt[o] or not before.nt[o]}
@emulator
def test_the_arrival_frame_and_every_card_frame_finish_inside_one_frame_with_no_lag(run):
    result, _ = run
    fr = rows(result)
    assert not any(int(r["lag"]) for r in fr), [r["f"] for r in fr if int(r["lag"])]
    cyc = {int(f): int(c) for f, c in (x.split(":") for x in result.info["c"].split(";"))}
    first = int(result.info["first_card_frame"])
    window = {f: c for f, c in cyc.items() if 270 <= f <= int(card_rows(result)[-1]["f"]) + 25}
    assert first - 1 in window and first in window and len(window) >= 150, (first, len(window))   # the arrival pass (first - 1: the pass that opens the popup) and the 139 card frames
    assert max(window.values()) < NMI_INTERVAL_CYCLES, sorted(window.items(), key=lambda kv: -kv[1])[:3]
    assert int(result.info["measure_lag_frames"]) == 0, (result.info["measure_lag_frames"], result.info.get("measure_lag_first_frame"))      # no lag frame (the boot load hands over with one wait_frame, 2026-12)
def test_a_card_text_line_of_27_tiles_stops_the_game_build_with_the_exact_config_error(tmp_path):
    dst = tmp_path / "game_hooks"
    shutil.copytree(PROJECT, dst)
    path = dst / "config" / "text.yaml"
    long = "X" * 27
    lines = path.read_text().splitlines()
    n = next(i for i, l in enumerate(lines) if l.strip().startswith("msg.warden:"))
    lines[n] = f"  msg.warden: {long}"
    path.write_text("\n".join(lines) + "\n")
    out, err = io.StringIO(), io.StringIO()
    assert build_project(dst, tmp_path / "build", game=True, out=out, err=err) != 0
    assert f'config/text.yaml:{n + 1}: strings.msg.warden: expected line 1 of at most 26 Tiles, inside the border of the Message_Popup (R45.25), found "{long}" is 27 Tiles wide' in err.getvalue() + out.getvalue()

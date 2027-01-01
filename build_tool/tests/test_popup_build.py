"""Task 15A.1: the Message_Popup probe ROM (`nesbuild build games/popup_world --popup`: the --game ROM with -D POPUP, engine/src/popup.c (code bank 7), popup_a.s and the IRQ chain of split.s). Checks: it builds and two builds
are byte-identical and match the pin; the popup code and tables are linked only in this ROM; the fixed $E000 half, the RAM and the code bank 7 hold it; `--popup` is a command line option; the same project built with --game
has none of the new symbols and the Engine's source files of the other ROMs are byte-neutral (every other pin file passes). No emulator (test_harness/tests/test_popup_probe.py runs it). Long tests: none.
Task 15A.2 part 2a (R2.10, docs/spec-proposals/engine-features-for-every-game.md gap 1): the game ROM links the popup whenever its content has an Ability or key item message or a Boss title card (build.py popup_in_use);
`--popup` adds only the probe's SELECT control (-D POPUP_PROBE, popup_frame). The checks against "the same project built with --game" now compare with that ROM built with the popup left out (`plain`, popup_in_use patched to False),
and the same project's --game ROM is checked to link the popup without the probe control."""
from __future__ import annotations
import io
import shutil
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from build_helpers import segment_sizes, sha, symbols

PROJECT = REPO_ROOT / "games" / "popup_world"
# Pinned on purpose, like the other ROMs: first 8 hex digits of the SHA-256. New in task 15A.1 (popup.c, popup_a.s, the chain of split.s); task 15 part B7 moved it (c16851cb to ff0ff8ce: the message text table in bank 8 and the popup copy pop_text_* in bank 7); task 15A.2 part 1 moved it (ff0ff8ce to 2cabdda3: the border, 26-Tile text rows, the edge tables of popup_a.s, `msg.three` shortened to 26); no other pin moved.; task 15A.2 part 2a moved it (2cabdda3 to 06316fc0: the SELECT control under -D POPUP_PROBE, popup_ability and popup_step of the game ROM, the line table in ROM, item.c calls popup_ability)
POPUP_SHA256_PREFIX = "97a1e5f4"          # 2026-12 (task 31.8, popup.c: the open draws a whole Tile row a frame: the Engine change forces a new pin); before: 513c5f42 2026-12 (oam_build.s span, -D ARENA: one walk of the Sprite list for x and y with biased compares, the lag frame of the mage Boss card closing: the Engine change forces a new pin); before: c6b65961 task 31.7 (enemy_a.s patrol_wall, -D PATROL_TURN: a Patrol with an asymmetric hitbox keeps its mirrored box flush with the wall at a turn: the Engine change forces a new pin); before: cfccf54d 2026-12 (R65 task): the pin was found stale (the ROM built cfccf54d before and after the boss and platform changes, a change of an earlier task); set to the ROM it builds; before: 9ffcb5f4 2026-12 (task 29.3): popup.c, a Message_Popup in a Non_Scrolling Room writes 32 cells and 8 Attribute_Table bytes, not 33 and 9 (the extra cell and byte went into the other nametable and were never restored): the Engine change forces a new pin; before: a709b790; task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: d79df135; task 15A.3 part B2 (game.c game_play calls oam_build before popup_card: the Player and the Boss are in the OAM during the Boss card; a deliberate Engine change): was 085cc792; task 15A.3 part A3 (oam_build.s shot_kind: the same behaviour in fewer cycles; the popup probe ROM carries the OAM builder): was fee6802b; task 15A.3 part A2 (popup.c frame_f calls boss_frame while the card is drawn, pp_card is BS_CARD: a deliberate Engine change): was a1dc075d; task 15A.3 part A (game.c calls popup_card; popup.c popup_run is shared by popup_ability and popup_card, the Ability lookup reads pop_ab_id: a deliberate Engine change): was 8fbdd79b; task 15A.2 part 2a-lag: split_nmi (POPUP) costs a frame without a popup nothing (POP_CLOSE, A reused); before: 353e74c2 (part 2a-fix)
NEW = {"_popup_frame", "_popup_end", "_pp_seg", "_pp_cells", "_pop_on", "_pop_run", "_pop_lat", "_pop_kind", "_pop_val", "irqe_window_start", "irqm_window_start", "irqw_window_start"}
FIXED_E000_BYTES = 0x1FFA


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("popup")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, popup=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert build_project(PROJECT, root / "game", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    import nesbuild.build as nb
    with pytest.MonkeyPatch.context() as mp:                                                   # `plain`: the same project's --game ROM with the popup left out, the ROM it was before task 15A.2 (every game with an Ability has a
        mp.setattr(nb, "popup_in_use", lambda ctx: False)                                      #   message, abilities.yaml requires it, so no copy of popup_world can drop the popup by its content alone)
        assert build_project(PROJECT, root / "plain", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "popup_world-popup", root / "b" / "popup_world-popup", root / "plain" / "popup_world-game", root / "game" / "popup_world-game"


def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b, _, _ = built
    assert sha(a / "popup_world-popup.nes") == sha(b / "popup_world-popup.nes")
    assert sha(a / "popup_world-popup.nes").startswith(POPUP_SHA256_PREFIX)


def test_the_popup_code_is_linked_in_the_popup_rom_only(built):
    popup, _, game, _ = built
    assert NEW <= set(symbols(popup / "popup_world-popup.lbl"))
    assert not (NEW | {"_popup_ability", "_popup_step"}) & set(symbols(game / "popup_world-game.lbl"))
def test_a_game_rom_with_an_ability_message_links_the_popup_without_the_probe_control(built):
    """Task 15A.2 (R2.10): the content decides, not a build option; the SELECT control (popup_frame, pp_cycle) stays in the probe."""
    popup, _, plain, game = built
    g = set(symbols(game / "popup_world-game.lbl"))
    assert (NEW - {"_popup_frame"}) | {"_popup_ability", "_popup_step"} <= g
    assert not {"_popup_frame", "_pp_cycle"} & g
    assert {"_popup_frame", "_pp_cycle", "_popup_ability"} <= set(symbols(popup / "popup_world-popup.lbl"))
    assert "_message_ability" not in g and "_message_ability" in set(symbols(plain / "popup_world-game.lbl"))     # the Message_Screen of the Ability message is replaced (message.c keeps the Boss title card until task 15A.3)
def test_popup_in_use_follows_the_content():
    from types import SimpleNamespace
    from nesbuild.build import popup_in_use
    used = {"abilities.yaml": {"abilities": [{"name": "Canteen", "id": 10, "effect": "key", "message": "msg.canteen"}]}}
    card = {"bosses.yaml": {"bosses": [{"name": "Warden", "title_card": "msg.card"}]}}
    none = {"abilities.yaml": {"abilities": [{"name": "Canteen", "id": 10, "effect": "key"}]}}
    ctx = lambda models, game=True, popup=False: SimpleNamespace(models=models, game=game, popup=popup)
    assert popup_in_use(ctx(used)) and popup_in_use(ctx(card)) and not popup_in_use(ctx(none)) and not popup_in_use(ctx({}))
    assert not popup_in_use(ctx(used, game=False))                                                            # only the game ROM: the --message demo and every other ROM keep their bytes
    assert popup_in_use(ctx(none, popup=True))                                                                # the probe always links it


def test_the_popup_rom_fits_the_fixed_half_the_ram_and_code_bank_7(built):
    popup, _, game, with_msg = built
    p, g = segment_sizes(popup / "popup_world-popup.map"), segment_sizes(game / "popup_world-game.map")
    fixed = lambda s: s["STARTUP"] + s["LOWCODE"] + s["AUDIO"]
    assert fixed(p) - fixed(g) <= 110 and fixed(p) <= FIXED_E000_BYTES - 60                  # the chain costs about 100 bytes of the 173 that the game ROM has free there
    assert p["BSS"] - g["BSS"] <= 90                                                           # RAM: the chain tables 14 bytes and the popup variables (the linker would refuse an overflow)
    assert p["BANK7"] - g["BANK7"] <= 3600 and p["BANK7"] <= 0x2000 - 1700                    # task 31.8: whole-row draw, 3,528 measured (was <= 3500); popup.c 2.7 KB (cc65; task 15A.2 part 2a added popup_ability, about 200 bytes: was 3200 and 1900), popup_a.s 0.5 KB and the texts: 1.7 KB of the bank stay free
    assert p["BANK8"] - g["BANK8"] <= 40                                                       # code bank 8 (3 bytes free in the game ROM of the slice) only gets the call in game_play, which popup_world has room for
    w = segment_sizes(with_msg / "popup_world-game.map")
    assert w["BANK8"] <= g["BANK8"]                                                            # task 15A.2: the game ROM's message.c loses message_ability (item.c calls popup_ability in bank 7), so code bank 8 does not grow
    assert fixed(w) - fixed(g) <= 110 and w["BSS"] - g["BSS"] <= 90 and w["BANK7"] - g["BANK7"] <= 3600


def test_the_option_is_on_the_command_line():
    out = subprocess.run([sys.executable, "-m", "nesbuild", "build", "--help"], capture_output=True, text=True, cwd=REPO_ROOT / "build_tool")
    assert "--popup" in out.stdout

# ---- Task 15A.2 part 1: the border (docs/spec-proposals/popup-border-15a.md, Option A) ----
from nesbuild.diagnostics import ErrorList
from nesbuild.message_text import POPUP_TEXT_TILES, check_message_texts
from nesbuild.popup_frame import FRAME_TILES
HUD_TILE_BYTES = 16
def chr_hud(nes, tile):
    data = nes.read_bytes()
    base = 16 + data[4] * 16384
    return data[base + tile * HUD_TILE_BYTES:base + (tile + 1) * HUD_TILE_BYTES]
def test_the_border_tiles_are_drawn_in_the_popup_rom_only_and_the_stripes_stay(built):
    popup, _, game, with_msg = built
    p, g, w = popup / "popup_world-popup.nes", game / "popup_world-game.nes", with_msg / "popup_world-game.nes"
    for tile, data in FRAME_TILES.items():
        assert chr_hud(p, tile) == data and chr_hud(g, tile) == bytes(8) + b"\xff" * 8, tile              # a game ROM without the popup keeps the blank Tiles 120 to 125 of its PNG
        assert chr_hud(w, tile) == data, tile                                                                # task 15A.2: a game ROM that links the popup has them
    assert sorted(FRAME_TILES) == [120, 121, 122, 123, 124, 125]
    for tile in (126, 127):
        assert chr_hud(p, tile) == chr_hud(g, tile)                                                          # chr.s: the HUD stripes are not touched
def test_the_frame_tiles_are_a_two_pixel_line_through_the_middle_with_rounded_corners():
    rows = lambda t: [FRAME_TILES[t][i] for i in range(8)]
    assert all(FRAME_TILES[t][8:] == b"\xff" * 8 for t in FRAME_TILES)                                     # bit plane 1 all ones: colour 3 (white) on colour 2 (black)
    assert rows(124) == [0x18] * 8 and rows(125) == [0, 0, 0, 0xFF, 0xFF, 0, 0, 0]
    assert rows(120) == [0, 0, 0, 0x0F, 0x1F, 0x18, 0x18, 0x18] and rows(121) == [0, 0, 0, 0xF0, 0xF8, 0x18, 0x18, 0x18]
    assert rows(122) == [0x18, 0x18, 0x18, 0x1F, 0x0F, 0, 0, 0] and rows(123) == [0x18, 0x18, 0x18, 0xF8, 0xF0, 0, 0, 0]
def popup_errors(strings):
    e = ErrorList()
    check_message_texts({"text.yaml": {"strings": dict(strings)}}, e, popup=True)
    return e.errors
def test_a_popup_text_line_of_26_tiles_passes_and_27_is_a_config_error_with_the_exact_text():
    assert POPUP_TEXT_TILES == 26
    assert popup_errors({"a": "X" * 26, "b": "ONE\n" + "Y" * 26 + "\nTHREE"}) == []
    e = popup_errors({"a": "X" * 27})
    assert [x.format() for x in e] == [f'config/text.yaml:1: strings.a: expected line 1 of at most 26 Tiles, inside the border of the Message_Popup (R45.25), found "{"X" * 27}" is 27 Tiles wide']
    e = popup_errors({"a": "OK", "b": "ONE\nTWO\n" + "Z" * 28})
    assert [x.format() for x in e] == [f'config/text.yaml:1: strings.b: expected line 3 of at most 26 Tiles, inside the border of the Message_Popup (R45.25), found "{"Z" * 28}" is 28 Tiles wide']
    e = ErrorList()
    check_message_texts({"text.yaml": {"strings": {"a": "X" * 27}}}, e)                                   # a build without the popup keeps the 28 of the Message_Screen
    assert e.errors == []
def test_a_popup_build_of_a_27_wide_line_stops_with_that_error_and_26_builds(tmp_path):
    project = tmp_path / "popup_world"
    shutil.copytree(PROJECT, project)
    text = project / "config" / "text.yaml"
    wide = text.read_text().replace("THE QUICK BROWN FOX JUMPED", "THE QUICK BROWN FOX JUMPED!")
    assert wide != text.read_text()
    text.write_text(wide)
    out, err = io.StringIO(), io.StringIO()
    assert build_project(project, tmp_path / "bad", popup=True, out=out, err=err) != 0
    line = next(n for n, l in enumerate(wide.splitlines(), 1) if "msg.three" in l)
    assert f'config/text.yaml:{line}: strings.msg.three: expected line 2 of at most 26 Tiles, inside the border of the Message_Popup (R45.25), found "THE QUICK BROWN FOX JUMPED!" is 27 Tiles wide' in err.getvalue() + out.getvalue()
    assert build_project(PROJECT, tmp_path / "ok", popup=True, out=io.StringIO(), err=io.StringIO()) == 0           # the probe's own longest line is exactly 26

"""Task 15A.1: the Message_Popup probe ROM (`nesbuild build games/popup_world --popup`: the --game ROM with -D POPUP, engine/src/popup.c (code bank 7), popup_a.s and the IRQ chain of split.s). Checks: it builds and two builds
are byte-identical and match the pin; the popup code and tables are linked only in this ROM; the fixed $E000 half, the RAM and the code bank 7 hold it; `--popup` is a command line option; the same project built with --game
has none of the new symbols and the Engine's source files of the other ROMs are byte-neutral (every other pin file passes). No emulator (test_harness/tests/test_popup_probe.py runs it). Long tests: none."""
from __future__ import annotations
import io
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_hud_build import segment_sizes, sha, symbols

PROJECT = REPO_ROOT / "games" / "popup_world"
# Pinned on purpose, like the other ROMs: first 8 hex digits of the SHA-256. New in task 15A.1 (popup.c, popup_a.s, the chain of split.s); task 15 part B7 moved it (c16851cb to ff0ff8ce: the message text table in bank 8 and the popup copy pop_text_* in bank 7); no other pin moved.
POPUP_SHA256_PREFIX = "ff0ff8ce"
NEW = {"_popup_frame", "_popup_end", "_pp_seg", "_pp_cells", "_pop_on", "_pop_run", "_pop_lat", "_pop_kind", "_pop_val", "irqe_window_start", "irqm_window_start", "irqw_window_start"}
FIXED_E000_BYTES = 0x1FFA


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("popup")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, popup=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert build_project(PROJECT, root / "game", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "popup_world-popup", root / "b" / "popup_world-popup", root / "game" / "popup_world-game"


def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b, _ = built
    assert sha(a / "popup_world-popup.nes") == sha(b / "popup_world-popup.nes")
    assert sha(a / "popup_world-popup.nes").startswith(POPUP_SHA256_PREFIX)


def test_the_popup_code_is_linked_in_the_popup_rom_only(built):
    popup, _, game = built
    assert NEW <= set(symbols(popup / "popup_world-popup.lbl"))
    assert not NEW & set(symbols(game / "popup_world-game.lbl"))


def test_the_popup_rom_fits_the_fixed_half_the_ram_and_code_bank_7(built):
    popup, _, game = built
    p, g = segment_sizes(popup / "popup_world-popup.map"), segment_sizes(game / "popup_world-game.map")
    fixed = lambda s: s["STARTUP"] + s["LOWCODE"] + s["AUDIO"]
    assert fixed(p) - fixed(g) <= 110 and fixed(p) <= FIXED_E000_BYTES - 60                  # the chain costs about 100 bytes of the 173 that the game ROM has free there
    assert p["BSS"] - g["BSS"] <= 90                                                           # RAM: the chain tables 14 bytes and the popup variables (the linker would refuse an overflow)
    assert p["BANK7"] - g["BANK7"] <= 3200 and p["BANK7"] <= 0x2000 - 1900                    # popup.c 2.6 KB (cc65), popup_a.s 0.4 KB and the texts: 2.1 KB of the bank stay free
    assert p["BANK8"] - g["BANK8"] <= 40                                                       # code bank 8 (3 bytes free in the game ROM of the slice) only gets the call in game_play, which popup_world has room for


def test_the_option_is_on_the_command_line():
    out = subprocess.run([sys.executable, "-m", "nesbuild", "build", "--help"], capture_output=True, text=True, cwd=REPO_ROOT / "build_tool")
    assert "--popup" in out.stdout

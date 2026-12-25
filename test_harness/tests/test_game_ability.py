"""Task 14.2 part A: an Ability Item in the game ROM of a project with NO Ability_Gate. The Ability message (item.c ability_message) is built for the game ROM without -D GATES; `ability_acquired`
fires once, after `item_collected`. A copy of games/template gets the Ability Boots (id 9, a 3 line message), an Item `boots_item` placed in Room `start`, and two hooks (a log in hooks/hooks.c)."""
from __future__ import annotations
import json
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "template"
emulator = pytest.mark.emulator
FROZEN, SETTLE, AFTER_WAIT = 7, 20, 4                      # PH_ST_FROZEN (physics.h)
MESSAGE_FRAMES = 180                                       # MSG_SCREEN_FRAMES (message.h): the hold of the Message_Popup (the constant keeps its Message_Screen name)
HK_ITEM_COLLECTED, HK_ABILITY_ACQUIRED = 5, 6
BOOTS_ID = 9
HOOKS_C = """#include <stdint.h>
#include "hooks.h"
#pragma bss-name(push, "TESTBSS")
uint8_t hook_n;
uint8_t hook_log[40];
#pragma bss-name(pop)
static void record(uint8_t event, uint8_t a0, uint8_t a1)
{
    if (hook_n < 10) {
        uint8_t i = hook_n << 2;
        hook_log[i] = event; hook_log[i + 1] = a0; hook_log[i + 2] = a1; hook_log[i + 3] = hook_n;
    }
    ++hook_n;
}
void __fastcall__ hook_item_collected(uint8_t item, uint8_t kind) { record(HK_ITEM_COLLECTED, item, kind); }
void __fastcall__ hook_ability_acquired(uint8_t ability) { record(HK_ABILITY_ACQUIRED, ability, 0); }
"""
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_ability")
    dst = root / "ability_project"
    shutil.copytree(PROJECT, dst)
    config = dst / "config"
    (config / "abilities.yaml").write_text((config / "abilities.yaml").read_text().rstrip("\n") + f"\n  - {{name: Boots, id: {BOOTS_ID}, effect: extra_jump, message: msg.boots}}\n")
    (config / "items.yaml").write_text((config / "items.yaml").read_text().rstrip("\n") + "\n  - name: boots_item\n    effect: grant_ability\n    ability: Boots\n    sprite: spark\n")
    (config / "text.yaml").write_text((config / "text.yaml").read_text().rstrip("\n") + '\n  msg.boots: "YOU FOUND BOOTS\\nPRESS A TWICE\\nTO JUMP HIGHER"\n')
    (config / "hooks.yaml").write_text("hooks:\n  - {event: item_collected, function: hook_item_collected}\n  - {event: ability_acquired, function: hook_ability_acquired}\n")
    (dst / "hooks").mkdir(exist_ok=True)
    (dst / "hooks" / "hooks.c").write_text(HOOKS_C)
    path = dst / "maps" / "start.json"
    data = json.loads(path.read_text())
    for layer in data["layers"]:
        if layer["type"] == "objectgroup":
            layer["objects"].append({"id": 99, "class": "Item", "name": "boots_item", "x": 88, "y": 150, "width": 0, "height": 0, "visible": True})      # no Ability_Gate anywhere
    path.write_text(json.dumps(data, indent=1))
    assert build_project(dst, root / "build", game=True) == 0
    out = root / "build" / "ability_project-game"
    prelude = f"local FROZEN, SETTLE, AFTER_WAIT = {FROZEN}, {SETTLE}, {AFTER_WAIT}\n"
    result = run_rom(out / "template-game.nes", load_symbols(out / "template-game.lbl"), prelude + (HARNESS_DIR / "lua" / "game_ability.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
@emulator
def test_the_ability_message_freezes_the_player_for_its_time_without_an_ability_gate(run):
    # the display time, then the redraw of the Room's rows in a Horizontal_Scrolling Room (about 19 frames), still frozen
    assert MESSAGE_FRAMES <= int(run.info["frozen"]) <= MESSAGE_FRAMES + 24, run.info["frozen"]
    assert run.info["still"] == "1"
    assert run.info["lag"] == "0"
@emulator
def test_the_ability_mask_bit_is_set_before_the_message(run):
    bit = lambda s: (int(s.split(",")[BOOTS_ID >> 3]) >> (BOOTS_ID & 7)) & 1
    assert bit(run.info["mask_before"]) == 0
    assert bit(run.info["mask_during"]) == 1 and bit(run.info["mask_after"]) == 1
@emulator
def test_ability_acquired_fires_once_after_item_collected_and_after_the_message(run):
    log = bytes.fromhex(run.info["log"])
    assert run.info["hook_n_during"] == "0"                 # item_apply runs the message first; the hooks follow it
    assert run.info["n"] == "2", run.info["n"]
    assert list(log[:8]) == [HK_ITEM_COLLECTED, 0, 4, 0, HK_ABILITY_ACQUIRED, BOOTS_ID, 0, 1], list(log[:8])      # the item table is sorted by name, boots_item is Item 0; IE_ABILITY is 4

"""Task 13.4 part D2: the sound hooks at the source sites of Item collection, extra life, Ability acquisition, Boss defeat and the locked Door (R46.1, R11.25), host side.
  * `--boss-sprites` (games/boss_sprites) is built with -D SOUND_EVENTS -D SOUND_JINGLES: the hooks call sound_event / sound_jingle, the Item jingle table exists, two builds are the same bytes;
  * the locked Door hook: blocked_sound (item.c, -D GATES) is the event AEV_BLOCKED. No ROM has gates and the Sound_Engine (the boss sprite ROM overflows by 430 fixed bytes and 18 RAM bytes with them),
    so item.c is compiled with both macros on the project's generated headers and the call is looked for in the assembly;
  * without -D SOUND_EVENTS the hooks compile out: item.c and boss.c give the same assembly with and without the audio headers on the include path (every other ROM keeps its pin: test_boss_sprites_build.py).
No emulator (test_harness/tests/test_sound_items.py runs the hooks). Long tests: none."""
from __future__ import annotations
import io
import re
import subprocess
from pathlib import Path
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_hud_build import symbols
PROJECT = REPO_ROOT / "games" / "boss_sprites"
BASE = ["-t", "nes", "-O", "-W", "error", "-D", "VIEWER", "-D", "WORLD", "-D", "TOUR", "-D", "PLAYTEST", "-D", "PLAYTEST_ROOM=0", "-D", "BOSS", "-D", "ITEMS", "-D", "HUD", "-D", "SPRITES", "-D", "BOSS_SPRITES"]
SOUND = ["-D", "SOUND_EVENTS", "-D", "SOUND_JINGLES"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("sound_items_build")
    assert build_project(PROJECT, root / "a", boss_sprites=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root, root / "a" / "boss_sprites-bosssprites"


def compile_c(root, out, source, flags):
    asm = root / f"{source}-{abs(hash(tuple(flags)))}.s"
    subprocess.run(["cc65", *BASE, *flags, "-I", str(REPO_ROOT / "engine" / "include"), "-I", str(out / "generated"), "-o", str(asm), str(REPO_ROOT / "engine" / "src" / source)], check=True, capture_output=True, text=True)
    return asm.read_text()


def event(name, out):
    return int(re.search(rf"#define {name} (\d+)", (out / "generated" / "audio_events.h").read_text()).group(1))


def calls_with(asm, call, ev):
    """The number of places where A is loaded with the event id ev and the next instruction calls `call` (jsr or the tail jmp) or jumps to the shared call (a label)."""
    lines = asm.splitlines()
    return sum(1 for k in range(len(lines) - 1) if re.fullmatch(rf"\s*(\w+:)?\s*lda\s+#\${ev:02X}", lines[k]) and re.fullmatch(rf"\s*(\w+:)?\s*(jsr|jmp)\s+({call}|L[0-9A-F]+)", lines[k + 1]))


def test_the_boss_sprite_rom_has_the_sound_code_the_hooks_and_the_item_jingle_table(built):
    root, out = built
    sym = symbols(out / "boss_sprites-bosssprites.lbl")
    assert {"_sound_event", "_sound_jingle", "_item_jingle", "audio_event_effect", "audio_jingle_frames"} <= set(sym)
    inc = (out / "generated" / "audio_events.inc").read_text()
    assert "item_jingle:\n    .byte 2, 255, 255, 3" not in inc and "item_jingle:\n    .byte 255, 2, 255, 3" in inc      # gem, heart (song 2), life, relic (song 3)


def test_two_builds_are_the_same_bytes(built, tmp_path):
    root, out = built
    assert build_project(PROJECT, tmp_path, boss_sprites=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert (tmp_path / "boss_sprites-bosssprites" / "boss_sprites-bosssprites.nes").read_bytes() == (out / "boss_sprites-bosssprites.nes").read_bytes()


def test_the_hooks_are_in_the_assembly_of_item_c_and_boss_c(built):
    root, out = built
    item = compile_c(root, out, "item.c", SOUND)
    boss = compile_c(root, out, "boss.c", SOUND)
    for name in ("AEV_ITEM_COLLECT", "AEV_EXTRA_LIFE", "AEV_ABILITY_ACQUIRED"):
        assert calls_with(item, "_item_sound", event(name, out)) >= 1, name        # item_sound(item, event) plays the event and the Item's jingle
    assert "jsr     _sound_event" in item
    assert "_sound_jingle" in item and "_item_jingle" in item
    assert calls_with(boss, "_sound_event", event("AEV_BOSS_DEFEAT", out)) == 1


def test_the_locked_door_hook_is_the_blocked_event(built):
    root, out = built
    item = compile_c(root, out, "item.c", [*SOUND, "-D", "GATES"])
    assert calls_with(item, "_sound_event", event("AEV_BLOCKED", out)) == 1
    assert calls_with(item, "_item_sound", event("AEV_ABILITY_ACQUIRED", out)) >= 1      # ability_jingle: the Ability effect and the Item's jingle (GATES)
    plain = compile_c(root, out, "item.c", ["-D", "GATES"])
    assert "_sound_event" not in plain and "_item_jingle" not in plain               # no SOUND_EVENTS: the stub stays empty


def test_without_sound_events_the_hooks_compile_out(built):
    root, out = built
    for source in ("item.c", "boss.c"):
        assert "_sound_event" not in compile_c(root, out, source, []) and "_sound_jingle" not in compile_c(root, out, source, [])

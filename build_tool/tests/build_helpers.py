"""Shared helpers of the build tests (the trim of 2026-12 retired test_hud_build.py and test_sound_build.py, where these lived): the map's segment sizes, the label file's symbols, a
ROM's SHA-256 and the RAM allowance of the tour code base, and the pin of the tour ROM (`nesbuild build games/tour --tour`)."""
from __future__ import annotations
import hashlib
import re
RAM_LIMIT = 1152            # the bytes of DATA, BSS and TESTBSS that the tour and the arena tests allow
TOUR_SHA256_PREFIX = "e6981648"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: 52270ee8; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 1119613c; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was 43851500, now 1119613c; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 3100dc40, now 43851500; task 13A.1 (the Camera follows the Player on the centre, world.s): was c5d63c5f, now 3100dc40; task 13.8 part C (set_area_banks in rload.c): was 36f12e4a, now c5d63c5f; part B (area_chr_table in the fixed bank, nothing else changed): was 0f7b490a, now 36f12e4a; the tour ROM (games/tour --tour), the same bytes before and after task 13.4 part C (all new code is under -D SOUND_EVENTS)
def segment_sizes(map_file) -> dict:
    text = map_file.read_text()
    return {m.group(1): int(m.group(4), 16) for m in re.finditer(r"^(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+\d+$", text, re.M)}
def symbols(lbl_file) -> dict:
    return {m.group(2): int(m.group(1), 16) for m in re.finditer(r"^al ([0-9A-F]+) \.(\w+)$", lbl_file.read_text(), re.M)}
def sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

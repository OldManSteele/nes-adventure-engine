"""Task 7.5: the Limit_Report (R6.1 to R6.6, R6.9 to R6.12, R6.15, R6.19 to R6.22, R6.25 to R6.28, R6.31, R6.32, R6.35; DR9).

The golden files are in tests/golden. They are checked in by hand: a change of the report text is a change of these files, made on
purpose. `games/template` has no config files yet (task 7.9 fills it), so a second golden file is made from the fuller fixture game."""
import json
from pathlib import Path

import pytest
from hypothesis import given, strategies as st

from nesbuild.banks import PackResult, Plan
from nesbuild.diagnostics import ErrorList
from nesbuild.limits import (ENGINE_RAM, RAM_TOTAL, SONG_UPDATE_LIMIT, check_ram, check_songs, compute_report, format_report,
                             limit_report_for_project, load_measurements, percent, ram_items, ram_reserve, rom_rows,
                             spawn_flag_bytes)

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "games" / "template"
FIXTURE = Path(__file__).parent / "fixtures" / "schema" / "valid_game"
GOLDEN = Path(__file__).parent / "golden"


def lines(project: Path) -> str:
    rep, text = limit_report_for_project(project)
    assert not rep.errors.errors
    return "\n".join(text) + "\n"


def test_golden_report_of_the_template():
    assert lines(TEMPLATE) == (GOLDEN / "limit_report_template.txt").read_text()


def test_golden_report_of_the_fixture_game():
    assert lines(FIXTURE) == (GOLDEN / "limit_report_valid_game.txt").read_text()


def test_the_report_is_the_same_every_time():
    assert lines(FIXTURE) == lines(FIXTURE)


# ---------------------------------------------------------------------------------------------- RAM

def test_the_plan_of_ram_budget_md_gives_its_reserve_of_207_bytes():
    items = ram_items(5, 32)                    # the Reference_Game plan: 5 Enemies, 32 placements in the largest Room
    total = sum(i.bytes for i in items)
    assert total == 1644 and ram_reserve(total) == 210      # 1576 and 278 before task 11.3 raised the Drops and Items row to 108 and the hot variables by 4; 1568 and 286 before the Boss audio hook bytes (4) and the per-Boss title card seen bits (4) of task 11.1; 1566 and 288 before the Boss bar and title card bit of task 11.1 (2 bytes); 1591 and 263 before game saves and the player name were removed (the 16-byte Save work area and 9 name bytes); 1623 and 231 before the Explored-Room bitmask (32 bytes) was dropped; 1618 and 236 before task 10.8a item 15 added the Spawn_Grace byte of each Enemy_Pool entry (5 bytes for 5 Enemies); 1650 and 204 before task 10.8 decision 37 cut the Enemy projectiles from 8 to 4 slots (32 bytes); 1649 and 205 before task 10.6 added the Grapple_Point index byte (the R9.26 warning is printed); 1647 and 207 before task 10.4 added the 2-byte scan window; 1630 and 224 before task 10.1 added 17 bytes (ram-budget.md)


def test_ram_over_2048_is_a_config_error_naming_the_largest_contributors():
    bloated = tuple((n, b + 700 if n == "Sound_Engine" else b, s) for n, b, s in ENGINE_RAM)
    errors = ErrorList()
    total = check_ram(ram_items(5, 4, bloated), errors)
    assert total > RAM_TOTAL and len(errors.errors) == 1
    text = errors.errors[0].format()
    assert f"{total} bytes, {total - RAM_TOTAL} over" in text and "2048" in text
    assert text.index("Sound_Engine 891") < text.index("OAM_Shadow_Buffer 256") < text.index("PPU update buffer 128")
    assert "Enemy_Pool RAM 125" in text and "Boss_Slot RAM 64" in text


def test_a_game_that_raises_max_active_enemies_gets_a_warning_for_the_reserve_not_an_error():
    models = {"physics.yaml": {"max_active_enemies": 12}}
    rep = compute_report(models, {})
    assert not rep.errors.errors
    assert rep.ram_total == 1640 - 125 + 12 * 25        # 1572 before task 11.3 (68 bytes); 1587 before the Save work area (16) and the player name (9) were removed
    assert rep.ram_total and rep.ram_reserve < 205
    assert "unallocated RAM reserve of at least 205 bytes" in rep.errors.warnings[0].format()
    assert any(i.name.startswith("Enemy_Pool (12 x 25") for i in rep.ram)


@given(st.integers(0, 256))
def test_spawn_flags_hold_one_bit_per_placement(n):
    assert spawn_flag_bytes(n) * 8 >= n and spawn_flag_bytes(n) * 8 < n + 8
    assert spawn_flag_bytes(32) == 4 and spawn_flag_bytes(256) == 32      # ram-budget.md


# ---------------------------------------------------------------------------------------------- ROM and flags

def test_rom_rows_show_each_bank_and_the_fixed_bank_code():
    rows = rom_rows(PackResult(used={8: 492, 30: 1314}, chr_used=2048), Plan())
    by = {r.name: r for r in rows}
    assert by["PRG bank 8"].used == 492 and by["PRG bank 30 (fixed, $C000)"].used == 1314 + 3584
    assert by["Fixed-bank use"].maximum == 8192 and by["CHR use (bytes)"].used == 2048
    assert by["Music data size"].used is None and "7.9" in by["Music data size"].pending


def test_rom_rows_without_a_pack_result_say_not_yet_available():
    (row,) = rom_rows(None, Plan())
    assert row.used is None and "task 7.9" in row.pending


def test_flag_figures_of_the_fixture_game():
    rep, _ = limit_report_for_project(FIXTURE)
    by = {r.name: r for r in rep.rows}
    assert by["Placed_Items plus Boss rewards (Max_Flagged_Items)"].used == 0


def test_percent_is_integer_arithmetic():
    assert percent(1, 3) == "33.3%" and percent(2, 3) == "66.7%" and percent(0, 8) == "0.0%" and percent(5, 0) == "0.0%"


# ---------------------------------------------------------------------------------------------- the per-song limit (DR9)

TRACKS = {"audio.yaml": {"tracks": [{"name": "town", "file": "audio/town.txt"}, {"name": "boss", "file": "audio/boss.txt"}]}}


def entry(song, cycles, streams=2, track="Theme", pattern=3, row=17):
    return {"song": song, "track": track, "effect_streams": streams, "cycles": cycles, "pattern": pattern, "row": row}


def write(tmp_path, entries):
    path = tmp_path / "ticks.json"
    path.write_text(json.dumps({"format": 1, "tracks": entries}))
    return path


def test_a_track_at_the_limit_passes_and_one_over_is_refused_naming_song_track_pattern_and_row(tmp_path):
    errors = ErrorList()
    ok = load_measurements(write(tmp_path, [entry("audio/town.txt", SONG_UPDATE_LIMIT), entry("audio/boss.txt", SONG_UPDATE_LIMIT + 1)]), errors)
    rows, per_track = check_songs(TRACKS, ok, errors)
    assert len(errors.errors) == 1 and not errors.warnings
    text = errors.errors[0].format()
    assert text.startswith("audio/boss.txt:1: tracks[boss]: expected a worst famistudio_update tick of at most 3700 cycles")
    assert "3701 cycles, 1 over, in song audio/boss.txt, track 'Theme', pattern 3, row 17" in text
    assert rows[0].used == 3701 and per_track[0] == ("town", "3700 of 3700 cycles at pattern 3, row 17")


def test_tracks_without_a_measurement_give_a_warning_and_are_listed_as_not_measured():
    errors = ErrorList()
    rows, per_track = check_songs(TRACKS, None, errors)
    assert not errors.errors and len(errors.warnings) == 2
    assert per_track[0][1].startswith("not measured") and rows[0].used is None
    errors = ErrorList()
    _, per_track = check_songs(TRACKS, {"audio/town.txt": entry("audio/town.txt", 100)}, errors)
    assert "no entry in the measurement file" in per_track[1][1] and len(errors.warnings) == 1


def test_a_measurement_with_fewer_effect_streams_than_the_game_is_not_accepted(tmp_path):
    errors = ErrorList()
    measured = load_measurements(write(tmp_path, [entry("audio/town.txt", 4000, streams=1)]), errors)
    _, per_track = check_songs(TRACKS, measured, errors)
    assert not errors.errors and "measured with 1" in per_track[0][1]


def test_a_broken_measurement_file_is_a_config_error(tmp_path):
    path = tmp_path / "ticks.json"
    path.write_text('{"format": 1, "tracks": [{"song": "a"}]}')
    errors = ErrorList()
    assert load_measurements(path, errors) == {} and "ticks.json:1: tracks: expected" in errors.errors[0].format()


def test_the_report_of_a_project_with_a_measurement_file_checks_its_tracks(tmp_path):
    names = {"title_theme": "audio/title.txt", "town_theme": "audio/town.txt", "boss_theme": "audio/boss.txt", "ready_jingle": "audio/ready.txt",
             "game_over_jingle": "audio/game_over.txt", "intro_jingle": "audio/intro.txt", "item_jingle": "audio/item.txt"}
    path = write(tmp_path, [entry(f, 3000 + i, pattern=i) for i, f in enumerate(names.values())])
    rep, text = limit_report_for_project(FIXTURE, path)
    assert not rep.errors.errors
    assert any("Worst famistudio_update tick" in t and "3006" in t for t in text)
    assert any(t.strip() == "track item_jingle: 3006 of 3700 cycles at pattern 6, row 17" for t in text)


# ---------------------------------------------------------------------------------------------- Fade_Transition Doorways (task 9.6 part 4, R11.20)
TOUR = ROOT / "games" / "tour"


def doorway_row(text: str) -> str:
    return next(l for l in text.splitlines() if l.startswith("  Fade_Transition Doorways"))


def test_the_report_of_the_tour_lists_the_fade_transition_doorways_and_the_door_with_the_reason():
    rep, text = limit_report_for_project(TOUR)
    row = next(r for r in rep.rows if r.name == "Fade_Transition Doorways")
    assert row.used == 4 and row.pending == ""
    assert doorway_row("\n".join(text)) == (
        "  Fade_Transition Doorways                                             4  "
        "climb.up to arrival (Room climb is in Area Meadow and Room arrival is in Area Canyon); "
        "arrival.down to climb (Room arrival is in Area Canyon and Room climb is in Area Meadow); "
        "corridor.gate to vault (a Door always fades (R11.22)); "
        "vault.gate to corridor (a Door always fades (R11.22))")


def test_a_project_without_fade_transitions_reports_none_and_a_project_that_fails_the_graph_checks_reports_not_available():
    assert doorway_row("\n".join(limit_report_for_project(TEMPLATE)[1])) == "  Fade_Transition Doorways                                             0  none"
    assert "not yet available (the Rooms did not pass the graph checks, design 2.2 stage 3, R11.20)" in doorway_row("\n".join(limit_report_for_project(FIXTURE)[1]))
    assert doorway_row("\n".join(format_report(compute_report({}, {})))).endswith("not yet available (the Rooms did not pass the graph checks, design 2.2 stage 3, R11.20)")

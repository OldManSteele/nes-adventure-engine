"""Task 12.4 part A: the Build_Tool side of the game flow (R51.7, R51.13, R45.25, R47; design 5.21).
The range and the missing text Config_Errors of R51.13 are cases of test_schemas.py (start-lives-*, physics-ready-*, physics-game-over-*, physics-idle-*, physics-scroll-step-*, text-*-missing). Here: the
constants of config_generated.h (START_LIVES, the ready, game over, title idle and scroll step times, FLOW_LIVES_COL, START_ABILITIES), the Title_Safe_Area width check of the flow texts, the rows of flow_rows.s
that flow_screen.c copies, and that a project without the flow option builds the same files as before.
Part B: the story lines (flow_story: line breaks, the Title_Safe_Area and font Config_Errors of a --flow build, FLOW_STORY_LINES, the rows in data bank 1), the Starting_State constants START_ROOM, START_X and
START_Y, and the cursor glyph ">" that only the --flow ROM gets at Tile 30 of the HUD font."""
import re
from pathlib import Path
import pytest
from nesbuild.build import BuildContext, stage_load
from nesbuild.codegen import (FLOW_CURSOR_TILE, FLOW_ROWS_NAME, FLOW_STORY_MAX, HEADER_NAME, flow_rows, flow_story, flow_texts, format_flow_rows, generate)
from nesbuild.diagnostics import ErrorList
from test_codegen import FIXTURE, defines, load
@pytest.fixture(scope="module")
def game() -> BuildContext:
    return load(FIXTURE)
def texts(game, **over):
    models = dict(game.models)
    models["text.yaml"] = {**game.models["text.yaml"], **over}
    return models
def test_the_header_has_the_starting_lives_and_the_flow_times(game):
    d = defines(generate(game.models, game.rooms)[HEADER_NAME])
    assert d["START_LIVES"] == 3 and d["CFG_READY_FRAMES"] == 180 and d["CFG_GAME_OVER_FRAMES"] == 240 and d["CFG_TITLE_IDLE_FRAMES"] == 900 and d["CFG_STORY_SCROLL_STEP"] == 2
    assert d["START_ABILITIES"] == 0
def test_the_starting_lives_and_the_times_follow_the_files(game):
    models = dict(game.models)
    models["starting_state.yaml"] = {**game.models["starting_state.yaml"], "lives": 7}
    models["physics.yaml"] = {**game.models["physics.yaml"], "ready_frames": 61, "game_over_frames": 599, "title_idle_frames": 301, "story_scroll_step": 8}
    d = defines(generate(models, game.rooms)[HEADER_NAME])
    assert (d["START_LIVES"], d["CFG_READY_FRAMES"], d["CFG_GAME_OVER_FRAMES"], d["CFG_TITLE_IDLE_FRAMES"], d["CFG_STORY_SCROLL_STEP"]) == (7, 61, 599, 301, 8)
def test_the_rows_are_centred_in_the_font_tiles_with_the_cursor_two_columns_before_the_menu_labels(game):
    t = flow_texts(game.models)
    rows, digit_col = flow_rows(t)
    assert len(rows) == 11 and all(len(r) == 32 for r in rows)
    def tiles(text, col):
        r = bytearray(32)
        for i, ch in enumerate(text):
            r[col + i] = ord(ch) - 32
        return bytearray(r)
    assert rows[0] == bytes(32)
    assert rows[1] == tiles(t["ready"], (32 - len(t["ready"])) // 2) and rows[2] == tiles(t["game_over"], (32 - len(t["game_over"])) // 2)
    lives = f"{t['lives']} 0"
    assert rows[3] == tiles(lives, (32 - len(lives)) // 2) and rows[3][digit_col] == ord("0") - 32 and digit_col == (32 - len(lives)) // 2 + len(lives) - 1
    col = (32 - max(len(t["continue"]), len(t["end"]))) // 2
    off_c, on_c = tiles(t["continue"], col), tiles(t["continue"], col)
    on_c[col - 2] = FLOW_CURSOR_TILE
    assert rows[4] == off_c and rows[5] == on_c
    assert rows[7][col - 2] == FLOW_CURSOR_TILE and rows[6][col - 2] == 0
    assert rows[8] == tiles(t["title"], (32 - len(t["title"])) // 2) and rows[9] == b"\xff" * 8 + bytes(24)
    assert rows[10] == tiles("PRESS START", (32 - 11) // 2)                    # part B: the title's second line
    for r in [*rows[:9], rows[10]]:                                              # R45.25: pixels 16 to 239 across
        used = [c for c, v in enumerate(r) if v]
        assert not used or (min(used) >= 2 and max(used) <= 29)
def test_flow_rows_s_is_the_assembler_file_of_the_rows(game):
    text = generate(game.models, game.rooms)[FLOW_ROWS_NAME]
    assert text.startswith("; flow_rows.s: generated") and ".export _flow_rows" in text and '.segment "BANK2"' in text and "_flow_rows:" in text
    text = text.split("_flow_story:")[0]                                       # the rows of bank 2; the story rows of bank 1 follow
    bytes_ = [int(x) for line in text.splitlines() if line.startswith("    .byte") for x in line.split(".byte")[1].split(",")]
    rows, _ = flow_rows(flow_texts(game.models))
    assert bytes(bytes_) == b"".join(rows)
@pytest.mark.parametrize("key,screen,width", [("title", "the title screen", 28), ("ready", "the Ready_Screen", 28), ("game_over", "the Game Over screen", 28),
                                              ("continue", "the Game Over screen", 24), ("end", "the Game Over screen", 24), ("lives", "the Ready_Screen", 20)])
def test_a_text_wider_than_its_screen_is_a_config_error_naming_the_key_and_the_screen(game, key, screen, width):
    errors = ErrorList()
    flow_texts(texts(game, **{key: "A" * width}), errors)
    assert not errors.items                                         # exactly as wide as allowed
    flow_texts(texts(game, **{key: "A" * (width + 1)}), errors)
    (e,) = errors.errors
    assert e.file == "config/text.yaml" and e.field == key and screen in e.expected and f"at most {width}" in e.expected and f"{width + 1} characters" in e.found
def test_a_character_the_font_does_not_draw_is_a_config_error_naming_the_key(game):
    errors = ErrorList()
    flow_texts(texts(game, ready="get ready!"), errors)
    (e,) = errors.errors
    assert e.field == "ready" and "not in the font" in e.found and "!" in e.found
def test_a_menu_label_leaves_room_for_the_cursor_inside_the_title_safe_area(game):
    rows, _ = flow_rows(flow_texts(texts(game, **{"continue": "A" * 24, "end": "B" * 24})))
    assert rows[5][2] == FLOW_CURSOR_TILE and rows[5][4] == ord("A") - 32 and rows[4][27] == ord("A") - 32 and rows[4][28] == 0
def test_the_flow_option_needs_a_project_with_items(tmp_path):
    import io
    import shutil
    from nesbuild.build import build_project
    game = tmp_path / "game"
    shutil.copytree(Path(__file__).resolve().parents[2] / "games" / "combat_world", game)
    (game / "config" / "items.yaml").unlink(missing_ok=True)
    err = io.StringIO()
    assert build_project(game, tmp_path / "build", flow=True, out=io.StringIO(), err=err) != 0
    assert "items.yaml" in err.getvalue()

# ------------------------------------------------------------------------------------------------ part B
def test_the_story_is_split_at_its_line_breaks_and_its_lines_are_counted_in_the_header(game):
    models = texts(game, story="ONE\nTWO LINES\n\nFOUR\n")
    assert flow_story(models) == ["ONE", "TWO LINES", "", "FOUR"]
    d = defines(generate(models, game.rooms)[HEADER_NAME])
    assert d["FLOW_STORY_LINES"] == 4
def test_no_story_text_gives_no_story_lines(game):
    models = dict(game.models)
    models["text.yaml"] = {k: v for k, v in game.models["text.yaml"].items() if k != "story"}
    assert flow_story(models) == [] and defines(generate(models, game.rooms)[HEADER_NAME])["FLOW_STORY_LINES"] == 0
def test_the_story_rows_are_in_data_bank_1_after_the_attribute_row(game):
    text = format_flow_rows(flow_texts(game.models), ["AB", "", "C D"])
    story = text.split("_flow_story:")[1]
    assert '.segment "BANK1"' in text.split("_flow_story:")[0].splitlines()[-1] and ".export _flow_rows, _flow_story" in text
    rows = [bytes(int(x) for x in line.split(".byte")[1].split(",")) for line in story.splitlines() if line.startswith("    .byte")]
    assert rows[0] == b"\xff" * 8 + bytes(24) and len(rows) == 4
    assert rows[1][15:17] == bytes([33, 34]) and rows[2] == bytes(32) and rows[3][14:17] == bytes([35, 0, 36])
def test_a_story_line_wider_than_the_title_safe_area_or_outside_the_font_or_too_many_lines_is_a_config_error(game):
    errors = ErrorList()
    flow_story(texts(game, story="A" * 28 + "\nOK"), errors)
    assert not errors.items
    flow_story(texts(game, story="OK\n" + "A" * 29), errors)
    (e,) = errors.errors
    assert e.file == "config/text.yaml" and e.field == "story" and "line 2" in e.expected and "Story_Scroll" in e.expected and "29 characters" in e.found
    errors = ErrorList()
    flow_story(texts(game, story="Long ago!"), errors)
    (e,) = errors.errors
    assert "not in the font" in e.found and "!" in e.found and "o" in e.found
    errors = ErrorList()
    flow_story(texts(game, story="\n".join(["A"] * (FLOW_STORY_MAX + 1))), errors)
    (e,) = errors.errors
    assert f"at most {FLOW_STORY_MAX} lines" in e.expected
def test_the_header_has_the_room_and_entry_of_the_starting_state(game):
    d = defines(generate(game.models, game.rooms)[HEADER_NAME])
    st = game.models["starting_state.yaml"]
    order = [r for a in game.models["areas.yaml"]["areas"] for r in a["rooms"]]
    assert (d["START_ROOM"], d["START_X"], d["START_Y"]) == (order.index(st["room"]), st["entry_x"], st["entry_y"])
def test_only_the_flow_rom_gets_the_cursor_glyph_at_tile_30_and_a_glyph_of_the_game_is_kept():
    from nesbuild.rom import FLOW_CURSOR_GLYPH, with_flow_cursor
    blank = bytes(16 * 30) + bytes(8) + b"\xff" * 8 + bytes(16 * 97)
    got = with_flow_cursor(blank)
    assert len(got) == len(blank) and got[30 * 16:30 * 16 + 16] == FLOW_CURSOR_GLYPH + b"\xff" * 8
    assert got[:30 * 16] == blank[:30 * 16] and got[31 * 16:] == blank[31 * 16:]
    assert FLOW_CURSOR_TILE == ord(">") - 32
    own = bytearray(blank)
    own[30 * 16] = 0x18
    assert with_flow_cursor(bytes(own)) == bytes(own)
def test_the_flow_build_story_check_and_the_cursor_in_the_rom(tmp_path):
    import io
    import shutil
    from nesbuild.build import build_project
    from nesbuild.rom import FLOW_CURSOR_GLYPH
    src = Path(__file__).resolve().parents[2] / "games" / "checkpoint_world"
    game = tmp_path / "checkpoint_world"
    shutil.copytree(src, game)
    assert build_project(game, tmp_path / "build", flow=True, out=io.StringIO(), err=io.StringIO()) == 0
    font = (tmp_path / "build" / "checkpoint_world-flow" / "data" / "hud_chr.bin").read_bytes()
    assert font[30 * 16:30 * 16 + 8] == FLOW_CURSOR_GLYPH
    assert build_project(game, tmp_path / "build", combat_world=True, boss=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert (tmp_path / "build" / "checkpoint_world-boss" / "data" / "hud_chr.bin").read_bytes()[30 * 16:30 * 16 + 8] == bytes(8)    # the other ROMs keep the font as it was
    text = (game / "config" / "text.yaml").read_text().replace("FIND THE LASSO", "find the lasso")
    (game / "config" / "text.yaml").write_text(text)
    err = io.StringIO()
    assert build_project(game, tmp_path / "build", flow=True, out=io.StringIO(), err=err) != 0
    assert "story" in err.getvalue() and "Story_Scroll" in err.getvalue()
    assert build_project(game, tmp_path / "build", combat_world=True, boss=True, out=io.StringIO(), err=io.StringIO()) == 0     # only the flow ROM draws the story

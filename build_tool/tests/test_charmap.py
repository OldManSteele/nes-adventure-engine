"""Task 13.5 part B: the character map and the one text conversion (R47.2, R47.3; docs/spec-proposals/text-13-5.md decision 3).
Host tests only: no ROM is built. The pins of the ROMs whose generated data goes through the conversion are in the *_build.py tests."""
import shutil
from pathlib import Path
import pytest
from nesbuild import charmap as cm
from nesbuild.build import BuildContext, stage_load
from nesbuild.codegen import area_names, flow_rows, flow_story, flow_texts, format_flow_rows
from nesbuild.diagnostics import ConfigErrors, ErrorList
from nesbuild.message_text import check_message_texts, format_message_text
from nesbuild.yamlload import load_yaml_text

FIXTURE = Path(__file__).parent / "fixtures" / "schema" / "valid_game"
OLD_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ")      # the font rule before task 13.5 part B (hard-coded in codegen.py and hud.py)


def load(tmp_path, charmap_text=None, text_edit=None):
    dst = tmp_path / "game"
    shutil.copytree(FIXTURE, dst)
    (dst / "config" / "charmap.yaml").unlink()      # the fixture holds the default map written out; a test gives its own file or none
    if charmap_text is not None:
        (dst / "config" / "charmap.yaml").write_text(charmap_text)
    if text_edit:
        p = dst / "config" / "text.yaml"
        p.write_text(p.read_text() + text_edit)
    ctx = BuildContext(project=dst, out_dir=tmp_path / "out")
    try:
        stage_load(ctx)
        return ctx, []
    except ConfigErrors as e:
        return ctx, [x.format() for x in e.errors]


def test_default_map_is_the_old_rule_for_every_character_the_old_code_accepted():
    for n in range(0x300):
        c = chr(n)
        assert (c in cm.DEFAULT_CHARMAP) == (c in OLD_CHARS)
    assert all(cm.DEFAULT_CHARMAP[c] == ord(c) - 32 for c in OLD_CHARS)
    models = {}
    assert cm.charmap_of(models) == cm.DEFAULT_CHARMAP
    text = "".join(sorted(OLD_CHARS))
    assert cm.text_to_tiles(text, "k", "config/text.yaml") == [ord(c) - 32 for c in text]


def test_default_output_is_byte_identical_to_the_old_code():
    models = {"text.yaml": {"strings": {"a.b": "DOOR LOCKED", "all": "".join(sorted(OLD_CHARS))}}}
    text = format_message_text(models)
    for word in ("DOOR LOCKED", "".join(sorted(OLD_CHARS))):
        assert f"    .byte {len(word)}, " + ", ".join(str(ord(c) - 32) for c in word) + "\n" in text
    texts = {"title": "MY GAME", "ready": "GET READY", "game_over": "GAME OVER", "continue": "CONTINUE", "end": "END", "lives": "LIVES"}
    rows, col = flow_rows(texts)
    assert rows[1][(32 - 9) // 2:(32 - 9) // 2 + 9] == bytes(ord(c) - 32 for c in "GET READY")
    assert format_flow_rows(texts, ["ONE", "TWO 2"]) == format_flow_rows(texts, ["ONE", "TWO 2"], cm.charmap_of({}))


def test_an_unmapped_character_names_file_key_and_character():
    errors = ErrorList()
    tiles = cm.text_to_tiles("AB?", "strings.door", "config/text.yaml", errors=errors, line=7)
    assert tiles == [33, 34, 0]
    [e] = errors.errors
    assert e.format() == "config/text.yaml:7: strings.door: expected a character that the character map has a Tile for (R47.3), found \"AB?\": '?' is not in the character map"
    with pytest.raises(cm.CharmapError) as exc:
        cm.text_to_tiles("a", "strings.x", "config/text.yaml")
    assert "config/text.yaml" in str(exc.value) and "strings.x" in str(exc.value) and "'a'" in str(exc.value)


def test_an_unmapped_character_in_strings_is_a_config_error_with_file_key_and_character():
    models = {"text.yaml": {"strings": {"door": "no way"}}}
    errors = ErrorList()
    check_message_texts(models, errors)
    assert errors.errors and all("config/text.yaml" in e.format() and "strings.door" in e.format() for e in errors.errors)
    assert "'n'" in errors.errors[0].format()
def test_a_custom_charmap_changes_the_tiles(tmp_path):
    ctx, errors = load(tmp_path, 'characters:\n  "!": 60\nranges:\n  - {first: "A", last: "Z", tile: 100}\n  - {first: "0", last: "9", tile: 16}\n  - {first: " ", last: " ", tile: 0}\n')
    assert errors == []
    cmap = cm.charmap_of(ctx.models)
    assert cmap["A"] == 100 and cmap["Z"] == 125 and cmap["!"] == 60 and cmap["5"] == 21 and cmap[" "] == 0
    assert cm.text_to_tiles("AZ!", "k", "f", cmap) == [100, 125, 60]
    models = {**ctx.models, "text.yaml": {"strings": {"hi": "A!"}}}
    assert "    .byte 2, 100, 60\n" in format_message_text(models)
    rows, _ = flow_rows({"title": "T", "ready": "A", "game_over": "B", "continue": "C", "end": "D", "lives": "L"}, cmap)
    assert rows[1][15] == 100
    assert "?" not in cmap and "a" not in cmap


def test_a_charmap_without_a_character_rejects_it_in_every_text(tmp_path):
    ctx, errors = load(tmp_path, 'ranges:\n  - {first: "A", last: "F", tile: 33}\n  - {first: " ", last: " ", tile: 0}\n')
    assert errors == []
    models = ctx.models
    errors = ErrorList()
    flow_texts(models, errors)
    flow_story(models, errors)
    area_names(models, errors)
    shown = [e.format() for e in errors.errors]
    assert any(s.startswith("config/text.yaml") and ": title: " in s for s in shown)
    assert any(": story: " in s for s in shown)
    assert any(": areas[Frontier Town]: " in s for s in shown)
    assert all("config/charmap.yaml" in s for s in shown)


@pytest.mark.parametrize("text,needle", [
    ("characters:\n  AB: 1\n", "characters"),                                             # a key of two characters
    ("characters:\n  A: 256\n", "characters"),                                            # a Tile above 255
    ("characters:\n  A: x\n", "characters"),                                              # not a number
    ("ranges:\n  - {first: Z, last: A, tile: 1}\n", "ranges[0]: expected last at or after first"),
    ("ranges:\n  - {first: A, last: Z, tile: 250}\n", "ranges[0]: expected Tiles that end at 255 or less"),
    ("ranges:\n  - {first: A, last: C, tile: 1}\n  - {first: C, last: D, tile: 9}\n", "ranges[1]: expected every character mapped once"),
    ("ranges:\n  - {first: A, tile: 1}\n", "last"),                                      # a field missing
    ("extra: 1\n", "extra"),                                                              # an unknown key
    ("- 1\n", "config/charmap.yaml"),                                                     # not a mapping
])
def test_a_bad_charmap_file_is_a_config_error(tmp_path, text, needle):
    _, errors = load(tmp_path, text)
    assert errors, text
    assert all(e.startswith("config/charmap.yaml:") for e in errors)
    assert any(needle in e for e in errors)


def test_the_charmap_has_a_schema_and_is_no_longer_exempt():
    from nesbuild.validate import FILES_WITHOUT_SCHEMA
    from nesbuild.schema import load_schemas
    assert "charmap" not in FILES_WITHOUT_SCHEMA and "charmap" in load_schemas().schemas


def test_the_fixture_charmap_is_the_default_map(tmp_path):
    dst = tmp_path / "game"
    shutil.copytree(FIXTURE, dst)
    ctx = BuildContext(project=dst, out_dir=tmp_path / "out")
    stage_load(ctx)
    assert cm.charmap_of(ctx.models) == cm.DEFAULT_CHARMAP


def test_an_absent_file_is_the_default_map_and_no_warning(tmp_path):
    ctx, errors = load(tmp_path)
    assert errors == [] and "charmap.yaml" not in ctx.models
    assert cm.charmap_of(ctx.models) == cm.DEFAULT_CHARMAP

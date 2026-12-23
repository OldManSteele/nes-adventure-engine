"""Task 13.5 part C: the `strings` text table and the Title_Safe_Area check (R45.25, R47.3; docs/spec-proposals/text-13-5.md decisions 1, 4, 6, 9). Host tests only."""
import pytest
from nesbuild.abilities import decode_ability_table, emit_ability_table, message_keys
from nesbuild.build import BuildContext
from nesbuild.diagnostics import ConfigErrors, ErrorList
from nesbuild.message_text import MAX_LINES, TITLE_SAFE_TILES, check_message_texts, format_message_text, text_keys, write_message_text

# the font rule written out in the test, independent of charmap.py: Tile = ASCII code - 32 for A to Z, 0 to 9 and the space
def tiles(s):
    return [ord(c) - 32 for c in s]


def models(strings, abilities=(("dash", 1, "zeta"),), bosses=(("Ogre", "alpha"),)):
    return {"text.yaml": {"strings": dict(strings)},
            "abilities.yaml": {"abilities": [{"name": n, "id": i, "effect": "extra_jump", "message": m} for n, i, m in abilities]},
            "bosses.yaml": {"bosses": [{"name": n, "title_card": t} for n, t in bosses]}}


STRINGS = {"zeta": "YOU FOUND THE BOOTS", "alpha": "OGRE\nTHE TERRIBLE", "mid": "UNUSED"}


def errs(m):
    e = ErrorList()
    check_message_texts(m, e)
    return e.errors


def test_the_index_is_the_file_order_and_the_old_sorted_rule_stays_the_default():
    m = models(STRINGS)
    assert text_keys(m) == ["zeta", "alpha", "mid"]
    assert message_keys(m) == ["alpha", "mid", "zeta"]
    assert decode_ability_table(emit_ability_table(m))[0][2] == 2          # sorted: unchanged bytes
    assert decode_ability_table(emit_ability_table(m, file_order=True))[0][2] == 0
    assert message_keys(m, file_order=True) == text_keys(m)


def test_the_table_bytes_are_the_tiles_of_the_independent_conversion():
    s = format_message_text(models(STRINGS))
    assert "msg_text_count: .byte 3" in s
    assert "    .addr msg_text_0\n    .addr msg_text_1\n    .addr msg_text_2" in s
    body = s.split("msg_text_0:")[1]
    assert f"    .byte 1\n    .byte 19, {', '.join(map(str, tiles('YOU FOUND THE BOOTS')))}\n" in body
    two = f"    .byte 2\n    .byte 4, {', '.join(map(str, tiles('OGRE')))}\n    .byte 12, {', '.join(map(str, tiles('THE TERRIBLE')))}\n"
    assert two in body


def test_a_custom_charmap_changes_the_tiles():
    m = models({"zeta": "AB", "alpha": "A"})
    m["charmap.yaml"] = {"characters": {"A": 200, "B": 7}}
    assert "    .byte 2, 200, 7" in format_message_text(m)


def test_a_too_wide_line_is_rejected_with_file_key_and_width():
    e = errs(models({"zeta": "A" * 29, "alpha": "OK"}))
    assert len(e) == 1
    t = str(e[0])
    assert "config/text.yaml" in t and "strings.zeta" in t and "29 Tiles wide" in t and "28" in t


def test_too_many_lines_are_rejected_with_the_line_count():
    e = errs(models({"zeta": "A\nB\nC\nD", "alpha": "OK"}))
    assert len(e) == 1 and "strings.zeta" in str(e[0]) and "4 lines" in str(e[0])


def test_a_boss_title_card_is_checked_too():
    e = errs(models({"zeta": "OK", "alpha": "B" * 30}))
    assert len(e) == 1 and "strings.alpha" in str(e[0]) and "Boss Ogre" in str(e[0])


def test_texts_at_the_limit_are_accepted():
    assert errs(models({"zeta": "\n".join(["A" * TITLE_SAFE_TILES] * MAX_LINES) + "\n\n", "alpha": "OK"})) == []


def test_an_unused_text_has_no_size_limit_but_its_characters_are_checked():
    assert errs(models({"zeta": "OK", "alpha": "OK", "mid": "A" * 40})) == []
    e = errs(models({"zeta": "OK", "alpha": "OK", "mid": "low"}))
    assert len(e) == 1 and "strings.mid" in str(e[0]) and "'l'" in e[0].found


def test_an_unmapped_character_in_a_used_text_goes_through_the_charmap_check():
    e = errs(models({"zeta": "HI!", "alpha": "OK"}))
    assert len(e) == 1 and "strings.zeta" in str(e[0]) and "'!'" in e[0].found


def test_nothing_is_written_without_the_flag(tmp_path):
    assert write_message_text(models(STRINGS), tmp_path / "g", False) is False
    assert not (tmp_path / "g").exists()
    assert BuildContext(project=tmp_path, out_dir=tmp_path).message is False


def test_the_files_are_written_with_the_flag_and_not_when_a_text_is_refused(tmp_path):
    assert write_message_text(models(STRINGS), tmp_path / "g", True) is True
    assert (tmp_path / "g" / "message_text.s").read_text() == format_message_text(models(STRINGS))
    assert "#define MSG_TEXT_COUNT 3" in (tmp_path / "g" / "message_text.h").read_text()
    bad = models({"zeta": "A" * 29, "alpha": "OK"})
    with pytest.raises(ConfigErrors):
        write_message_text(bad, tmp_path / "h", True)
    assert not (tmp_path / "h").exists()
def test_the_popup_copy_is_a_second_table_in_its_own_segment_and_the_default_is_unchanged():
    """Task 15 part B7: --popup has message.c (bank 8) and popup.c (bank 7) in the same CPU window, so each reads its own table (msg_text_* and pop_text_*)."""
    m = models(STRINGS)
    plain = format_message_text(m, "BANK8")
    both = format_message_text(m, "BANK8", "BANK7")
    assert both.startswith(plain) and "pop_text" not in plain
    head, copy = both.split('.segment "BANK7"')
    assert '.segment "BANK8"' in head and "msg_text_ptr" in head
    assert "pop_text_count: .byte 3" in copy and "pop_text_2:" in copy and "msg_text" not in copy
    assert [l for l in copy.splitlines() if l.startswith("    .byte")] == [l for l in head.splitlines() if l.startswith("    .byte")]

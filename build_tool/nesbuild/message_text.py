"""The `strings` text table of the Message_Screen (task 13.5 part C; R45.25, R47.2, R47.3, R39.4, design 5.13, 3.5; docs/spec-proposals/text-13-5.md decisions 1, 4, 6, 9).
Written only when the build has `ctx.message` (the future `--message` option, `-D MESSAGES`), so no other ROM changes.
Index rule: the id of a text is its position in the file order of `strings` in text.yaml ; the Ability `message` id and the Boss `title_card` index are that position.
A text is up to MAX_LINES lines of TITLE_SAFE_TILES characters, split at explicit line breaks ("\\n"; trailing blank lines dropped, the story rule); the Title_Safe_Area is 28 Tiles wide, tile rows 3 to 26.
`message_text.s` (segment MESSAGE_SEGMENT): `msg_text_count`, `msg_text_ptr` (one word a text), and each text as a line count byte, then each line as a length byte and its font Tiles.
`message_text.h`: the count and the limits for the Engine."""
from __future__ import annotations
from pathlib import Path
from typing import Any, Mapping
from .abilities import _line
from .charmap import charmap_of, text_to_tiles, unmapped, words
from .diagnostics import ErrorList
from .sprites import _by_name

TEXT_FILE = "config/text.yaml"
TITLE_SAFE_TILES = 28           # pixels 16 to 239 (R45.25)
TITLE_SAFE_FIRST_ROW, TITLE_SAFE_LAST_ROW = 3, 26
POPUP_TEXT_TILES = 26           # task 15A.2: the Message_Popup text columns 3 to 28 inside the border (docs/spec-proposals/popup-border-15a.md)
MAX_LINES = 3                   # decision 4 (the rows 3 to 26 hold 24)
MESSAGE_SEGMENT = "BANK4"
SYMBOLS = ("msg_text_count", "msg_text_ptr")


def text_keys(models: Mapping[str, Any]) -> list[str]:
    """The keys of `strings` in the file order: the index of a text in the table."""
    return [str(k) for k in ((models.get("text.yaml") or {}).get("strings") or {})]


def text_lines(value: Any) -> list[str]:
    """The lines of a text: split at line breaks, trailing blank lines dropped (the story rule)."""
    return str(value).rstrip("\n").split("\n")


def used_texts(models: Mapping[str, Any]) -> dict[str, str]:
    """The `strings` keys that a full-screen display shows, each with who uses it: the `message` of an Ability, the `title_card` of a Boss."""
    used: dict[str, str] = {}
    for name, a in sorted(_by_name(models, "abilities", "abilities").items()):
        if a.get("message") is not None:
            used.setdefault(str(a["message"]), f"the message of Ability {a.get('name', name)}")
    for name, b in sorted(_by_name(models, "bosses", "bosses").items()):
        if b.get("title_card") is not None:
            used.setdefault(str(b["title_card"]), f"the title card of Boss {b.get('name', name)}")
    return used


def check_message_texts(models: Mapping[str, Any], errors: ErrorList, popup: bool = False, popup_used: bool = False) -> None:
    """R45.25 and R47.3. Every text of `strings` goes through the character map (an unmapped character: Config_Error naming file, key and character). A text that an Ability message or a
    Boss title card uses is also at most MAX_LINES lines of TITLE_SAFE_TILES characters; the Config_Error names file, key, and the width or the line count."""
    strings = (models.get("text.yaml") or {}).get("strings") or {}
    lines_of = getattr(strings, "key_lines", {})
    cmap = charmap_of(models)
    used = used_texts(models)
    for key in text_keys(models):
        line_no = lines_of.get(key, 1)
        path = f"strings.{key}"
        rows = text_lines(strings[key])
        for row in rows:
            one = ErrorList()
            text_to_tiles(row, path, TEXT_FILE, cmap, one, line_no)
            errors.items.extend(one.errors[:1])        # one Config_Error for a line, naming its first unmapped character
        if popup or (popup_used and key in used):       # task 15A.2: the popup shows every text of `strings` in the probe (it cycles through them), the texts in use in a game ROM that links it, inside its border
            for n, row in enumerate(rows, 1):
                if len(row) > POPUP_TEXT_TILES:
                    errors.add_text(TEXT_FILE, line_no, path, f"line {n} of at most {POPUP_TEXT_TILES} Tiles, inside the border of the Message_Popup (R45.25)", f'"{row}" is {len(row)} Tiles wide')
        if key not in used:
            continue
        for n, row in enumerate(rows, 1):
            if len(row) > TITLE_SAFE_TILES:
                errors.add_text(TEXT_FILE, line_no, path, f"line {n} of at most {TITLE_SAFE_TILES} Tiles, inside the Title_Safe_Area ({used[key]}, R45.25)", f'"{row}" is {len(row)} Tiles wide')
        if len(rows) > MAX_LINES:
            errors.add_text(TEXT_FILE, line_no, path, f"at most {MAX_LINES} lines of {TITLE_SAFE_TILES} Tiles ({used[key]}, R45.25)", f"{len(rows)} lines")


def format_message_text(models: Mapping[str, Any], segment: str = MESSAGE_SEGMENT, copy_segment: str | None = None) -> str:
    """The assembler file `message_text.s`. Texts that `check_message_texts` refused must not reach this function."""
    strings = (models.get("text.yaml") or {}).get("strings") or {}
    keys = text_keys(models)
    cmap = charmap_of(models)
    out = ["; message_text.s: generated by the Build_Tool (task 13.5 part C). Do not edit. The `strings` of config/text.yaml: a line count, then each line as a length byte and its font Tiles.",
           f".export {', '.join(SYMBOLS)}, {', '.join('_' + n for n in SYMBOLS)}", f'.segment "{segment}"', f"msg_text_count: .byte {len(keys)}", "msg_text_ptr:"]
    out += [f"    .addr msg_text_{i}" for i in range(len(keys))] or ["    .addr 0"]
    out += [f"{('_' + n)} = {n}" for n in SYMBOLS]           # the C names (task 13.5 part F: message.c reads the table)
    for i, key in enumerate(keys):
        rows = text_lines(strings[key])
        out.append(f"msg_text_{i}:                    ; {key}")
        out.append(f"    .byte {len(rows)}")
        for row in rows:
            tiles = ", ".join(str(t) for t in text_to_tiles(row, f"strings.{key}", TEXT_FILE, cmap))
            out.append(f"    .byte {len(row)}" + (f", {tiles}" if row else ""))
    if copy_segment:    # task 15 part B7: the --popup ROM has message.c in bank 8 and popup.c in bank 7; both run in the $8000 window and cannot read each other's bank, so popup.c reads its own copy (pop_text_*)
        from .studies import popup_source, popup_texts, studies_of
        extra = len(popup_texts(models)) if studies_of(models) else 0      # task 28.9: the Teleport_Menu texts follow the `strings` (ids len(keys) and up); none without studies
        out += [f'.segment "{copy_segment}"', ".export pop_text_count, pop_text_ptr, _pop_text_count, _pop_text_ptr", f"pop_text_count: .byte {len(keys) + extra}", "pop_text_ptr:"]
        out += [f"    .addr pop_text_{i}" for i in range(len(keys) + extra)] or ["    .addr 0"]
        out += ["_pop_text_count = pop_text_count", "_pop_text_ptr = pop_text_ptr"]
        for i, key in enumerate(keys):
            rows = text_lines(strings[key])
            out.append(f"pop_text_{i}:                    ; {key}")
            out.append(f"    .byte {len(rows)}")
            for row in rows:
                tiles = ", ".join(str(t) for t in text_to_tiles(row, f"strings.{key}", TEXT_FILE, cmap))
                out.append(f"    .byte {len(row)}" + (f", {tiles}" if row else ""))
        if extra:
            out += popup_source(models)
    return "\n".join(out) + "\n"


def format_message_header(models: Mapping[str, Any]) -> str:
    return "\n".join(["/* message_text.h: generated by the Build_Tool (task 13.5 part C). Do not edit. */", "#ifndef MESSAGE_TEXT_H", "#define MESSAGE_TEXT_H",
                      f"#define MSG_TEXT_COUNT {len(text_keys(models))}", f"#define MSG_TEXT_MAX_LINES {MAX_LINES}", f"#define MSG_TEXT_WIDTH {TITLE_SAFE_TILES}",
                      "#endif"]) + "\n"


def write_message_text(models: Mapping[str, Any], out_dir: Path, message: bool, errors: ErrorList | None = None, segment: str = MESSAGE_SEGMENT, copy_segment: str | None = None) -> bool:
    """Check the texts and write `message_text.s` and `message_text.h` into `out_dir` only when `message` is set (the BuildContext flag). With `errors` the Config_Errors are
    recorded there and nothing is written when there are new ones; without it the first error list is raised by the caller's own check. Returns whether the files were written."""
    if not message:
        return False
    own = errors if errors is not None else ErrorList()
    before = len(own.errors)
    check_message_texts(models, own)
    if len(own.errors) > before:
        if errors is None:
            from .diagnostics import ConfigErrors
            raise ConfigErrors("pipeline", own.errors)
        return False
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "message_text.s").write_bytes(format_message_text(models, segment, copy_segment).encode("utf-8"))
    (out_dir / "message_text.h").write_bytes(format_message_header(models).encode("utf-8"))
    return True

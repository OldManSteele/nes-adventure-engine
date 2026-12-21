"""Area palettes and the HUD reservation (task 7.3; R3.14, R5.5, R45.12; design 4.2, 6.6).

`config/areas.yaml` gives each Area a backdrop color, three background palettes (0 to 2) and four Sprite_Palettes, each of
three NES colors 0 to 63. Background palette 3 and the 128-Tile HUD bank belong to the HUD_Band (R45.12, DR2), so an Area can
not define them. `check_areas` and `check_hud_reservation` report problems as Config_Errors; `areas_from_models` reads the
checked file; `emit_area_palettes` writes the bytes that task 7.4 packs into the `area_table`.

Layout of the emitted bytes (28 per Area). Each palette is 4 bytes: the backdrop color, then its three colors. The three
background palettes come first (PPU $3F00 to $3F0B), then the four sprite palettes (PPU $3F10 to $3F1F). The four bytes
$3F0C to $3F0F are not in the table: they are the HUD's, and the Engine never writes them for an Area (so a Fade_Transition
leaves the HUD alone, design 4.2). The backdrop byte is repeated at the start of every palette because the PPU reads it
there (the first entry of each sprite palette is transparent and mirrors the backdrop)."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .chrconv import png_to_chr
from .diagnostics import ErrorList, LDict

HUD_BACKGROUND_PALETTE = 3      # R45.12
BACKGROUND_PALETTES = 3         # an Area supplies palettes 0 to 2
SPRITE_PALETTES = 4
COLORS_PER_PALETTE = 3
MAX_NES_COLOR = 63
HUD_BANK_TILES = 128            # design 4.2, DR2: CHR bank R0 holds the HUD, and no Area can use it
AREA_BANK_TILES = 256           # the Area's own background pair of banks (R0 and R1 of the Area, 2 x 128 Tiles)
AREA_PALETTE_BYTES = 4 * (BACKGROUND_PALETTES + SPRITE_PALETTES)
FILE = "config/areas.yaml"
METATILES_FILE = "config/metatiles.yaml"

Palette = tuple[int, int, int]


@dataclass(frozen=True)
class AreaPalettes:
    name: str
    backdrop: int
    background: tuple[Palette, Palette, Palette]
    sprite: tuple[Palette, Palette, Palette, Palette]


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _item_line(items, i: int, default: int) -> int:
    lines = getattr(items, "item_lines", None)
    return lines[i] if lines and i < len(lines) else default


def _check_color(value, line: int, field: str, errors: ErrorList, file: str) -> None:
    if _is_int(value) and 0 <= value <= MAX_NES_COLOR:
        return
    errors.add(file, line, field, f"a NES color from 0 to {MAX_NES_COLOR}", value)


def _check_palette_list(area: LDict, key: str, name: str, count: int, errors: ErrorList, file: str) -> None:
    palettes = area.get(key)
    if not isinstance(palettes, list):
        return                                      # a missing or mistyped list is the Schema check's error
    base = f"areas[{name}].{key}"
    for i, pal in enumerate(palettes):
        if i >= count:
            break
        if not isinstance(pal, list):
            continue
        line = _item_line(palettes, i, area.key_lines.get(key, area.line))
        for j, value in enumerate(pal):
            _check_color(value, _item_line(pal, j, line), f"{base}[{i}][{j}]", errors, file)


def check_areas(data: LDict, errors: ErrorList, file: str = FILE) -> None:
    """The color values of every Area (R3.14): the backdrop, the three background palettes and the four Sprite_Palettes.
    An error names the file, the Area, the palette (its list and index) and the value. Background palette 3 is the HUD's
    (R45.12): a fourth background palette is an error that says so."""
    areas = data.get("areas") if isinstance(data, dict) else None
    if not isinstance(areas, list):
        return
    for i, area in enumerate(areas):
        if not isinstance(area, dict):
            continue
        name = area.get("name") if isinstance(area.get("name"), str) else f"#{i}"
        if "backdrop" in area:
            _check_color(area["backdrop"], area.key_lines.get("backdrop", area.line), f"areas[{name}].backdrop", errors, file)
        _check_palette_list(area, "background_palettes", name, BACKGROUND_PALETTES, errors, file)
        _check_palette_list(area, "sprite_palettes", name, SPRITE_PALETTES, errors, file)
        bg = area.get("background_palettes")
        if isinstance(bg, list) and len(bg) > BACKGROUND_PALETTES:
            line = _item_line(bg, HUD_BACKGROUND_PALETTE, area.key_lines.get("background_palettes", area.line))
            errors.add_text(file, line, f"areas[{name}].background_palettes[{HUD_BACKGROUND_PALETTE}]",
                            "no entry (background palette 3 is reserved for the HUD_Band, R45.12)", "a fourth background palette")


def check_hud_reservation(models: dict[str, LDict], errors: ErrorList) -> None:
    """A Metatile may not use background palette 3 (R45.12): it is the HUD's, and an Area does not set its colors."""
    data = models.get("metatiles.yaml")
    entries = data.get("metatiles") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return
    for i, m in enumerate(entries):
        if isinstance(m, dict) and m.get("palette") == HUD_BACKGROUND_PALETTE:
            name = m.get("name") if isinstance(m.get("name"), str) else f"#{i}"
            errors.add_text(METATILES_FILE, m.key_lines.get("palette", m.line), f"metatiles[{name}].palette",
                            "an integer from 0 to 2 (background palette 3 is reserved for the HUD_Band, R45.12)",
                            str(HUD_BACKGROUND_PALETTE))


def area_tileset_chr(path: Path, project: Path, errors: ErrorList) -> bytes | None:
    """The CHR bytes of an Area's tileset PNG. An Area owns its pair of background banks (256 Tiles); the HUD bank (128 Tiles)
    is not part of it, so the HUD Tiles never come from an Area PNG (R45.12, DR2)."""
    return png_to_chr(path, project, errors, max_tiles=AREA_BANK_TILES)


ANIM_FRAME_PIXELS = (128, 64)       # R10.27: 16 x 8 Tiles, the Tiles 128 to 255 of a tileset
ANIM_BANK_BYTES = 2048              # one animation frame is a 2 KB CHR bank (128 Tiles)
def area_animation(area: LDict, project: Path, tileset: bytes | None, errors: ErrorList, file: str = FILE) -> list[bytes]:
    """Task 13A.13, R10.27 and R10.30: the CHR bytes (2 KB each) of the frames listed in an Area's `tile_animation`, after Tiles 128
    to 255 of its tileset. Every problem is a Config_Error naming `areas.yaml`, the Area and the field. An Area without the key,
    or with one that the Schema check already rejected, gives []. The number of files and `frame_time` are the Schema's checks
    (1 to 7 files, 1 to 255); the files, their size and colors, and the tileset's size are checked here."""
    from .chrconv import convert_indices, read_indexed_png
    from .diagnostics import display_path
    anim = area.get("tile_animation")
    name = area.get("name") if isinstance(area.get("name"), str) else "?"
    if not isinstance(anim, dict):
        return []
    frames = anim.get("frames")
    base = f"areas[{name}].tile_animation"
    line = anim.key_lines.get("frames", anim.line) if hasattr(anim, "key_lines") else 1
    if not isinstance(frames, list) or not 1 <= len(frames) <= 7 or not all(isinstance(f, str) and f for f in frames):
        return []
    ft = anim.get("frame_time")
    if not _is_int(ft) or not 1 <= ft <= 255:
        return []
    ok = True
    if tileset is not None and len(tileset) <= HUD_BANK_TILES * 16:
        errors.add_text(file, area.key_lines.get("tileset", area.line), f"areas[{name}].tileset",
                        f"more than {HUD_BANK_TILES} Tiles (Tiles 128 to 255 are the first animation frame, R10.27)", f"{len(tileset) // 16} Tiles")
        ok = False
    out: list[bytes] = []
    for i, f in enumerate(frames):
        field = f"{base}.frames[{i}]"
        fline = _item_line(frames, i, line)
        path = project / f
        if not path.is_file():
            errors.add_text(file, fline, field, "an existing PNG file", f"{f} does not exist")
            ok = False
            continue
        sub = ErrorList()
        img = read_indexed_png(path, project, sub)
        data = None
        if img is not None:
            if (img.width, img.height) != ANIM_FRAME_PIXELS:
                sub.add_text(f, 1, "size", f"{ANIM_FRAME_PIXELS[0]} x {ANIM_FRAME_PIXELS[1]} pixels (16 x 8 Tiles)", f"{img.width} x {img.height} pixels")
            else:
                data = convert_indices(img, display_path(path, project), sub)
        for e in sub.errors:
            errors.add_text(file, fline, field, e.expected, f"{e.found} ({f}: {e.field})")
        if data is None:
            ok = False
        else:
            out.append(data)
    return out if ok else []
def with_animation(tileset: bytes, frames: Sequence[bytes]) -> bytes:
    """The CHR bytes of an animated Area: the tileset padded to its two 2 KB banks, then one 2 KB bank per animation frame (R10.31).
    Frame 0 is the tileset's second bank, so the frame at index f (f >= 1) of `frames` sits at R0 + 2 + 2 x f."""
    return tileset.ljust(2 * ANIM_BANK_BYTES, b"\0") + b"".join(frames)
def areas_from_models(models: dict[str, LDict]) -> list[AreaPalettes]:
    """The palettes of every Area in the order of `areas.yaml` (the Area index, R5.8) from the checked file."""
    data = models.get("areas.yaml")
    if data is None:
        return []
    out = []
    for a in data["areas"]:
        out.append(AreaPalettes(a["name"], a["backdrop"], tuple(tuple(p) for p in a["background_palettes"]),
                                tuple(tuple(p) for p in a["sprite_palettes"])))
    return out


def emit_area_palettes(area: AreaPalettes) -> bytes:
    """The 28 palette bytes of one Area, in the layout described at the top of this file."""
    out = bytearray()
    for pal in (*area.background, *area.sprite):
        out.append(area.backdrop)
        out.extend(pal)
    assert len(out) == AREA_PALETTE_BYTES
    return bytes(out)


def decode_area_palettes(name: str, blob: bytes) -> AreaPalettes:
    """Read `emit_area_palettes` back (the round trip of R5.10)."""
    if len(blob) != AREA_PALETTE_BYTES:
        raise ValueError(f"an Area palette block is {AREA_PALETTE_BYTES} bytes")
    pals = [tuple(blob[i + 1:i + 4]) for i in range(0, AREA_PALETTE_BYTES, 4)]
    return AreaPalettes(name, blob[0], tuple(pals[:3]), tuple(pals[3:]))

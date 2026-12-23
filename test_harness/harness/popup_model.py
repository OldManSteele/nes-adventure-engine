"""A background-only model of the picture of the --popup probe ROM (task 15A.1; test_popup_probe.py).
From the 4,096 bytes of nametable memory ($2000 to $2FFF), the 32 palette bytes, the Camera, the CHR of the ROM file and the CHR banks R0 and R1 it works out which NES colour every pixel of the 256 x 240 picture
has: the HUD band (scanlines 0 to 31: nametable 0 rows 0 to 3, scroll 0, R0 = the HUD bank 0), then the Playfield from scanline 32 on (a Horizontal Room: the two side by side pages from the Camera x; a Vertical
Room: the content ring of page A rows 4 to 29 and page B rows 0 to 29), with R0 = the Area bank. The scanlines [top, bottom) of a Message_Popup show the HUD bank in R0 (`band`), or the backdrop colour only
when the Background is switched off in them (`hidden`). Sprites are not drawn: the caller masks the 8 x 8 boxes of the OAM entries (`sprite_mask`)."""
from __future__ import annotations
from pathlib import Path

CHR_UNIT = 1024


def rom_chr(rom: Path) -> bytes:
    data = rom.read_bytes()
    prg = data[4] * 16384
    chr_size = data[5] * 8192
    return data[16 + prg:16 + prg + chr_size]


def _pattern(chr_: bytes, area_r0: int, area_r1: int, tile: int, hud: bool) -> int:
    """Offset of the 16 bytes of `tile`: Tiles 0 to 127 are in R0 (the HUD bank 0 when `hud`), Tiles 128 to 255 in R1."""
    if tile < 128:
        return (0 if hud else area_r0) * CHR_UNIT + tile * 16
    return area_r1 * CHR_UNIT + (tile - 128) * 16


def render(nt: bytes, pal: bytes, cam: tuple[int, int, int], vertical: bool, chr_: bytes, area_r0: int, area_r1: int,
           band: tuple[int, int] | None = None, hidden: bool = False) -> list[list[int]]:
    """Rows of 256 NES colour numbers. `cam` = (camera_x, camera_y, camera_nt)."""
    cam_x, cam_y, cam_nt = cam
    rows: list[list[int]] = []
    for y in range(240):
        in_band = band is not None and band[0] <= y < band[1]
        if hidden and in_band:
            rows.append([pal[0] & 0x3F] * 256)
            continue
        line = []
        for x in range(256):
            if y < 32:
                base, xx, yy = 0, x, y
            elif vertical:
                page = (cam_nt >> 1) & 1
                yy = cam_y + (y - 32)
                if yy >= 240:
                    yy = yy - 240 + 32 if page else yy - 240
                    page ^= 1
                base, xx = page * 0x800, x
            else:
                xx = cam_x + x
                page = (cam_nt & 1) ^ ((xx >> 8) & 1)
                base, yy = page * 0x400, cam_y + (y - 32)
            row, col = yy >> 3, (xx & 255) >> 3
            tile = nt[base + row * 32 + col]
            attr = nt[base + 0x3C0 + (row >> 2) * 8 + (col >> 2)]
            sel = (attr >> ((((row >> 1) & 1) << 2) | (((col >> 1) & 1) << 1))) & 3
            o = _pattern(chr_, area_r0, area_r1, tile, hud=(y < 32 or in_band))
            bit = 7 - (xx & 7)
            c = ((chr_[o + (yy & 7)] >> bit) & 1) | (((chr_[o + (yy & 7) + 8] >> bit) & 1) << 1)
            line.append(pal[0] & 0x3F if c == 0 else pal[sel * 4 + c] & 0x3F)
        rows.append(line)
    return rows


def sprite_mask(oam: bytes) -> set[tuple[int, int]]:
    """The pixels under an OAM entry (8 x 8 Sprites, Y byte = top - 1)."""
    px: set[tuple[int, int]] = set()
    for i in range(64):
        y, x = oam[4 * i], oam[4 * i + 3]
        if y >= 0xEF:
            continue
        for dy in range(1, 9):
            for dx in range(8):
                px.add((x + dx, y + dy))
    return px

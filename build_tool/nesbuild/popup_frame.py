"""Task 15A.2: the Tiles of the Message_Popup border (docs/spec-proposals/popup-border-15a.md, Option A).
The border is a line 2 pixels wide through the middle of each Tile (pixel rows and columns 3 and 4), white (colour 3 of the HUD palette) on the black fill (colour 2), with rounded corners: a rule
Tile and a side Tile that serve the top and the bottom, and the left and the right (a centred line has no top or left variant), and four corner Tiles. Background Tiles cannot be flipped, so each corner is its own Tile.
Tiles 120 to 125 of the HUD bank (CHR bank R0) hold them. Tiles 126 and 127 stay the HUD stripes (engine/src/chr.s overwrites them in every ROM that has a HUD), so they cannot hold a rule.
Only a ROM that links the popup gets the Tiles (`with_popup_frame`); a `hud.yaml` that names Tiles 120 to 125 is refused in every game (hud.py)."""
from __future__ import annotations
T_TL, T_TR, T_BL, T_BR, T_SIDE, T_RULE = 120, 121, 122, 123, 124, 125
FIRST_TILE, LAST_TILE = T_TL, T_RULE
TILE_BYTES = 16
def _tile(rows: list[int]) -> bytes:
    """8 rows of the line (bit 7 is the left pixel): colour 3 where set, colour 2 elsewhere (bit plane 0 = the line, bit plane 1 all ones)."""
    return bytes(rows) + b"\xff" * 8
FRAME_TILES = {
    T_TL: _tile([0, 0, 0, 0x0F, 0x1F, 0x18, 0x18, 0x18]),
    T_TR: _tile([0, 0, 0, 0xF0, 0xF8, 0x18, 0x18, 0x18]),
    T_BL: _tile([0x18, 0x18, 0x18, 0x1F, 0x0F, 0, 0, 0]),
    T_BR: _tile([0x18, 0x18, 0x18, 0xF8, 0xF0, 0, 0, 0]),
    T_SIDE: _tile([0x18] * 8),
    T_RULE: _tile([0, 0, 0, 0xFF, 0xFF, 0, 0, 0]),
}
def with_popup_frame(hud_chr: bytes) -> bytes:
    """The HUD bank with the 6 frame Tiles drawn at Tiles 120 to 125 (whatever the game's PNG holds there; hud.yaml may not name them)."""
    out = bytearray(hud_chr)
    for tile, data in FRAME_TILES.items():
        out[tile * TILE_BYTES:(tile + 1) * TILE_BYTES] = data
    return bytes(out)

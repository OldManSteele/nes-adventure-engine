"""Task 14.2 fix: the HUD band of the game ROM (`nesbuild build <project> --game`) for games/template and games/dust_and_iron. The bug: hud.yaml had no `tile` for the Health bar (0xFF = none: the bar drew Tile $FF of the Area
bank, not of the HUD bank) and no PLAYER label or weapon icon, so the band showed stripes and black blocks and no information. One emulator run each (test_harness/lua/game_hud.lua): at gameplay frame 60 and 40 frames after
the first Room change (the Doorway at the east end of the first Room) the nametable rows 2 and 3 and a screenshot are read. Checks: every Tile of rows 2 and 3 is a Tile of the HUD bank ($00 to $7F); the PLAYER label
(Tiles 106 to 111 at columns 6 to 11) and the first Health bar segment (Tile 60, column 12) are in row 2; the screenshot has white text pixels in the label's 48 x 8 pixels, and non-black, non-white... pixels in the bar.
Long tests: none (about 20 seconds)."""
from __future__ import annotations
import struct
import zlib
import pytest
from pathlib import Path
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
emulator = pytest.mark.emulator
LABEL_AT, LABEL_TILES = 6, list(range(106, 112))
BAR_AT, BAR_FULL = 12, 60
def png_rgb(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, w, h = 8, b"", 0, 0
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
            assert depth == 8 and ctype == 2, (depth, ctype)
        elif kind == b"IDAT":
            idat += body
        pos += 12 + n
    raw, stride, rows, prev = zlib.decompress(idat), w * 3, [], bytearray(w * 3)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - 3] if i >= 3 else 0
            b = prev[i]
            c = prev[i - 3] if i >= 3 else 0
            if f == 1: line[i] = (line[i] + a) & 255
            elif f == 2: line[i] = (line[i] + b) & 255
            elif f == 3: line[i] = (line[i] + ((a + b) >> 1)) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return rows
def pixels(rows, x0, y0, w, h):
    return [tuple(rows[y][3 * x:3 * x + 3]) for y in range(y0, y0 + h) for x in range(x0, x0 + w)]
@pytest.fixture(scope="module", params=["template"])          # dust_and_iron was retired in the trim of 2026-12
def hud_run(request, tmp_path_factory):
    root = tmp_path_factory.mktemp("game_hud")
    assert build_project(REPO / "games" / request.param, root / "build", game=True) == 0
    out = root / "build" / f"{request.param}-game"
    r = run_rom(out / f"{request.param}-game.nes", load_symbols(out / f"{request.param}-game.lbl"), (HARNESS_DIR / "lua" / "game_hud.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert r.exit_code == 0 and not r.failed, (r.failed, r.output[-1500:])
    assert int(r.info["loads"]) == 1, r.info["loads"]                             # exactly one Room change
    return {k: r.info[k] for k in ("band1", "band2", "shot1", "shot2")}
def rows_of(band):
    return [bytes.fromhex(x) for x in band.split(":") if x]
@emulator
@pytest.mark.parametrize("when", ["1", "2"])
def test_the_band_holds_only_hud_bank_tiles_the_player_label_and_the_health_bar(hud_run, when):
    row2, row3 = rows_of(hud_run["band" + when])
    assert all(t < 0x80 for t in row2 + row3), (row2.hex(), row3.hex())            # a Tile of the Area bank ($80 to $FF) is the old bug
    assert list(row2[LABEL_AT:LABEL_AT + 6]) == LABEL_TILES, row2.hex()
    assert row2[BAR_AT] == BAR_FULL, row2.hex()                                      # Health is above 0 at the start of a game
@emulator
@pytest.mark.parametrize("when", ["1", "2"])
def test_the_screenshot_shows_white_label_pixels_and_a_bar(hud_run, when):
    rows = png_rgb(bytes.fromhex(hud_run["shot" + when]))
    label = pixels(rows, 8 * LABEL_AT, 16, 48, 8)
    white = [p for p in label if min(p) > 200]
    assert len(white) >= 40, len(white)                                                # the letters PLAYER
    assert any(p == (0, 0, 0) or max(p) < 40 for p in label), "dark background of the band"
    bar = pixels(rows, 8 * BAR_AT, 16, 24, 8)
    assert len({p for p in bar}) >= 2 and sum(1 for p in bar if min(p) > 200) >= 8, "the Health bar segments are drawn"

ICONS = {"template": [(10, 23, 116)]}     # (Ability id, column, Tile) of hud.yaml `icons`
@pytest.fixture(scope="module", params=["template"])          # dust_and_iron was retired in the trim of 2026-12
def icon_run(request, tmp_path_factory):
    root = tmp_path_factory.mktemp("game_hud_icons")
    assert build_project(REPO / "games" / request.param, root / "build", game=True) == 0
    out = root / "build" / f"{request.param}-game"
    r = run_rom(out / f"{request.param}-game.nes", load_symbols(out / f"{request.param}-game.lbl"), (HARNESS_DIR / "lua" / "game_hud_icons.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert r.exit_code == 0 and not r.failed, (r.failed, r.output[-1500:])
    return request.param, {k: v for k, v in r.info.items() if k.startswith(("row", "shot"))}
@emulator
def test_a_key_item_icon_shows_in_row_2_only_once_its_ability_is_held(icon_run):
    game, info = icon_run
    icons = ICONS[game]
    row2 = lambda k: rows_of(info["row%d" % k])[0]
    for n, (_, col, tile) in enumerate(icons):
        assert row2(n)[col] != tile, (game, n, row2(n).hex())                           # absent before the grant
        assert row2(n + 1)[col] == tile, (game, n, row2(n + 1).hex())                   # present after the next HUD update
    for n in range(len(icons)):                                                         # earlier icons stay
        for _, col, tile in icons[:n + 1]:
            assert row2(n + 1)[col] == tile
    assert len({tile for _, _, tile in icons}) == len(icons)
@emulator
def test_the_icons_are_drawn_in_the_screenshot(icon_run):
    game, info = icon_run
    before = png_rgb(bytes.fromhex(info["shot0"]))
    after = png_rgb(bytes.fromhex(info["shot%d" % len(ICONS[game])]))
    for _, col, _ in ICONS[game]:
        assert not [p for p in pixels(before, 8 * col, 16, 8, 8) if min(p) > 200]
        assert len([p for p in pixels(after, 8 * col, 16, 8, 8) if min(p) > 200]) >= 5, (game, col)
    shots = [tuple(pixels(after, 8 * col, 16, 8, 8)) for _, col, _ in ICONS[game]]
    assert len(set(shots)) == len(shots), "the pictures differ"

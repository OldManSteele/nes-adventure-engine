"""Retired in the trim of 2026-12 with games/message_demo: the last test of test_harness/tests/test_tile_animation_rom.py (a Message_Screen holds the Tile animation frame).
It imports names from that file; it does not run from here."""
from test_tile_animation_rom import *  # noqa
MESSAGE_DEMO = REPO / "games" / "message_demo"
MSG_ABILITY_ID = 3                                                        # the Dynamite of abilities.yaml (test_message_screen.py)
MESSAGE_LUA = r"""
local rows, regs, ticks, hold = {}, {}, {}, {}
local real_finish, prev1, tick_count = finish, nil, 0
on_exec("irq_window_end", function()
  local r1 = emu.getState()["mapper.registers1"]
  regs[frame_number() + 1] = r1
  if r1 ~= prev1 then
    local t = {}
    for a = 0x0800, 0x0FFF do t[#t + 1] = string.format("%02x", ppu_read(a)) end
    hold[#hold + 1] = (frame_number() + 1) .. "," .. r1 .. "," .. table.concat(t)
  end
  prev1 = r1
end)
on_exec("anim_tick", function() tick_count = tick_count + 1 end)
on_frame(function(f)
  rows[#rows + 1] = table.concat({ rd8("ph_state"), rd8("area_r1"), rd8("anim_timer"), regs[f] or -1, tick_count }, ":")
end)
function finish()
  info("rows", table.concat(rows, ";"))
  info("pats", table.concat(hold, ";"))
  real_finish()
end
"""
def message_project(root):
    """A copy of games/message_demo with a tile_animation (3 frames of 128 x 64, frame_time 8) in its Area Meadow (Rooms annex and yard: the card and the Ability message of the run show in annex).
    The tileset of the demo has 24 Tiles in 8 columns; the copy lays the same Tiles out in 16 columns (the same Tile numbers) and pads it to 256 Tiles, so that Tiles 128 to 255 exist."""
    game = root / "message_demo"
    shutil.copytree(MESSAGE_DEMO, game)
    tiles = Image.open(game / "graphics" / "tiles.png")
    assert tiles.mode == "P" and tiles.width == 64
    n = (tiles.width // 8) * (tiles.height // 8)
    assert n <= 128
    padded = Image.new("P", (128, 128), 0)
    padded.putpalette(tiles.getpalette())
    for t in range(n):
        padded.paste(tiles.crop(((t % 8) * 8, (t // 8) * 8, (t % 8) * 8 + 8, (t // 8) * 8 + 8)), ((t % 16) * 8, (t // 16) * 8))
    for y in range(64, 128):                                    # Tile rows 8 to 15 (Tiles 128 to 255) are frame 0
        for x in range(128):
            padded.putpixel((x, y), (x + 2 * y) % 4 if x % 5 else 1)
    padded.save(game / "graphics" / "tiles.png")
    for k in (1, 2, 3):
        im = Image.new("P", (128, 64), 0)
        im.putpalette(tiles.getpalette())
        for y in range(64):
            for x in range(128):
                im.putpixel((x, y), (x * k + y + k) % 4 if (x + y * k) % 3 else k % 4)
        im.save(game / "graphics" / f"anim_meadow_{k}.png")
    path = game / "config" / "areas.yaml"
    text = path.read_text()
    anchor = "    backdrop: 17                  # blue sky\n"
    assert text.count(anchor) == 1
    path.write_text(text.replace(anchor, anchor + "    tile_animation:\n      frames: [graphics/anim_meadow_1.png, graphics/anim_meadow_2.png, graphics/anim_meadow_3.png]\n      frame_time: 8\n"))
    return game
@pytest.fixture(scope="module")
def message_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("anim_message")
    game = message_project(root)
    assert build_project(game, root / "build", message=True) == 0
    out = root / "build" / "message_demo-message"
    prelude = f"local FROZEN, DURING_AT, LATE_AT_CARD, LATE_AT_ABILITY, AFTER_WAIT, ABILITY_ID = 7, 12, 20, 170, 4, {MSG_ABILITY_ID}\n"
    lua = prelude + MESSAGE_LUA + (REPO / "test_harness" / "lua" / "message_screen.lua").read_text()
    result = run_rom(out / "message_demo-message.nes", load_symbols(out / "message_demo-message.lbl"), lua, timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    keys = ("state", "r1", "timer", "reg", "ticks")
    rows = [dict(zip(keys, map(int, r.split(":")))) for r in result.info["rows"].split(";")]
    pats = []
    for item in result.info["pats"].split(";"):
        f, r1, data = item.split(",")
        pats.append((int(f), int(r1), bytes.fromhex(data)))
    return dict(rows=rows, pats=pats, chr=chr_rows(out), game=game)
def windows_of(rows):
    """(first, after-last) index of each run of frozen frames (the Message_Screens: PH_ST_FROZEN, physics.h)."""
    out, start = [], None
    for i, r in enumerate(rows + [{"state": 0}]):
        if r["state"] == 7 and start is None:
            start = i
        elif r["state"] != 7 and start is not None:
            out.append((start, i))
            start = None
    return out
@emulator
def test_a_message_screen_holds_the_animation_frame_and_its_timer_and_the_animation_goes_on_after_it(message_run):
    """R10.29 in the --message ROM (the --hud --boss-probe code base, which runs `anim_tick` once per pass in tour_run) built from a copy of games/message_demo whose Area Meadow has 3 animation frames and frame_time 8.
    Two Message_Screens happen (the Boss title card and the Ability message, as in test_message_screen.py). Position of the animation = frame * frame_time + (frame_time - anim_timer), counted from the Direct_Load.
    Every frame of each screen has the same area_r1, anim_timer, R1 register (as the PPU sees it at irq_window_end) and anim_tick call count, equal to the values before the screen. From the Direct_Load on, the position
    equals the number of anim_tick calls modulo 4 * 8 on every frame, so the animation goes on after a screen from the frame and timer it held, not from 0 and not skipping passes. The PPU reads each frame's own Tiles."""
    r0, _, count, frame_time = message_run["chr"][0]
    assert (count, frame_time) == (4, 8)
    rows = message_run["rows"]
    wins = windows_of(rows)
    assert len(wins) == 2, wins
    loaded = next(i for i, r in enumerate(rows) if r["r1"])                      # the frame of the Direct_Load (area_r1 is 0 before it); the title card is on screen from it
    assert loaded + 1 >= wins[0][0]
    def position(r):
        assert r["r1"] >= r0 + 2 and (r["r1"] - r0) % 2 == 0 and 1 <= r["timer"] <= frame_time, r
        return ((r["r1"] - r0 - 2) // 2) * frame_time + frame_time - r["timer"]
    for a, b in wins:
        held = rows[a:b]
        assert b - a >= 30 and len({(r["r1"], r["timer"], r["reg"], r["ticks"]) for r in held[1:]}) == 1, (a, b)       # the first frame of a window can lack the R1 sample (the Direct_Load frame)
        assert (held[1]["r1"], held[1]["timer"], held[1]["ticks"]) == (rows[a - 1]["r1"], rows[a - 1]["timer"], rows[a - 1]["ticks"]) or a == loaded
    assert rows[wins[1][0]]["ticks"] > frame_time and rows[wins[1][0]]["r1"] != r0 + 2          # the second screen comes after the animation has stepped (it holds a frame other than 0)
    for i in range(loaded, len(rows)):
        assert (position(rows[i]) - (rows[i]["ticks"] - rows[loaded]["ticks"])) % (count * frame_time) == 0, (i, rows[i])
    after = rows[wins[1][1]:]
    assert len({r["r1"] for r in after}) >= 2 and rows[-1]["ticks"] > rows[wins[1][0]]["ticks"] + frame_time          # the animation steps after the screen
    k_of = {r0 + 2 + 2 * k: k for k in range(count)}
    frames = area_frames(message_run["game"], "Meadow")
    assert len(set(frames)) == count
    seen = set()
    for f, r1, data in message_run["pats"]:
        if f > loaded:
            assert data == frames[k_of[r1]], (f, r1)
            seen.add(k_of[r1])
    assert len(seen) >= 3

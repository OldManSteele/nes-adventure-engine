"""Task 13.1 part E, changed in 13A.12 part C1: the Weapon_Meter flash, the weapon icon and the key item icon (the Canteen; the highlight and the Dynamite, Lasso and Boots icons are gone) of the --hud ROM (`nesbuild build games/hud_demo --hud`; engine/src/hud_a.s, weapon.s hooks; R45.15, R45.22, R45.23, R45.12, R45.28, R23.14).
One emulator run (test_harness/lua/hud_flash_icons.lua, with scroll_check.lua before it) drives the demo with the test controls (START steps the test action, B does it, SELECT is wpn_select; action 7
grants the three Abilities that have an icon, action 8 revokes them: the stand-in Ability_Mask has no revoke, so the action clears the bits and marks the icons dirty) and records, every frame, palette 3
colour 1 ($3F0D) from the PPU with the Temporary_Weapon's type and value, and at points the Tiles of rows 2 and 3 with the Ability_Mask and wpn_sel.
The models do not use the Engine's method. Flash: from the first frame of a flash, colour 1 is the highlight colour for `flash_interval_frames` frames, then the normal colour for as many, and so on, for
`flash_frames` frames (an Ammo_Warning) or for as long as the Temporary_Weapon's remaining uses or seconds are at most `flash_threshold` (the type and value of every frame are recorded: seconds are
frames / 60 rounded up, so 60 x threshold frames), then the normal colour. The defaults of hud.yaml (4, 30, 3) come from the same table as the Build_Tool's. Icons: an icon is drawn only while its Ability is in
the Ability_Mask (the recorded bytes), in its one graphic (never highlighted); Tile = first Tile + 16 row + column; the weapon icon is the 2 x 2 graphic of the equipped weapon (hud_model.weapon_extra);
the band's own background when the Ability is not held (the stripe Tiles of row 3, the space Tile of row 2: test_hud_name_health.icon_extra). Needs cc65 and Mesen like the other harness tests. Long tests: none (one run of about 4 minutes)."""
import pytest
import yaml
from test_hud_name_health import HARNESS_DIR, HUD, HUD_DEMO, HUD_ROW_CYCLES, HUD_UNITS_CAP, MAX_HEALTH, RING_CAP, ABILITY_IDS, build_and_run, expected, icon_extra
from harness.hud_model import weapon_extra, weapon_first as weapon_first_tile
emulator = pytest.mark.emulator
METER = HUD["elements"]["weapon_meter"]
NORMAL, HIGHLIGHT = METER["normal_color"], METER["highlight_color"]
INTERVAL = METER.get("flash_interval_frames", 4)
FLASH_FRAMES = METER.get("flash_frames", 30)
THRESHOLD = METER.get("flash_threshold", 3)
PALETTE = HUD["palette"]
NONE = 0xFF
TIME_LIMIT = 0x8000
def flash_series(n, start, length, interval=INTERVAL):
    """The colour of palette 3 colour 1 (0 normal, 1 highlight) for frames 0 to n - 1 of a flash that starts at frame `start` and runs `length` frames: highlight first, then the other every `interval`."""
    return [1 if 0 <= k - start < length and ((k - start) // interval) % 2 == 0 else 0 for k in range(n)]
def threshold_flashing(kind_type, value, threshold=THRESHOLD):
    """True while a Temporary_Weapon is active and its remaining uses (or seconds, rounded up) are at most the threshold."""
    if kind_type == NONE:
        return False
    if value & TIME_LIMIT:
        return (value & 0x7FFF) <= 60 * threshold          # ceil(frames / 60) <= t
    return value <= threshold
def parse_series(run, name):
    rows = [[int(v) for v in item.split(":")] for item in run.info["r_" + name].split(";")]
    return [{"c1": r[0], "c2": r[1], "c3": r[2], "type": r[3], "val": r[4], "tf": r[5], "fl": r[6], "fph": r[7], "fcur": r[8]} for r in rows]
def colours(series):
    out = []
    for r in series:
        assert r["c1"] in (NORMAL, HIGHLIGHT), r
        out.append(1 if r["c1"] == HIGHLIGHT else 0)
    return out
def runs(values):
    """[(value, length)] of the runs of equal values."""
    out = []
    for v in values:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return [(v, n) for v, n in out]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    width = HUD["icons"][0].get("width", 1)
    addrs = ",".join(f"[{0x2000 + (i['y'] + r) * 32 + i['x']}]=true" for i in HUD["icons"] for r in range(i.get("height", 1)))
    w = HUD["elements"]["weapon_icon"]
    waddrs = ",".join(f"[{0x2000 + (w['y'] + r) * 32 + w['x']}]=true" for r in range(2))
    prelude = f"local ICON_W = {width}\nlocal ICON_ADDRS = {{{addrs}}}\nlocal WICON_ADDRS = {{{waddrs}}}\n"              # the first Tile of each icon row: the calls that queue one are timed (q_icon, q_wicon)
    return build_and_run(tmp_path_factory.mktemp("hud_fi"), HUD_DEMO, prelude + (HARNESS_DIR / "lua" / "hud_flash_icons.lua").read_text(), 400)
# ---- the models themselves
def test_the_flash_model_itself():
    got = flash_series(40, 3, 30)
    assert got[:3] == [0, 0, 0] and got[3:7] == [1] * 4 and got[7:11] == [0] * 4 and got[11:15] == [1] * 4
    assert runs(got[3:33]) == [(1, 4), (0, 4)] * 3 + [(1, 4), (0, 2)] and got[33:] == [0] * 7
    assert threshold_flashing(NONE, 1) is False and threshold_flashing(0, 3) and not threshold_flashing(0, 4)
    assert threshold_flashing(1, TIME_LIMIT | 180) and not threshold_flashing(1, TIME_LIMIT | 181)
def test_the_demo_palette_has_the_meter_colour_in_entry_1_and_the_stripe_colours_in_2_and_3():
    assert PALETTE[0] == NORMAL                          # the Room load writes palette 3 from hud.yaml: colour 1 is the meter's normal colour
    assert len(set(PALETTE)) == 3 and NORMAL != HIGHLIGHT
# ---- the flash after an Ammo_Warning (R45.15)
@emulator
def test_an_ammo_warning_flashes_the_meter_for_flash_frames_alternating_every_interval_then_stays_normal(run):
    series = parse_series(run, "warn1")
    got = colours(series)
    first = got.index(1)
    assert first <= 4                                    # the flash starts within a few frames of the press
    assert got == flash_series(len(got), first, FLASH_FRAMES)
    assert runs(got[first:first + FLASH_FRAMES]) == [(1, INTERVAL), (0, INTERVAL)] * 3 + [(1, INTERVAL), (0, FLASH_FRAMES - 7 * INTERVAL)]
    assert got[-20:] == [0] * 20 and series[-1]["c1"] == NORMAL and series[-1]["fl"] == 0
@emulator
def test_a_further_ammo_warning_restarts_the_flash(run):
    series = parse_series(run, "warn2")
    got = colours(series)
    first = got.index(1)
    restart = first + int(run.info["press2b"]) - int(run.info["press2a"])         # the same latency for the second press
    want = [flash_series(len(got), restart, FLASH_FRAMES)[k] if k >= restart else flash_series(len(got), first, FLASH_FRAMES)[k] for k in range(len(got))]
    assert got == want
    assert any(got[restart:restart + FLASH_FRAMES]) and not any(got[restart + FLASH_FRAMES + 1:])
    assert restart + FLASH_FRAMES > first + FLASH_FRAMES                                   # it lasts longer than the first flash would have
# ---- the flash while the Temporary_Weapon is at the threshold (R45.23)
def threshold_model(flashing, latency, interval=INTERVAL):
    """The colours (0/1) for a flash that follows `flashing` (one value per frame) seen `latency` frames late. A phase of `interval` frames is decided when the one before it ends: with the weapon still at
    the threshold the other colour begins (the first is the highlight), else the normal colour; so a weapon that is removed in the middle of a highlight phase finishes that phase."""
    cur, left, out = 0, 0, []
    for k in range(len(flashing)):
        seen = flashing[k - latency] if k >= latency else False
        if left == 0:
            cur = 1 - cur if seen else 0
            left = interval if seen else 0
        out.append(cur)
        left = max(left - 1, 0)
    return out
def threshold_check(series):
    """The colour series must be the flash model of the recorded Temporary_Weapon state, `latency` frames late (the weapon is read once a frame and a phase starts at the next frame's event);
    returns (the flashing frames, the latency)."""
    flashing = [threshold_flashing(r["type"], r["val"]) for r in series]
    start = flashing.index(True)
    got = colours(series)
    latency = got.index(1) - start
    assert 0 <= latency <= 3, latency
    assert got == threshold_model(flashing, latency), (latency, runs(got), runs(threshold_model(flashing, latency)))
    return flashing, latency
def removal_tail(series, latency):
    """The highlight frames after the first frame without the flash condition (the removal): 0 when the removal was in a normal phase."""
    flashing = [threshold_flashing(r["type"], r["val"]) for r in series]
    last = len(flashing) - flashing[::-1].index(True)
    got = colours(series)
    first_run = runs(got[last + latency:])[0]
    return first_run[1] if first_run[0] == 1 else 0
USES_RUNS = ["uses", "uses2", "uses3"]
@emulator
@pytest.mark.parametrize("name", USES_RUNS)
def test_a_use_limited_temporary_weapon_flashes_from_the_threshold_until_it_is_removed(run, name):
    series = parse_series(run, name)
    flashing, latency = threshold_check(series)
    vals = [r["val"] for r in series if r["type"] != NONE]
    assert max(vals) == THRESHOLD + 1 and min(vals) >= 0                                   # it started at 4 uses: no flash until it fired down to the threshold
    assert not any(flashing[:5]) and flashing.count(True) >= 100                          # three fires of about 40 frames at 3, 2 and 1 uses
    got = colours(series)
    assert series[-1]["type"] == NONE and series[-1]["c1"] == NORMAL and not any(got[-10:])
    assert removal_tail(series, latency) <= INTERVAL - 1                                   # the phase in progress ends, at most interval - 1 frames after the removal
    last = len(flashing) - flashing[::-1].index(True)
    inside = got[flashing.index(True) + latency:last + latency]
    assert all(n == INTERVAL for _v, n in runs(inside)[:-1])                              # every phase lasts the interval
@emulator
def test_a_removal_in_the_middle_of_a_highlight_phase_finishes_that_phase_and_one_in_a_normal_phase_ends_at_once(run):
    tails = []
    for name in USES_RUNS:
        series = parse_series(run, name)
        _f, latency = threshold_check(series)
        tails.append(removal_tail(series, latency))
    print("highlight frames after the removal in the three runs:", tails)
    assert max(tails) > 0                                                                    # at least one run removed the weapon in a highlight phase
@emulator
def test_a_timed_temporary_weapon_flashes_from_the_threshold_seconds_until_the_time_is_up(run):
    series = parse_series(run, "timed")
    flashing, latency = threshold_check(series)
    first = flashing.index(True)
    assert series[first]["val"] & 0x7FFF == 60 * THRESHOLD and (series[first - 1]["val"] & 0x7FFF) > 60 * THRESHOLD     # from 3 seconds, not before
    assert 175 <= flashing.count(True) <= 181                                              # the 180 frames of the last three seconds
    assert series[-1]["type"] == NONE and not any(colours(series)[-10:])
# ---- Fade_Transition (R45.2, R45.12)
@emulator
def test_a_flash_does_not_break_a_fade_and_the_hud_colours_are_right_after_it(run):
    series = parse_series(run, "fade")
    got = colours(series)
    fade = [r for r in series if r["tf"] != 0]
    assert len(fade) > 60
    assert all(r["c2"] == PALETTE[1] and r["c3"] == PALETTE[2] for r in series)           # the fade never writes the HUD's colours 2 and 3 (nor does the flash)
    assert {r["c1"] for r in fade} == {NORMAL, HIGHLIGHT}                                  # the flash goes on during the fade (no suspension)
    assert series[-1]["c1"] == NORMAL and not any(got[-25:]) and series[-1]["fcur"] == 0   # the Temporary_Weapon was removed after the fade: colour 1 is the normal colour again
    after = [int(v) for v in run.info["s_after_fade"].split("|")[0].split(",")]
    assert after[2] == 1                                                                  # (Special_Item 1 is still selected)
# ---- the weapon icon and the key item icon (R45.22, 13A.12)
def snapshot(run, key):
    head, tiles = run.info["s_" + key].split("|")
    v = [int(x) for x in head.split(",")]
    return {"mask": v[0] | v[1] << 8, "sel": v[2], "im": v[3] | v[4] << 8, "type": v[5]}, [int(t) for t in tiles.split(",")]
ICONS = HUD["icons"]
CANTEEN = ICONS[0]
CANTEEN_BIT = 1 << ABILITY_IDS["Canteen"]
def icon_cells():
    cells = set()
    for icon in ICONS:
        for r in range(icon.get("height", 1)):
            for c in range(icon.get("width", 1)):
                cells.add((icon["y"] - 2 + r) * 32 + icon["x"] + c)
    return cells
def icon_tiles():
    """Every Tile number that a key item icon graphic uses."""
    return {icon["tile"] + 16 * r + c for icon in ICONS for r in range(icon.get("height", 1)) for c in range(icon.get("width", 1))}
def meter_cells():
    return {(METER["y"] - 2) * 32 + METER["x"] + c for c in range(METER["width"])}
def check_icons(run, key, held, sel):
    """The weapon icon (of the equipped weapon of the snapshot), the key icons for the Abilities in `held` (names) and wpn_sel; every other Tile outside the Weapon_Meter is the C2 model's."""
    state, tiles = snapshot(run, key)
    mask = sum(1 << ABILITY_IDS[name] for name in held)
    assert (state["mask"] & sum(1 << ABILITY_IDS[a["ability"]] for a in ICONS)) == mask and state["sel"] == sel, (key, state)
    want = expected(MAX_HEALTH, MAX_HEALTH, extra={**weapon_extra({"sel": state["sel"], "type": state["type"]}), **icon_extra(mask, sel)})
    skip = meter_cells()
    assert [t for i, t in enumerate(tiles) if i not in skip] == [t for i, t in enumerate(want) if i not in skip], (key, state)
    return state, tiles
ALL = ["Canteen"]
def weapon_tile(tiles, dx=0, dy=0):
    w = HUD["elements"]["weapon_icon"]
    return tiles[(w["y"] - 2 + dy) * 32 + w["x"] + dx]
@emulator
def test_no_key_icon_is_drawn_while_the_canteen_is_not_held(run):
    state, tiles = check_icons(run, "boot", [], 0)
    assert state["mask"] == 0 and not any(tiles[i] in icon_tiles() for i in icon_cells()) and run.info["boot_dirty"] == "0"
@emulator
def test_a_grant_draws_the_key_icon_and_a_picked_up_special_item_does_not_change_the_weapon_icon_until_selected(run):
    state, tiles = check_icons(run, "granted", ALL, 0)
    assert state["im"] & CANTEEN_BIT == CANTEEN_BIT                                              # the Canteen (Ability 10) is drawn
    w, h = CANTEEN.get("width", 1), CANTEEN.get("height", 1)
    assert tiles[(CANTEEN["y"] - 2) * 32 + CANTEEN["x"]] == CANTEEN["tile"] and tiles[(CANTEEN["y"] - 2 + h - 1) * 32 + CANTEEN["x"] + w - 1] == CANTEEN["tile"] + 16 * (h - 1) + (w - 1)       # first and last Tile of the icon
    for key in ("ammo_picked", "noammo_picked"):
        _s, picked = check_icons(run, key, ALL, 0)
        assert weapon_tile(picked) == weapon_first_tile("short_blade")                          # still the Main_Weapon's icon (the model above checks every Tile)
@emulator
def test_select_moves_the_weapon_icon_to_the_equipped_special_item_and_back(run):
    state, tiles = check_icons(run, "sel1", ALL, 1)
    assert weapon_tile(tiles) == weapon_first_tile("dynamite_blast")
    state, tiles = check_icons(run, "sel2", ALL, 2)
    assert weapon_tile(tiles) == weapon_first_tile("lasso")
    state, tiles = check_icons(run, "sel0", ALL, 0)
    assert weapon_tile(tiles) != weapon_first_tile("lasso") and weapon_tile(tiles) != weapon_first_tile("dynamite_blast")
@emulator
def test_a_key_icon_is_never_highlighted_whatever_special_item_is_equipped(run):
    for key in ("granted", "sel1", "sel2", "sel0", "sel1b", "regranted", "warned", "before_fade", "cellar", "yard_back"):
        _s, tiles = snapshot(run, key)
        w, h = CANTEEN.get("width", 1), CANTEEN.get("height", 1)
        row = [tiles[(CANTEEN["y"] - 2 + r) * 32 + CANTEEN["x"] + c] for r in range(h) for c in range(w)]
        assert row == [CANTEEN["tile"] + 16 * r + c for r in range(h) for c in range(w)], key
@emulator
def test_a_revoked_ability_clears_its_icon_and_a_grant_draws_it_again(run):
    state, tiles = check_icons(run, "revoked", [], 1)
    assert not any(tiles[i] in icon_tiles() for i in icon_cells()) and state["im"] & CANTEEN_BIT == 0
    check_icons(run, "regranted", ALL, 1)                                                      # Special_Item 1 is still equipped: its weapon icon stays
@emulator
def test_an_icon_row_that_does_not_fit_the_ring_stays_dirty_for_the_next_frame(run):
    assert int(run.info["squeeze_dirty"]) & 0x10 and run.info["squeeze_units"] == "0" and run.info["squeeze_tail_moved"] == "0"
    check_icons(run, "regranted", ALL, 1)                                                     # and then they are drawn (the snapshot 14 frames later)
@emulator
def test_an_ammo_warning_deselects_the_special_item_and_its_weapon_icon_goes_back(run):
    state, tiles = check_icons(run, "warned", ALL, 0)
    assert weapon_tile(tiles) != weapon_first_tile("dynamite_blast")
@emulator
def test_the_icons_are_redrawn_by_the_room_load_and_stay_during_a_fade(run):
    for key in ("before_fade", "cellar", "yard_back", "after_fade"):
        check_icons(run, key, ALL, 1)
# ---- caps and cycles
@emulator
def test_the_ppu_buffer_and_the_hud_units_stay_inside_their_caps(run):
    assert int(run.info["frames"]) >= 600
    assert int(run.info["max_ring"]) <= RING_CAP
    assert 0 < int(run.info["max_units"]) <= HUD_UNITS_CAP
    assert int(run.info["max_nmi_bytes"]) <= 80 - 6
@emulator
def test_the_flash_tick_and_an_icon_redraw_are_inside_the_design_hud_row(run):
    kinds = ("steady", "icons", "wicon", "flash", "thr_uses", "thr_timed", "q_flash", "q_icon", "q_wicon")          # q_*: the calls that queued the flash's palette entry, a key icon and the weapon icon's two rows
    cyc = {k: int(run.info["cyc_" + k]) for k in kinds}
    print("hud_update cycles (jsr and rts included, worst clean sample):", cyc, {k: run.info["n_" + k] for k in kinds})
    for k in kinds:
        assert int(run.info["n_" + k]) >= 3, k
        assert cyc[k] <= HUD_ROW_CYCLES, (k, cyc[k])                                          # design 3.4 "HUD build": 800 cycles
    assert cyc["steady"] <= 100                                                               # the steady frame is as in C2 (the icons add one `ora`)

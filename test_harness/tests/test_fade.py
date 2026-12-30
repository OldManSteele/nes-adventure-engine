"""Task 9.3: the Fade_Transition and the Direct_Load (engine/src/fade.c; R13.1 to R13.9, R14.17 to R14.21, R11.8, R11.22, R51.5, R51.10, R51.16, R45.25, R46.1;
design 4.6, 4.7).

The ROM is the task 9 test ROM (`nesbuild build <project> --world-probe`) of a copy of games/template whose hub Room is a second Area (Meadow: start and climb, Canyon: hub),
so a Fade_Transition can go into another Area and stay inside one. The steps of test_world.py drive the probe of engine/src/world_probe.c: operation 9 is fade_begin(),
10 one fade_step(), 11 fade_begin_respawn(), 8 a wait_frame (the NMI writes the frame that op 10 staged). After every step the script records the Engine state and the
32 palette bytes of the PPU, and the Python side checks every frame against a model that does not read the ROM:
  - the palettes: 4 levels of luma on the background palettes 0 to 2 and the Sprite palettes, on the frames that the model says, and the HUD palette 3 byte for byte as
    it was on every frame;
  - the length: 2 x fade + load frames, plus the Area_Intro time when the Area changes, plus the Ready_Screen frames of a respawn;
  - the music requests (the Sound_Engine is not in this ROM, so the fade records them): stop when the playfield is black, the jingle when the intro starts, the destination
    Area music on the first fade-in frame; none for a Door within an Area;
  - the Respawn_Location (RAM only; no write to $6000 to $7FFF during any fade) and the Direct_Load: Room, Camera, Player standing with zero velocity, nametables.
One chain of fades covers a Door within an Area, a Doorway fade into another Area, a Door within the new Area, a respawn, and a Door back into the first Area."""
import re
import shutil

import pytest
import yaml

from nesbuild.rooms import decode_room_blob
from harness import ring
from test_transition import GROUNDED, IN_TRANSITION, Room, record_bytes, scroll_of, unit_errors, visible_units
from test_world import HORIZONTAL, NON, TEMPLATE, VERTICAL, Built, Step, hero_hitbox, play, start_camera

emulator = pytest.mark.emulator

DEAD = 6
F, I = 16, 180                  # the defaults of R13.1
S = F // 4                      # frames of one fade level
MU_STOP, MU_JINGLE, MU_AREA = 1, 2, 3
TR_DOORWAY, TR_DOOR = 1, 2
AREA_RECORD = 28
CHAIN_TIMEOUT_S = 280

AREAS = """areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 33
    background_palettes:
      - [26, 23, 7]
      - [22, 39, 6]
      - [55, 23, 7]
    sprite_palettes:
      - [22, 39, 48]
      - [39, 55, 48]
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    rooms: [start, climb]
  - name: Canyon
    tileset: graphics/tiles.png
    backdrop: 23
    background_palettes:
      - [38, 55, 7]
      - [6, 22, 40]
      - [48, 16, 1]
    sprite_palettes:
      - [22, 39, 48]
      - [39, 55, 48]
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    rooms: [hub]
"""

SCALARS = [("wp_result", 0, 1), ("fd_phase", 0, 1), ("fd_t", 0, 2), ("fd_flags", 0, 1), ("mu_req", 0, 1), ("mu_area", 0, 1), ("mu_seq", 0, 1), ("rs_room", 0, 1),
           ("rs_x", 0, 2), ("rs_y", 0, 2), ("rl_index", 0, 1), ("rl_area", 0, 1), ("rl_type", 0, 1), ("rl_cam", 0, 2), ("rl_ring", 0, 2), ("rl_orig", 0, 1),
           ("ph_x", 1, 2), ("ph_y", 1, 2), ("ph_vx", 0, 2), ("ph_vy", 0, 2), ("ph_state", 0, 1), ("ph_coyote", 0, 1), ("ph_buffer", 0, 1), ("ph_drop", 0, 1),
           ("ph_land", 0, 1), ("lag_count", 0, 1), ("stream_mirror", 0, 1), ("camera_x", 0, 1), ("camera_nt", 0, 1), ("camera_y", 0, 1), ("area_r0", 0, 1), ("area_r1", 0, 1),
           ("split_vertical", 0, 1), ("wp_ready_calls", 0, 1), ("rl_loads", 0, 1), ("stream_queued", 0, 1), ("stream_flushed", 0, 1), ("ppu_mask", 0, 1)]
PALETTE = [("@ppu", 0x3F00 + i, 1) for i in range(32)]
FADE_READS = SCALARS + PALETTE


def palette_of(rec):
    return [rec[("@ppu", 0x3F00 + i)] for i in range(32)]


class Built2(Built):
    """The task 9 test ROM of a Game_Project with two Areas; `rooms` lists every Room in index order, `area_rows` the 28 bytes of each Area in area_table."""

    def __init__(self, project, root):
        super().__init__(project, root)
        areas = yaml.safe_load((project / "config" / "areas.yaml").read_text())["areas"]
        names = [n for a in areas for n in a["rooms"]]
        self.rooms = [decode_room_blob((self.out / "data" / f"room_{n}.bin").read_bytes()) for n in names]
        table = (self.out / "data" / "area_table.bin").read_bytes()
        self.area_rows = [list(table[i * AREA_RECORD:(i + 1) * AREA_RECORD]) for i in range(len(areas))]
        self.area_of = [i for i, a in enumerate(areas) for _ in a["rooms"]]
        # task 13.8: the background R0 bank of each Area (1 KB units) from the build's tables.map; R1 is R0 + 2
        placed = {m.group(1): int(m.group(2), 16) // 1024 for m in re.finditer(r"^table (\S+) CHR\d+ \$([0-9A-F]+) \d+$", (self.out / "tables.map").read_text(), re.M)}
        self.area_r0 = [placed[f"area{i}_chr"] for i in range(len(areas))]


@pytest.fixture(scope="module")
def two(tmp_path_factory):
    root = tmp_path_factory.mktemp("fade")
    game = root / "two_areas"
    shutil.copytree(TEMPLATE, game)
    (game / "config" / "areas.yaml").write_text(AREAS)
    text = (game / "config" / "text.yaml").read_text()
    (game / "config" / "text.yaml").write_text(text.replace("  Meadow: MEADOW", "  Meadow: MEADOW\n  Canyon: CANYON"))
    return Built2(game, root)


@pytest.fixture(scope="module")
def rooms(two):
    return [Room(two, i) for i in range(len(two.rooms))]


# ------------------------------------------------------------------------------------------------ the model
def faded(c, lvl):
    """A colour at fade level lvl (R13.2, design 4.6): the luma (high nibble) lowered by lvl steps, black when it would go below 0; level 4 is black."""
    if lvl == 0:
        return c
    if lvl >= 4 or (c >> 4) < lvl:
        return 0x0F
    return c - 16 * lvl


def write_palettes(pal, a, lvl):
    """What the three entries of one level change do to the 32 palette bytes: $3F00 to $3F0B, $3F10 to $3F1B (the entries 0 of the Sprite palettes are mirrors of $3F00,
    $3F04 and $3F08), $3F1D to $3F1F. $3F0C to $3F0F (the HUD's palette 3) and $3F1C (its mirror) are never written."""
    for i in range(12):
        pal[i] = faded(a[i], lvl)
    for i in range(12):
        idx = 0x10 + i
        pal[idx - 0x10 if idx & 0x13 == 0x10 else idx] = faded(a[12 + i], lvl)
    for i in range(3):
        pal[0x1D + i] = faded(a[25 + i], lvl)


def mirrored(pal):
    out = list(pal)
    for i in (0x10, 0x14, 0x18, 0x1C):
        out[i] = pal[i - 0x10]
    return out


def level_written(phase, n, s=S):
    """The level that call n (from 0) of a phase writes, or None: out 1 to 4 on the first frame of each quarter (s frames), in 3 to 0."""
    if n % s:
        return None
    return min(1 + n // s, 4) if phase == "out" else max(3 - n // s, 0)


def timeline(area_change, ready, units, f=F, intro=I):
    """The phase of every call of a fade, in order."""
    return ["out"] * f + ["intro"] * (intro if area_change else 0) + ["ready"] * ready + ["load"] * units + ["in"] * f


def load_units(room, cam):
    left = (room.h if room.type == VERTICAL else room.w) - cam // 16
    return min(left, 14 if room.type == VERTICAL else 17)


def camera_for(room, entry):
    ox, oy, w, h = hero_hitbox()
    if room.type == NON:
        return 0
    if room.type == HORIZONTAL:
        return start_camera(entry[0] + ox + w // 2, HORIZONTAL, room.cam_max)
    return start_camera(entry[1] + oy + h // 2, VERTICAL, room.cam_max)


# ------------------------------------------------------------------------------------------------ the steps
def u16(*v):
    return b"".join(int(x).to_bytes(2, "little") for x in v)


def door_record(dest, entry):
    """A Door record of rooms.py (17 bytes): index, x, y, w, h, destination Room, destination Door, Entry_Position, flags, gate."""
    return bytes([0]) + u16(0, 0, 16, 32) + bytes([dest, 0]) + u16(*entry) + bytes([0, 0xFF])


def fade_doorway_record(dest, entry):
    rec = bytearray(record_bytes(1, dest, entry))
    rec[16] = 1                                                     # mode: Fade_Transition
    return bytes(rec)


class Chain:
    """The steps of a chain of fades; every fade remembers the step of its begin and of each call."""

    def __init__(self, b):
        ox, oy, w, h = hero_hitbox()
        self.b = b
        self.steps = [Step(0, [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1)])]
        self.fades = []
        self.nsnap = 0

    def load(self, room, pos, rs):
        """Direct_Load of `room` by the probe, the Player at pos, the Respawn_Location rs = (room, (x, y))."""
        self.steps.append(Step(3, [("ph_x", 1, pos[0], 2), ("ph_y", 1, pos[1], 2), ("rs_room", 0, rs[0], 1), ("rs_x", 0, rs[1][0], 2), ("rs_y", 0, rs[1][1], 2)], room=room))
        self.steps.append(Step(8))                                  # the load ends in the middle of a frame: start the next step at the top of one
        self.settled = len(self.steps) - 1

    def fade(self, kind, record, total, ready=0, snaps=(), rs=None, config=None):
        """One fade, `total` calls. kind is TR_DOORWAY or TR_DOOR with a record, or 'respawn'. snaps: the call numbers (from 1) after which the nametables are dumped."""
        if kind == "respawn":
            pre = [("wp_ready_len", 0, ready, 1), ("ph_state", 0, DEAD, 1), ("ph_vx", 0, 0x123, 2), ("ph_vy", 0, 0x456, 2), ("ph_coyote", 0, 3, 1), ("ph_buffer", 0, 2, 1),
                   ("ph_drop", 0, 5, 1), ("ph_land", 0, 4, 1)]
            if rs is not None:                                      # New Game or Continue: the caller has set the Respawn_Location (task 12.4)
                pre += [("rs_room", 0, rs[0], 1), ("rs_x", 0, rs[1], 2), ("rs_y", 0, rs[2], 2)]
            op = 11
        else:
            pre = [("pp_map", i, v, 1) for i, v in enumerate(record)] + [("tr_rec", 0, self.b.sym["pp_map"], 2), ("tr_kind", 0, kind, 1), ("ph_state", 0, IN_TRANSITION, 1)]
            op = 9
        if config is not None:                                      # fd_fade and fd_intro (R13.1)
            pre += [("fd_fade", 0, config[0], 1), ("fd_intro", 0, config[1], 2)]
        f = {"kind": kind, "before": self.settled, "begin": len(self.steps), "calls": [], "snaps": {}}
        self.steps.append(Step(op, pre))
        for k in range(1, total + 1):
            f["calls"].append(len(self.steps))
            self.steps.append(Step(10))
            self.steps.append(Step(8, snap=k in snaps))
            if k in snaps:
                self.nsnap += 1
                f["snaps"][k] = self.nsnap                                  # the number of the snapshot: info key snap<n>, mir<n>
        f["idle"] = len(self.steps)
        self.steps.append(Step(10))                                 # one call more: nothing is running
        self.steps.append(Step(8))
        self.settled = len(self.steps) - 1
        self.fades.append(f)
        return f


def plan_length(rooms, dest, entry, area_change, ready, f=F, intro=I):
    return len(timeline(area_change, ready, load_units(rooms[dest], camera_for(rooms[dest], entry)), f, intro))


# ------------------------------------------------------------------------------------------------ the checks
def check_fade(b, rooms, recs, f, ctx):
    """Every call of fade `f` against the model. ctx: start and dest Room, entry, area_change, ready (frames of the stand-in Ready_Screen, respawn only), respawn, rs_before and
    expect_rs as (room, x, y)."""
    dst = rooms[ctx["dest"]]
    out_area, dst_area = b.area_of[ctx["start"]], b.area_of[ctx["dest"]]
    cam = camera_for(dst, ctx["entry"])
    units = load_units(dst, cam)
    fade, intro = ctx.get("fade", F), ctx.get("intro", I)
    s4 = fade // 4
    tl = timeline(ctx["area_change"], ctx["ready"], units, fade, intro)
    calls = f["calls"]
    assert len(calls) == len(tl), (len(calls), len(tl))                                          # R13.2 to R13.5: 2 x fade + load, plus the intro
    begin = recs[f["begin"]]
    assert begin["wp_result"] == 0
    settled = recs[f["before"]]
    pal = palette_of(settled)
    hud = pal[0x0C:0x10]
    seq = begin["mu_seq"]
    music, phase_n, worst, lag = [], {}, {}, []
    for k, phase in enumerate(tl, start=1):
        n = phase_n.get(phase, 0)
        phase_n[phase] = n + 1
        step, after = recs[calls[k - 1]], recs[calls[k - 1] + 1]
        assert step["wp_result"] == (0 if k == len(tl) else 1), (k, phase, step["wp_result"])
        lvl = level_written(phase, n, s4) if phase in ("out", "in") else None
        if lvl is not None:
            write_palettes(pal, b.area_rows[out_area if phase == "out" else dst_area], lvl)
        assert palette_of(after) == mirrored(pal), (k, phase, n, lvl, palette_of(after), mirrored(pal))
        assert palette_of(after)[0x0C:0x10] == hud, (k, phase, "the HUD palette 3 changed")      # R13.2, design 4.6
        assert after["ppu_mask"] == 0x1E, (k, phase, after["ppu_mask"])                           # rendering stays on: the HUD_Band stays visible (design 4.6, R14.6)
        if step["cycles"]:
            kind = phase + (" with a palette change" if lvl is not None else " drawing the band" if phase == "intro" and n < 5 else " opening the Room" if phase == "load" and n == 0 else "")
            worst[kind] = max(worst.get(kind, 0), step["cycles"])
        if after["mu_seq"] != seq:
            assert after["mu_seq"] == seq + 1, (k, "two requests in one call")
            seq += 1
            music.append((k, after["mu_req"], after["mu_area"] if after["mu_req"] == MU_AREA else 0))
        lag.append((phase, after["lag_count"]))
    want = []
    if ctx["area_change"] or ctx["respawn"]:
        want.append((fade - s4 + 1, MU_STOP, 0))                                                      # the call that writes the black palettes (R13.6)
        if ctx["area_change"]:
            want.append((fade + 1, MU_JINGLE, 0))                                                    # the first intro frame
        want.append((len(tl) - fade + 1, MU_AREA, dst_area))                                         # the first fade-in frame (R13.7, R14.14)
    assert music == want, (music, want)
    last = recs[calls[-1] + 1]
    for k in range(1, len(calls)):                                                                # R13.8: until the fade completes the old Respawn_Location holds
        r = recs[calls[k - 1] + 1]
        assert (r["rs_room"], r["rs_x"], r["rs_y"]) == ctx["rs_before"], (k,)
    assert (last["rs_room"], last["rs_x"], last["rs_y"]) == ctx["expect_rs"], ((last["rs_room"], last["rs_x"], last["rs_y"]), ctx["expect_rs"])
    load_k = tl.index("load") + 1
    prev, at_load = recs[calls[load_k - 2] + 1], recs[calls[load_k - 1] + 1]
    assert prev["rl_index"] == ctx["start"] and at_load["rl_index"] == ctx["dest"], (prev["rl_index"], at_load["rl_index"])
    assert at_load["rl_loads"] == prev["rl_loads"] + 1 and at_load["rl_area"] == dst_area
    assert (at_load["rl_cam"], at_load["rl_type"], at_load["rl_orig"]) == (cam, dst.type, 0), (at_load["rl_cam"], cam)
    assert at_load["stream_mirror"] == int(dst.type == VERTICAL) and at_load["split_vertical"] == int(dst.type == VERTICAL)       # R13.3, R14.20
    # task 13.8: the destination Area's banks. After an Area_Intro (a text screen in the HUD bank, SPLIT_HUD_R0 = 0) the load frame keeps R0 on the HUD bank, whose font the text still needs (fade.c, FP_LOAD); R0 is set to the Area's bank in the last load frame
    want_r0 = 0 if ctx["area_change"] else b.area_r0[dst_area]
    assert (at_load["area_r0"], at_load["area_r1"]) == (want_r0, b.area_r0[dst_area] + 2)
    vertical = dst.type == VERTICAL
    win = cam % ring.RING_PIXELS if vertical else cam
    assert (at_load["camera_x"], at_load["camera_nt"], at_load["camera_y"]) == scroll_of(win, vertical), at_load       # R13.3, R14.17: the Camera of the destination
    assert at_load["rl_ring"] == (win if vertical else 0)
    assert (at_load[("ph_x", 1)], at_load[("ph_y", 1)]) == tuple(ctx["entry"]) and (at_load["ph_vx"], at_load["ph_vy"]) == (0, 0)  # R13.3
    for k in range(load_k, load_k + units):
        r = recs[calls[k - 1] + 1]
        assert r["stream_queued"] == r["stream_flushed"], (k, r["stream_queued"], r["stream_flushed"])
    assert last["ph_state"] == GROUNDED and last["fd_phase"] == 0                                 # R14.21, R14.23
    assert (last["ph_vx"], last["ph_vy"], last["ph_coyote"], last["ph_buffer"], last["ph_drop"], last["ph_land"]) == (0, 0, 0, 0, 0, 0)       # R14.16
    assert (last[("ph_x", 1)], last[("ph_y", 1)]) == tuple(ctx["entry"])
    assert recs[f["idle"]]["wp_result"] == 0 and recs[f["idle"] + 1]["mu_seq"] == last["mu_seq"]
    if ctx["respawn"]:
        assert last["wp_ready_calls"] - begin["wp_ready_calls"] == ctx["ready"] + 1               # the Ready_Screen hook runs until it returns 0
    else:
        assert last["wp_ready_calls"] == begin["wp_ready_calls"]
    lagged = sorted({ph for (ph, c0), (_, c1) in zip([("start", begin["lag_count"])] + lag, lag) if c1 != c0})
    assert set(lagged) <= {"load"}, ("a frame lagged outside the load frames", lagged)                 # R45.14: only the load frames of 9.3 may lag
    return {"worst": worst, "cam": cam, "units": units, "lag": lagged, "music": music, "length": len(calls), "recs": recs}


# The chain. Room indexes: 0 start (Horizontal_Scrolling, Meadow), 1 climb (Vertical_Scrolling, Meadow), 2 hub (Non_Scrolling, Canyon).
START_ENTRY = (24, 168)
HUB_ENTRY = (100, 168)
HUB_ENTRY2 = (180, 168)
BACK_ENTRY = (300, 168)


def build_chain(b, rooms):
    ch = Chain(b)
    CLIMB_ENTRY = (112, rooms[1].h * 16 - 64)                       # near the floor of the climb
    ch.load(0, START_ENTRY, (0, START_ENTRY))
    spec = []
    # 1. A Door within the Meadow (start to climb): no Area_Intro, no music request, the Respawn_Location unchanged
    n1 = plan_length(rooms, 1, CLIMB_ENTRY, False, 0)
    spec.append(dict(start=0, dest=1, entry=CLIMB_ENTRY, area_change=False, respawn=False, ready=0, rs_before=(0, *START_ENTRY), expect_rs=(0, *START_ENTRY),
                     f=ch.fade(TR_DOOR, door_record(1, CLIMB_ENTRY), n1, snaps=(n1,))))
    # 2. A Fade_Transition Doorway into the Canyon (climb to hub): Area_Intro, three music requests, the entry becomes the Respawn_Location
    n2 = plan_length(rooms, 2, HUB_ENTRY, True, 0)
    spec.append(dict(start=1, dest=2, entry=HUB_ENTRY, area_change=True, respawn=False, ready=0, rs_before=(0, *START_ENTRY), expect_rs=(2, *HUB_ENTRY),
                     f=ch.fade(TR_DOORWAY, fade_doorway_record(2, HUB_ENTRY), n2, snaps=(F + 30, n2))))
    # 3. A Door within the Canyon (hub to hub, another entry): the Respawn_Location stays the entry of the Area
    n3 = plan_length(rooms, 2, HUB_ENTRY2, False, 0)
    spec.append(dict(start=2, dest=2, entry=HUB_ENTRY2, area_change=False, respawn=False, ready=0, rs_before=(2, *HUB_ENTRY), expect_rs=(2, *HUB_ENTRY),
                     f=ch.fade(TR_DOOR, door_record(2, HUB_ENTRY2), n3)))
    # 4. A respawn after a death (R51.10, R51.16): Ready_Screen of 3 frames, Direct_Load of the Respawn_Location, no Area_Intro
    n4 = plan_length(rooms, 2, HUB_ENTRY, False, 3)
    spec.append(dict(start=2, dest=2, entry=HUB_ENTRY, area_change=False, respawn=True, ready=3, rs_before=(2, *HUB_ENTRY), expect_rs=(2, *HUB_ENTRY),
                     f=ch.fade("respawn", None, n4, ready=3)))
    # 5. A Door out of the Canyon into the Meadow (hub to start): the Area_Intro again (a repeat visit), the Respawn_Location moves
    n5 = plan_length(rooms, 0, BACK_ENTRY, True, 0)
    spec.append(dict(start=2, dest=0, entry=BACK_ENTRY, area_change=True, respawn=False, ready=0, rs_before=(2, *HUB_ENTRY), expect_rs=(0, *BACK_ENTRY),
                     f=ch.fade(TR_DOOR, door_record(0, BACK_ENTRY), n5, snaps=(F + 60, n5))))
    # 6. New Game or Continue (R51.5, R51.16): the Respawn_Location is the Canyon's, the Room loaded is the Meadow's; no Area_Intro even though the Area changes, no Ready frames
    n6 = plan_length(rooms, 2, HUB_ENTRY2, False, 0)
    spec.append(dict(start=0, dest=2, entry=HUB_ENTRY2, area_change=False, respawn=True, ready=0, rs_before=(2, *HUB_ENTRY2), expect_rs=(2, *HUB_ENTRY2),
                     f=ch.fade("respawn", None, n6, ready=0, rs=(2, *HUB_ENTRY2))))
    # 7. The fade duration and the Area_Intro time of the Game_Config (R13.1): 8 frames a fade (levels of 2 frames) and 60 frames of intro
    n7 = plan_length(rooms, 0, BACK_ENTRY, True, 0, 8, 60)
    spec.append(dict(start=2, dest=0, entry=BACK_ENTRY, area_change=True, respawn=False, ready=0, rs_before=(2, *HUB_ENTRY2), expect_rs=(0, *BACK_ENTRY), fade=8, intro=60,
                     f=ch.fade(TR_DOOR, door_record(0, BACK_ENTRY), n7, config=(8, 60))))
    return ch, spec


@pytest.fixture(scope="module")
def chain_run(two, rooms):
    ch, spec = build_chain(two, rooms)
    recs, result = play(two, ch.steps, FADE_READS, timeout_s=CHAIN_TIMEOUT_S)
    return recs, result, spec


def run_check(two, rooms, chain_run, i):
    recs, result, spec = chain_run
    ctx = dict(spec[i])
    f = ctx.pop("f")
    return check_fade(two, rooms, recs, f, ctx)


@emulator
def test_a_door_within_one_area_fades_with_no_intro_no_music_request_and_no_checkpoint(two, rooms, chain_run):
    info = run_check(two, rooms, chain_run, 0)
    print("door within the Meadow", info["length"], "frames; worst fade_step cycles", info["worst"], "phases with a lag frame", info["lag"])


@emulator
def test_a_fade_doorway_into_another_area_shows_the_intro_changes_the_music_and_records_the_checkpoint(two, rooms, chain_run):
    info = run_check(two, rooms, chain_run, 1)
    print("doorway into the Canyon", info["length"], "frames; worst fade_step cycles", info["worst"], "phases with a lag frame", info["lag"])


@emulator
def test_a_door_within_the_new_area_leaves_the_checkpoint_of_the_area_entry(two, rooms, chain_run):
    info = run_check(two, rooms, chain_run, 2)
    print("door within the Canyon", info["length"], "frames; worst fade_step cycles", info["worst"], "phases with a lag frame", info["lag"])


@emulator
def test_a_respawn_fades_out_shows_the_ready_screen_direct_loads_and_fades_in_with_no_intro(two, rooms, chain_run):
    info = run_check(two, rooms, chain_run, 3)
    print("respawn", info["length"], "frames; worst fade_step cycles", info["worst"], "phases with a lag frame", info["lag"])


@emulator
def test_a_door_back_into_the_first_area_shows_the_intro_again_and_moves_the_checkpoint(two, rooms, chain_run):
    info = run_check(two, rooms, chain_run, 4)
    print("door into the Meadow", info["length"], "frames; worst fade_step cycles", info["worst"], "phases with a lag frame", info["lag"])


def nametables(result, n):
    cam, nt = result.info[f"snap{n}"].split(":")
    return bytes.fromhex(nt), int(result.info[f"mir{n}"])


def check_intro_picture(b, nt, name, mirror):
    """The Area_Intro on the black playfield (R13.6, R45.25): tile rows 16, 18 and 19 blank, the name centred in tile row 17 in the Tiles of the HUD font, the Attribute_Table
    row of the band palette 3, all inside the Title_Safe_Area (pixels 16 to 239 across, 24 to 215 down)."""
    row = lambda r: nt[0x20 * r:0x20 * r + 32]      # noqa: E731  (nametable 0 is the first 1,024 bytes)
    c0 = (32 - len(name)) // 2
    assert row(17) == bytes([0] * c0 + [ord(c) - 32 for c in name] + [0] * (32 - c0 - len(name))), row(17)
    assert row(16) == bytes(32) and row(18) == bytes(32) and row(19) == bytes(32)
    assert nt[0x3E0:0x3E8] == bytes([0xFF] * 8)
    assert 16 <= c0 * 8 and (c0 + len(name)) * 8 <= 240 and 24 <= 17 * 8 and 18 * 8 <= 216          # the Title_Safe_Area
    assert mirror == 0


def check_room_picture(b, rooms, nt, mirror, dst, cam):
    """Every Metatile column or row that the destination's Camera shows is in the nametables, Tiles and Attribute_Table (R13.3)."""
    vertical = dst.type == VERTICAL
    win = cam % ring.RING_PIXELS if vertical else cam
    assert mirror == int(vertical)
    errors = []
    size = ring.RING_SLOTS if vertical else 32
    for u in visible_units(win, vertical):
        unit = cam // 16 + (u - win // 16) % size
        if unit < (dst.h if vertical else dst.w):
            errors += unit_errors(b, nt, vertical, u, dst, unit)
    assert errors == [], (len(errors), errors[:6])


@emulator
def test_the_area_intro_and_the_loaded_room_are_in_the_nametables_inside_the_title_safe_area(two, rooms, chain_run):
    recs, result, spec = chain_run
    for i, name in ((1, "CANYON"), (4, "MEADOW")):
        ctx = spec[i]
        f = ctx["f"]
        (k_mid, n_mid), (k_end, n_end) = sorted(f["snaps"].items())
        nt, mirror = nametables(result, n_mid)
        check_intro_picture(two, nt, name, mirror)
        mid = recs[f["calls"][k_mid - 1] + 1]
        assert (mid["camera_x"], mid["camera_nt"], mid["camera_y"], mid["area_r0"], mid["stream_mirror"], mid["split_vertical"]) == (0, 0, 48, 0, 0, 0), mid
        nt, mirror = nametables(result, n_end)
        dst = rooms[ctx["dest"]]
        check_room_picture(two, rooms, nt, mirror, dst, camera_for(dst, ctx["entry"]))
        assert recs[f["calls"][k_end - 1] + 1]["area_r0"] == two.area_r0[two.area_of[ctx["dest"]]]       # the destination Area's CHR bank is back for the playfield


@emulator
def test_a_fade_into_a_vertical_room_loads_its_rows_around_the_camera(two, rooms, chain_run):
    recs, result, spec = chain_run
    f = spec[0]["f"]
    (k, n), = f["snaps"].items()
    nt, mirror = nametables(result, n)
    check_room_picture(two, rooms, nt, mirror, rooms[1], camera_for(rooms[1], spec[0]["entry"]))


@emulator
def test_no_fade_writes_to_the_battery_backed_ram(two, rooms, chain_run):
    recs, result, spec = chain_run
    assert int(result.info["sram_writes"]) == 0                                    # R13.8: the Engine writes nothing at $6000 to $7FFF (the PRG-RAM holds only the Save_Slot, written by save_write of the --flow ROM alone, task 13A.4)


@emulator
def test_a_new_game_fades_into_another_area_with_no_intro_and_no_ready_frames(two, rooms, chain_run):
    info = run_check(two, rooms, chain_run, 5)
    print("new game into the Canyon", info["length"], "frames; worst fade_step cycles", info["worst"], "phases with a lag frame", info["lag"])
    assert info["music"][0][1:] == (MU_STOP, 0) and [m[1] for m in info["music"]] == [MU_STOP, MU_AREA]


# Limits of engine/docs/cpu-budget.md, section "Fade_Transition and Direct_Load (task 9.3)". fade_step is timed from its first instruction to the probe's wp_after (the return half of
# the banked call and the store of the result are inside, an upper bound; the first half of the banked call, about 85 cycles, and a call with an NMI inside are not).
CYCLE_LIMITS = {"out with a palette change": 8500, "in with a palette change": 8600, "out": 800, "in": 800, "intro drawing the band": 5800, "intro": 800,
                "ready": 800, "load opening the Room": 3000, "load": 3000}
VBLANK_LIMIT = 2273             # the NMI's PPU work (nmi to nmi_ppu_done, frame.s) must end inside vblank


@emulator
def test_the_fade_frames_stay_inside_the_cycle_budget(two, rooms, chain_run):
    from harness import run_rom
    from test_transition import NMI_LUA
    from test_world import lua_steps
    worst = {}
    for i in range(7):
        for k, v in run_check(two, rooms, chain_run, i)["worst"].items():
            worst[k] = max(worst.get(k, 0), v)
    print("worst fade_step cycles by kind of frame", worst)
    assert set(worst) <= set(CYCLE_LIMITS), set(worst) - set(CYCLE_LIMITS)
    for k, v in worst.items():
        assert v <= CYCLE_LIMITS[k], (k, v, CYCLE_LIMITS[k])
    ch, _ = build_chain(two, rooms)                                               # the same chain again, with the NMI's PPU work timed
    result = run_rom(two.rom, two.sym, NMI_LUA + lua_steps(ch.steps, FADE_READS), timeout_s=CHAIN_TIMEOUT_S, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    nmi = int(result.info["nmi_vblank_max"])
    print("NMI vblank work on the worst fade frame", nmi)
    assert 0 < nmi <= VBLANK_LIMIT, nmi


@emulator
def test_the_fade_duration_and_the_area_intro_time_follow_the_configuration(two, rooms, chain_run):
    info = run_check(two, rooms, chain_run, 6)
    assert info["length"] == 2 * 8 + info["units"] + 60                                    # R13.1, R14.9
    print("fade 8, intro 60", info["length"], "frames; worst fade_step cycles", info["worst"])


@emulator
def test_a_fade_is_refused_without_a_doorway_or_door_or_with_a_missing_room_and_takes_over_from_a_refused_scroll(two, rooms):
    """fade_begin changes nothing when tr_kind is not a Doorway or a Door (none, locked) or the destination does not exist; fade_begin_respawn the same for rs_room. A Doorway
    record whose Transition_Scroll was refused (speed 3) starts a Fade_Transition (the frame loop's fallback, task 9.4 and 9.6): the same Area, so no intro."""
    record = record_bytes(1, 1, (112, 100))                                       # a scroll Doorway (mode 0) to the climb, in the same Area
    bad = record_bytes(1, 77, HUB_ENTRY)
    at = two.sym["pp_map"]
    put = lambda rec, kind: [("pp_map", i, v, 1) for i, v in enumerate(rec)] + [("tr_rec", 0, at, 2), ("tr_kind", 0, kind, 1)]       # noqa: E731
    steps = [Step(0, [("ph_hbx", 0, 3, 1), ("ph_hby", 0, 2, 1), ("ph_hbw", 0, 10, 1), ("ph_hbh", 0, 22, 1)]),
             Step(3, [("ph_x", 1, 24, 2), ("ph_y", 1, 168, 2)], room=0), Step(8),
             Step(9, put(record, 0)),                                                  # TR_NONE
             Step(9, put(record, 3)),                                                  # TR_LOCKED
             Step(9, put(bad, 1)),                                                     # a Doorway to a Room that does not exist
             Step(9, put(door_record(77, HUB_ENTRY), 2)),                              # the same through a Door record
             Step(11, [("rs_room", 0, 99, 1)]),                                        # a Respawn_Location in a Room that does not exist
             Step(6, put(record, 1) + [("wp_speed", 0, 3, 1)]),                       # Transition_Scroll refused: speed 3
             Step(9, []),
             Step(10), Step(8)]
    recs, _ = play(two, steps, SCALARS)
    assert [r["wp_result"] for r in recs[3:9]] == [1, 1, 1, 1, 1, 1] and all(r["fd_phase"] == 0 for r in recs[3:8])
    assert recs[9]["wp_result"] == 0 and recs[9]["fd_phase"] == 1 and recs[9]["fd_flags"] == 0
    assert recs[10]["wp_result"] == 1 and recs[10]["mu_seq"] == 0

"""Task 9.2: the Transition_Scroll (engine/src/transition.c; R12.1 to R12.17, R11.6 to R11.8, R10.18, R14.11; design 4.1, 4.3, 4.4, 4.5; property P35).

The ROM is the task 9 test ROM of games/template (`nesbuild build games/template --world-probe`). The steps of test_world.py drive the probe of
engine/src/world_probe.c: operation 6 is transition_begin(speed), 7 one transition_step, 8 a wait_frame (the NMI writes the frame that step 7 staged). After each
frame the script records the Engine state and dumps the nametables and the MMC3 mirroring register, and the Python side checks every frame against a model
that does not read the ROM:
  - the scroll step: the Playfield window of the ring moves by exactly Transition_Speed pixels a frame, and the PPU scroll registers that the NMI wrote show it;
  - the mirroring: vertical along a horizontal Transition_Axis, horizontal along a vertical one, in the register itself (R12.12, R12.13);
  - the Player: the screen position of frame n is exit + floor((entry - exit) * n / N) on each axis, and the last frame is the Entry_Position (R12.10, R12.17, P35);
  - no gap (R12.8, R12.11): every Metatile column or row that is at least partly inside the window holds the outgoing Room's unit or the destination's unit
    that belongs there, Tiles and Attribute_Table quadrants, on every frame;
  - the outgoing Room's Sprites move with the outgoing screen and vanish when they leave the Playfield (R12.7);
  - the end: N = 256 / speed (192 / speed) frames exactly (R12.5, R12.6), the Camera at the destination bound that adjoins the Doorway (R12.16), the Player
    standing at the Entry_Position with zero velocity (R14.11), and the Camera then follows the Player and streams from the destination's ring origin.
Two chains of four Transition_Scrolls each cover both axes, both directions, all three Room_Types and both mirroring switches, for each Transition_Speed 1, 2, 4 and 8."""
import random

import pytest

from harness import ring
from test_world import (HORIZONTAL, NON, TEMPLATE, VERTICAL, Built, Step, center_writes, hero_hitbox, play)

emulator = pytest.mark.emulator

LEFT, RIGHT, UP, DOWN = range(4)
GROUNDED, IN_TRANSITION = 0, 8
OAM_FIRST, OAM_COUNT = 10, 5          # the OAM entries that hold the outgoing Room's Sprites in these tests (the last one is hidden from the start)
TX_BAD_PHASE, TX_UNALIGNED, TX_ODD_COLUMN = 0x08, 0x10, 0x80      # tx_flags: the reasons of a refusal (transition.c)
SPEEDS = (1, 2, 4, 8)
SEED = 92

READS = [("wp_result", 0, 1), ("tx_s", 0, 2), ("tx_px", 0, 2), ("tx_py", 0, 2), ("tx_flags", 0, 1), ("tx_w0u", 0, 1), ("camera_x", 0, 1), ("camera_nt", 0, 1),
         ("camera_y", 0, 1), ("stream_mirror", 0, 1), ("split_vertical", 0, 1), ("rl_cam", 0, 2), ("rl_ring", 0, 2), ("rl_orig", 0, 1), ("rl_type", 0, 1),
         ("rl_index", 0, 1), ("ph_x", 1, 2), ("ph_y", 1, 2), ("ph_vx", 0, 2), ("ph_vy", 0, 2), ("ph_state", 0, 1), ("lag_count", 0, 1), ("stream_queued", 0, 1),
         ("stream_flushed", 0, 1), ("tr_kind", 0, 1), ("ppu_mask", 0, 1)] + [("oam_buf", 4 * OAM_FIRST + i, 1) for i in range(4 * OAM_COUNT)]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(TEMPLATE, tmp_path_factory.mktemp("transition"))


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


# ------------------------------------------------------------------------------------------------ the model of one transition
class Room:
    def __init__(self, b, index):
        r = b.rooms[index]
        h = r["header"]
        self.index, self.type, self.w, self.h, self.map = index, h["type"], h["width"], h["height"], r["map"]
        self.cam_max = (self.w * 16 - 256) if self.type == HORIZONTAL else (self.h * 16 - 192) if self.type == VERTICAL else 0
        self.doorways = r["doorways"]

    def cell(self, col, row):
        return self.map[row * self.w + col]


class Ring:
    """Where a Room sits in the nametables: the mirroring (0 vertical: horizontal ring of 32 columns; 1 horizontal: vertical ring of 27 slots) and the origin."""

    def __init__(self, mirror, origin):
        self.mirror, self.origin = mirror, origin


def visible_units(win, axis_v):
    """Ring units (columns or slots) that are at least partly inside the Playfield window that starts at ring pixel `win`."""
    if axis_v:
        return [(u % ring.RING_SLOTS) for u in range(win // 16, (win + 191) // 16 + 1)]
    return [(u % 32) for u in range(win // 16, (win + 255) // 16 + 1)]


def unit_errors(b, nt, axis_v, u, room, unit):
    """The Tiles and the Attribute_Table quadrants of Room `room`'s Metatile column (horizontal ring) or row (vertical ring) `unit`, at ring unit u."""
    errors = []
    if not axis_v:
        base = (u >> 4) * 0x400
        q = u & 15
        for r in range(12):
            idx = room.cell(unit, r)
            for sy, sx, arr in ((0, 0, b.tl), (0, 1, b.tr), (1, 0, b.bl), (1, 1, b.br)):
                at = base + (6 + 2 * r + sy) * 32 + 2 * q + sx
                if nt[at] != arr[idx]:
                    errors.append(f"ring column {u} row {r}: tile {nt[at]}, want {arr[idx]} (Room {room.index} column {unit})")
            att = nt[base + 0x3C0 + ((6 + 2 * r) // 4) * 8 + q // 2]
            got = (att >> (2 * ((q & 1) + 2 * (((6 + 2 * r) // 2) % 2)))) & 3
            if got != b.palette(idx):
                errors.append(f"ring column {u} row {r}: palette {got}, want {b.palette(idx)} (Room {room.index} column {unit})")
        return errors
    a0 = ring.slot_address(u) - 0x2000
    _, _, half = ring.attribute_row(u)
    for i in range(16):
        idx = room.cell(i, unit)
        for sy, sx, arr in ((0, 0, b.tl), (0, 1, b.tr), (1, 0, b.bl), (1, 1, b.br)):
            if nt[a0 + sy * 32 + 2 * i + sx] != arr[idx]:
                errors.append(f"slot {u} metatile {i}: tile {nt[a0 + sy * 32 + 2 * i + sx]}, want {arr[idx]} (Room {room.index} row {unit})")
        att = nt[ring.attribute_address(u) - 0x2000 + i // 2]
        got = (att >> (2 * ((i & 1) + 2 * half))) & 3
        if got != b.palette(idx):
            errors.append(f"slot {u} metatile {i}: palette {got}, want {b.palette(idx)} (Room {room.index} row {unit})")
    return errors


def scroll_of(win, axis_v):
    """(camera_x, camera_nt, camera_y) that show the window starting at ring pixel `win`."""
    if axis_v:
        y, nt = ring.scroll_for(win)
        return 0, nt, y
    return win & 255, (win >> 8) & 1, 48


def outgoing_w0u(out, cam, orig, mirror, axis_v):
    """The ring unit of the first unit of the outgoing screen in the ring of the Transition_Axis (the mirroring switch moves a Non_Scrolling Room's page)."""
    if out.type == HORIZONTAL:
        return ((cam + 16 * orig) % 512) // 16
    if out.type == VERTICAL:
        return ((cam + 16 * orig) % ring.RING_PIXELS) // 16
    if mirror == axis_v:
        return orig
    if mirror == 0:                         # horizontal ring origin 0 (NT0, page A) or 16 (NT1, page B) to vertical ring slot 0 or 15
        return {0: 0, 16: 15}[orig]
    return {0: 0, 15: 16}[orig]


@pytest.fixture(scope="module")
def rooms(built):
    return [Room(built, i) for i in range(len(built.rooms))]


def record_bytes(direction, dest, entry, region=(0, 0, 256, 256)):
    """A Doorway record of rooms.py (19 bytes) with the fields the transition reads: the region (x, y, w, h; by default the whole 256 by 256 pixels, so that the kept
    coordinate of a Transition_Scroll is not clamped), the direction, the destination Room, the Entry_Position, the mode (scroll)."""
    u16 = lambda *v: b"".join(int(x).to_bytes(2, "little") for x in v)      # noqa: E731
    return bytes([0]) + u16(*region) + bytes([direction, dest, 0]) + u16(*entry) + bytes([0, 0, 0xFF])


def sprite_writes(rng, axis_v):
    """The outgoing Room's Sprites at the first frame of the transition: four on the Playfield, the fifth hidden (Y = $FF). Returns the writes and the OAM bytes."""
    oam = []
    for i in range(OAM_COUNT - 1):
        oam += [rng.randint(40, 230), rng.randint(1, 250), rng.randint(0, 3), rng.randint(0, 255)]
    oam += [0xFF, 7, 0, 100]
    return [("oam_buf", 4 * OAM_FIRST + i, v, 1) for i, v in enumerate(oam)], oam


def kept(start, lo, length, ho, hb):
    """The kept coordinate of a Transition_Scroll (R12.10, R12.17): `start` clamped so that the hitbox [p + ho, p + ho + hb) lies in the span [lo, lo + length)."""
    return max(lo - ho, min(start, lo + length - hb - ho))
def move_sprites(oam, axis_v, fwd, sp):
    out = list(oam)
    for i in range(0, len(out), 4):
        if out[i] == 0xFF:
            continue
        if axis_v:
            v = out[i] - sp if fwd else out[i] + sp
            if v < 47 or v > 238:
                out[i] = 0xFF
            else:
                out[i] = v
        else:
            v = out[i + 3] - sp if fwd else out[i + 3] + sp
            if v < 0 or v > 255:
                out[i] = 0xFF
            else:
                out[i + 3] = v
    return out


# ------------------------------------------------------------------------------------------------ one chain of transitions
def doorway_case(room, direction):
    """A Player_Position inside the Doorway of `room` with that direction, and the velocity that moves into it (for triggers_test)."""
    ox, oy, w, h = hero_hitbox()
    d = next(d for d in room.doorways if d["direction"] == ["left", "right", "up", "down"][direction])
    rx, ry, rw, rh = d["region"]
    x = rx + rw // 2 - ox - w // 2
    y = ry + rh - oy - h if direction in (LEFT, RIGHT) else ry + rh // 2 - oy - h // 2
    vx, vy = {LEFT: (-0x180, 0), RIGHT: (0x180, 0), UP: (0, -0x300), DOWN: (0, 0x300)}[direction]
    return x, y, vx, vy, d


def chain_steps(b, rooms, start_room, start_pos, legs, speed, rng):
    """Steps that load `start_room` with the Player at start_pos and run each leg: (direction, destination, entry, trigger) with a synthetic record in pp_map, or, with
    trigger, the real Doorway of the Room found by triggers_test. Every frame of a transition is op 7 then op 8 (snapshot). After a leg that ends in a
    scrolling Room, the Player walks 192 pixels into it and back (op 5 frames) with a snapshot at the far point and at the end."""
    ox, oy, w, h = hero_hitbox()
    steps = [Step(0, [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1)])]
    steps.append(Step(3, [("ph_x", 1, start_pos[0], 2), ("ph_y", 1, start_pos[1], 2)], room=start_room))
    plan = []
    for direction, dest, entry, trigger, *region in legs:
        mark = {"direction": direction, "dest": dest, "entry": entry, "trigger_leg": trigger, "region": region[0] if region else (0, 0, 256, 256)}
        if trigger:
            mark["trigger"] = len(steps)
            steps.append(Step(2, [("ph_state", 0, GROUNDED, 1), ("ph_paused", 0, 0, 1), ("tr_sealed", 0, 0, 1), ("tr_gates", 0, 0, 1), ("tr_prev", 0, 0, 1)], pad=0))
            mark["trigger_writes"] = steps[-1]
        else:
            rec = record_bytes(direction, dest, entry, mark["region"])
            pre = [("pp_map", i, v, 1) for i, v in enumerate(rec)] + [("tr_rec", 0, b.sym["pp_map"], 2), ("ph_state", 0, IN_TRANSITION, 1)]
            steps.append(Step(0, pre))
        sw, oam = sprite_writes(rng, direction >= UP)
        mark["oam"] = oam
        steps.append(Step(8))                   # start at the top of a frame, as the frame loop does (the room_load of the probe returns in the middle of one)
        mark["begin"] = len(steps)
        steps.append(Step(6, sw + [("wp_speed", 0, speed, 1), ("tx_oam_first", 0, OAM_FIRST, 1), ("tx_oam_count", 0, OAM_COUNT, 1)]))
        n = (192 if direction >= UP else 256) // speed
        mark["frames"] = []
        for _ in range(n):
            mark["frames"].append(len(steps))
            steps.append(Step(7))
            steps.append(Step(8, snap=True))
        dest_room = rooms[dest]
        if dest_room.type != NON:
            axis = VERTICAL if dest_room.type == VERTICAL else HORIZONTAL
            px = entry[1] if axis == VERTICAL else entry[0]
            c0 = px + ((oy + h // 2) if axis == VERTICAL else (ox + w // 2))
            sign = 1 if direction in (RIGHT, DOWN) else -1
            walk = [c0 + sign * 8 * k for k in range(1, 25)] + [c0 + sign * 8 * k for k in range(23, -1, -1)]
            mark["walk"] = []
            for i, c in enumerate(walk):
                mark["walk"].append(len(steps))
                steps.append(Step(5, center_writes(axis, c), snap=(i in (23, len(walk) - 1))))
            mark["walk_centers"] = walk
        plan.append(mark)
    return steps, plan


def fill_trigger_writes(b, rooms, steps, plan, start_room):
    """For each leg that uses the Room's own Doorway: put the Player in that Doorway, moving into it (the Room is the previous leg's destination)."""
    here = start_room
    for mark in plan:
        if not mark["trigger_leg"]:
            here = mark["dest"]
            continue
        x, y, vx, vy, d = doorway_case(rooms[here], mark["direction"])
        st = mark["trigger_writes"]
        st.w += [("ph_x", 1, x, 2), ("ph_y", 1, y, 2), ("ph_vx", 0, vx, 2), ("ph_vy", 0, vy, 2)]
        assert (mark["dest"], mark["entry"]) == (d["dest_room"], tuple(d["entry"]))
        here = mark["dest"]


def check_chain(b, rooms, start_room, start_pos, plan, speed, recs, result):
    snaps = {}
    n_snap = 0
    for i, s in enumerate(STEPS_OF[id(plan)]):
        if s.snap:
            n_snap += 1
            cam, nt = result.info[f"snap{n_snap}"].split(":")
            snaps[i] = (int(cam), bytes.fromhex(nt), int(result.info[f"mir{n_snap}"]))
    here = rooms[start_room]
    load = recs[1]
    cam, orig, mirror = load["rl_cam"], load["rl_orig"], 1 if here.type == VERTICAL else 0
    assert orig == 0 and load["stream_mirror"] == mirror
    px, py = start_pos
    worst = 0
    summary = []
    for leg, mark in enumerate(plan):
        direction, dest, entry = mark["direction"], mark["dest"], mark["entry"]
        axis_v, fwd = direction >= UP, direction in (RIGHT, DOWN)
        L, M, ring_px = (12, ring.RING_SLOTS, ring.RING_PIXELS) if axis_v else (16, 32, 512)
        out, dst = here, rooms[dest]
        if mark["trigger_leg"]:
            t = recs[mark["trigger"]]
            assert t["tr_kind"] == 1 and t["ph_state"] == IN_TRANSITION, (leg, t)
            px, py = t[("ph_x", 1)], t[("ph_y", 1)]
        begin = recs[mark["begin"]]
        assert begin["wp_result"] == 0, (leg, "transition_begin refused", begin)
        w0u = outgoing_w0u(out, cam, orig, mirror, axis_v)
        assert begin["tx_w0u"] == w0u and not begin["tx_flags"] & TX_BAD_PHASE, (leg, begin["tx_w0u"], w0u, begin["tx_flags"])
        cu = 0 if fwd else dst.cam_max // 16
        new_orig = (w0u + (L if fwd else -L) - cu) % M
        assert begin["rl_orig"] == new_orig and begin["rl_index"] == dest, (leg, begin["rl_orig"], new_orig)
        out_first = cam // 16 if out.type != NON else 0
        sx0 = s16(px) - (cam if out.type == HORIZONTAL else 0)
        sy0 = s16(py) - (cam if out.type == VERTICAL else 0)
        ex = entry[0] - (0 if axis_v else cu * 16)
        ey = entry[1] - (cu * 16 if axis_v else 0)
        ox, oy, hw, hh = hero_hitbox()
        rx, ry, rw, rh = mark["region"] if not mark["trigger_leg"] else next(d for d in out.doorways if d["direction"] == ["left", "right", "up", "down"][direction])["region"]
        if axis_v:                                                                  # the other axis keeps the start value, clamped into the Doorway span
            ex = kept(sx0, rx, rw, ox, hw)
        else:
            ey = kept(sy0, ry, rh, oy, hh)
        frames = mark["frames"]
        N = len(frames)
        assert N == (192 if axis_v else 256) // speed                               # R12.6
        oam = mark["oam"]
        for n, at in enumerate(frames, start=1):
            step, after = recs[at], recs[at + 1]
            s = n * speed
            assert step["wp_result"] == (0 if n == N else 1), (leg, n, step["wp_result"])
            assert step["tx_s"] == s, (leg, n, step["tx_s"])
            win = (w0u * 16 + (s if fwd else -s)) % ring_px
            assert (after["camera_x"], after["camera_nt"], after["camera_y"]) == scroll_of(win, axis_v), (leg, n, win, after)   # the scroll step, in the PPU registers
            assert after["stream_mirror"] == int(axis_v) and snaps[at + 1][2] & 1 == int(axis_v), (leg, n, "mirroring")       # R12.12, R12.13
            assert after["split_vertical"] == int(axis_v)
            assert after["ppu_mask"] == 0x1E, (leg, n, after["ppu_mask"])                  # R12.9: background and Sprites on, the shadow the NMI writes
            want_x = sx0 + ((ex - sx0) * n) // N
            want_y = sy0 + ((ey - sy0) * n) // N
            assert (s16(step["tx_px"]), s16(step["tx_py"])) == (want_x, want_y), (leg, n, s16(step["tx_px"]), s16(step["tx_py"]), want_x, want_y)   # R12.10
            oam = move_sprites(oam, axis_v, fwd, speed)
            got = [step[("oam_buf", 4 * OAM_FIRST + i)] for i in range(4 * OAM_COUNT)]
            assert got == oam, (leg, n, got, oam)                                                                            # R12.7
            assert after["lag_count"] == begin["lag_count"] and after["stream_queued"] == after["stream_flushed"], (leg, n, after)    # no lag frame, every entry written
            if step["cycles"]:
                worst = max(worst, step["cycles"])
            nt = snaps[at + 1][1]
            errors = []
            units = visible_units(win, axis_v)
            if n == N and fwd and dst.type != NON:
                units = units + [(w0u + 2 * L) % M]                 # the unit ahead of the destination screen (the Camera's Streaming needs it, R10.19)
            for u in units:
                if fwd:
                    d = (u - w0u) % M
                    room, unit = (out, out_first + d) if d < L else (dst, d - L)
                else:
                    e = (u - (w0u - L)) % M
                    room, unit = (dst, cu + e) if e < L else (out, out_first + e - L)
                if n < N or room is dst:
                    errors += unit_errors(b, nt, axis_v, u, room, unit)
            assert errors == [], (leg, "frame", n, "of", N, len(errors), errors[:6])                                       # R12.8, R12.11
        last = recs[frames[-1]]
        assert last["rl_cam"] == cu * 16 and last["rl_type"] == dst.type, (leg, last["rl_cam"], cu)                         # R12.16
        final = (ex, entry[1]) if axis_v else (entry[0], ey)
        assert (last[("ph_x", 1)], last[("ph_y", 1)]) == final, (leg, last[("ph_x", 1)], last[("ph_y", 1)], final)          # R12.17, P35: the Entry_Position on the Transition_Axis, the clamped start on the other
        assert (last["ph_vx"], last["ph_vy"], last["ph_state"]) == (begin["ph_vx"], begin["ph_vy"], GROUNDED)             # the velocity is kept (R14.23); rules.c arrive restores AIRBORNE
        assert (s16(last["tx_px"]), s16(last["tx_py"])) == (ex, ey)
        summary.append((out.index, dest, "LRUD"[direction], N, w0u, new_orig))
        here, cam, orig, mirror = dst, cu * 16, new_orig, int(axis_v)
        px, py = final
        if "walk" in mark:
            kind = dst.type
            cam_now = cam
            from test_world import follow
            for c, at in zip(mark["walk_centers"], mark["walk"]):
                cam_now = follow(cam_now, c, kind, dst.cam_max)
                r = recs[at]
                assert r["rl_cam"] == cam_now, (leg, "walk", c, r["rl_cam"], cam_now)
                ring_win = (cam_now + 16 * orig) % (ring.RING_PIXELS if kind == VERTICAL else 512)
                assert (r["camera_x"], r["camera_nt"], r["camera_y"]) == scroll_of(ring_win, kind == VERTICAL), (leg, "walk", c, r)
                if at in snaps:
                    nt = snaps[at][1]
                    errors = []
                    for u in visible_units(ring_win, kind == VERTICAL):
                        unit = cam_now // 16 + (u - ring_win // 16) % (ring.RING_SLOTS if kind == VERTICAL else 32)
                        errors += unit_errors(b, nt, kind == VERTICAL, u, dst, unit)
                    assert errors == [], (leg, "walk", c, cam_now, len(errors), errors[:6])
            assert cam_now == cam, (leg, "the walk returns to the bound", cam_now, cam)
    return worst, summary


STEPS_OF = {}


def run_chain(b, rooms, start_room, start_pos, legs, speed, writes=None):
    """legs: (direction, destination, entry); a destination of None takes the Room's own Doorway of that direction through triggers_test (its destination and its
    Entry_Position are those that the Build_Tool wrote)."""
    rng = random.Random(SEED + speed + 10 * start_room)
    here, resolved = start_room, []
    for direction, dest, entry, *region in legs:
        if dest is None:
            d = doorway_case(rooms[here], direction)[4]
            resolved.append((direction, d["dest_room"], tuple(d["entry"]), True))
        else:
            resolved.append((direction, dest, tuple(entry), False, *region))
        here = resolved[-1][1]
    steps, plan = chain_steps(b, rooms, start_room, start_pos, resolved, speed, rng)
    fill_trigger_writes(b, rooms, steps, plan, start_room)
    for leg, w in (writes or {}).items():               # writes before a synthetic leg: the Player's velocity as it was when the Doorway was crossed
        steps[plan[leg]["begin"] - 2].w += w
    STEPS_OF[id(plan)] = steps
    recs, result = play(b, steps, READS, timeout_s=270)
    return check_chain(b, rooms, start_room, start_pos, plan, speed, recs, result)


# Chain 1, through the template's real Doorways (triggers_test finds them): start right to hub (Horizontal_Scrolling to Non_Scrolling, the Camera of start at its right
# bound), hub up to climb (the mirroring switches from vertical to horizontal; the destination Camera is the bottom bound), climb down to hub, hub left to start (the
# mirroring switches back). Chain 2, with records of every direction the template's Rooms do not have: hub right to start (into a scrolling Room at Camera 0), start left
# to hub, hub down to climb (Camera 0), climb up to hub, hub right to start again (the hub's vertical ring origin to the horizontal one).
CHAIN1_LEGS = [(RIGHT, None, None), (UP, None, None), (DOWN, None, None), (LEFT, None, None)]


def chain2_legs():
    return [(RIGHT, 0, (40, 168)), (LEFT, 2, (200, 168)), (DOWN, 1, (112, 24)), (UP, 2, (112, 150)), (RIGHT, 0, (24, 160))]


@emulator
@pytest.mark.parametrize("speed", SPEEDS)
def test_every_frame_of_the_template_doorway_transitions_scrolls_carries_the_player_and_leaves_no_gap(built, rooms, speed):
    worst, summary = run_chain(built, rooms, 0, (740, 168), CHAIN1_LEGS, speed)
    print("speed", speed, "legs (from, to, direction, frames, outgoing ring unit, destination origin)", summary, "worst transition_step cycles", worst)
    assert [x[:3] for x in summary] == [(0, 2, "R"), (2, 1, "U"), (1, 2, "D"), (2, 0, "L")]


@emulator
@pytest.mark.parametrize("speed", SPEEDS)
def test_every_frame_of_the_other_directions_scrolls_carries_the_player_and_leaves_no_gap(built, rooms, speed):
    worst, summary = run_chain(built, rooms, 2, (100, 168), chain2_legs(), speed)
    print("speed", speed, "legs", summary, "worst transition_step cycles", worst)
    assert [x[:3] for x in summary] == [(2, 0, "R"), (0, 2, "L"), (2, 1, "D"), (1, 2, "U"), (2, 0, "R")]


# ------------------------------------------------------------------------------------------------ Rooms of other sizes
def sized_project(tmp_path_factory, name, width, height):
    import shutil
    import make_template
    root = tmp_path_factory.mktemp(name)
    game = root / (name + "_game")
    shutil.copytree(TEMPLATE, game)
    make_template.write_maps(game, width, height)         # the generator still writes 13-row Rooms: trim them as the project was (task 30.7), then put back the config the trim moved
    import trim_room_row
    assert trim_room_row.trim_project(game) == []
    shutil.copy(TEMPLATE / "config" / "starting_state.yaml", game / "config" / "starting_state.yaml")
    return Built(game, root)


@pytest.fixture(scope="module")
def second(tmp_path_factory):
    """The template with a Horizontal_Scrolling Room 100 Metatiles wide and a Vertical_Scrolling Room 120 tall (the ring of 27 slots wraps several times)."""
    return sized_project(tmp_path_factory, "transition_second", 100, 120)


@emulator
@pytest.mark.parametrize("speed", SPEEDS)
def test_rooms_of_other_widths_and_heights_scroll_in_and_out_with_no_gap(second, speed):
    """R12.5 to R12.17 with Rooms whose sizes differ from the Non_Scrolling hub: a 100 wide Room (its right end is at ring column 20, so the hub lands at origin 4 and the
    way back must find the 100 wide Room's origin again) and a 120 tall Room (destination Camera 1,728, the bottom bound, and an origin of 15), then from the hub's
    vertical ring origin back into the horizontal ring."""
    rooms = [Room(second, i) for i in range(len(second.rooms))]
    assert [(r.type, r.w, r.h) for r in rooms] == [(HORIZONTAL, 100, 12), (VERTICAL, 16, 120), (NON, 16, 12)]
    worst1, s1 = run_chain(second, rooms, 0, (1540, 168), [(RIGHT, None, None), (LEFT, None, None)], speed)
    worst2, s2 = run_chain(second, rooms, 2, (100, 168), [(UP, None, None), (DOWN, None, None), (RIGHT, 0, (40, 168)), (LEFT, 2, (200, 168))], speed)
    print("speed", speed, s1, s2, "worst transition_step cycles", max(worst1, worst2))
    assert [x[5] for x in s1] == [4, 0] and [x[5] for x in s2] == [15, 0, 16, 0]


@emulator
def test_a_scroll_keeps_the_other_coordinate_and_the_velocity_and_clamps_a_start_outside_the_span(built):
    """R12.10, R12.17, P35 with synthetic Doorway records in the template: every frame has the Transition_Axis going from the exit to the Entry_Position and the other
    axis fixed at the start value clamped into the span (check_chain computes both for every frame and the last frame). Leg 1, a jump through a right Doorway: the hub
    to the start Room at y 168 with the Entry_Position y 20, velocity (384, -300) kept (the arrival code keeps AIRBORNE, test_rules.py). Leg 2, a walk through a left
    Doorway at y 168 (the Entry_Position y 20 again) whose span starts at y 200, below the start: the Player moves down so that the hitbox starts at 200. Leg 3, a vertical transition down to the climb keeps x 200 (the Entry_Position x is 112). Leg 4, a start outside the
    span: the up Doorway covers x 96 to 159, so the start x 200 moves back so that the hitbox ends at 159."""
    rooms = [Room(built, i) for i in range(len(built.rooms))]
    ox, oy, w, h = hero_hitbox()
    assert kept(168, 200, 56, oy, h) == 200 - oy != 168
    assert kept(200, 96, 64, ox, w) == 159 - ox - w + 1 and kept(200, 96, 64, ox, w) != 200       # the model clamps
    legs = [(RIGHT, 0, (40, 20)), (LEFT, 2, (200, 20), (0, 200, 256, 56)), (DOWN, 1, (112, 24)), (UP, 2, (112, 150), (96, 0, 64, 16))]
    worst, summary = run_chain(built, rooms, 2, (200, 168), legs, 4, writes={0: [("ph_vx", 0, 384, 2), ("ph_vy", 0, -300, 2)], 1: [("ph_vx", 0, -64, 2), ("ph_vy", 0, 0, 2)]})
    assert [x[1] for x in summary] == [0, 2, 1, 2]
# ------------------------------------------------------------------------------------------------ refusals
REFUSE_READS = [("wp_result", 0, 1), ("tx_flags", 0, 1), ("rl_index", 0, 1), ("rl_type", 0, 1), ("rl_cam", 0, 2), ("rl_cam_max", 0, 2), ("rl_ring", 0, 2),
                ("rl_orig", 0, 1), ("rl_blob", 0, 2), ("stream_map", 0, 2), ("stream_w", 0, 2), ("stream_mirror", 0, 1), ("stream_cam_x", 0, 1),
                ("stream_cam_nt", 0, 1), ("stream_cam_y", 0, 1), ("stream_queued", 0, 1), ("ph_x", 1, 2), ("ph_y", 1, 2), ("ph_state", 0, 1), ("bank_r7", 0, 1)]
KEEP = [(k, o) if o else k for k, o, _ in REFUSE_READS if k not in ("wp_result", "tx_flags")]


def refusal_steps(b, start_room, start_pos, attempts):
    """Load the Room, then for each attempt (direction, dest, entry, mode, speed) write the record and call transition_begin."""
    ox, oy, w, h = hero_hitbox()
    steps = [Step(0, [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1)]),
             Step(3, [("ph_x", 1, start_pos[0], 2), ("ph_y", 1, start_pos[1], 2)], room=start_room), Step(0, [("ph_state", 0, IN_TRANSITION, 1)])]
    for direction, dest, entry, mode, speed in attempts:
        rec = bytearray(record_bytes(direction, dest, entry))
        rec[16] = mode
        steps.append(Step(6, [("pp_map", i, v, 1) for i, v in enumerate(rec)] + [("tr_rec", 0, b.sym["pp_map"], 2), ("wp_speed", 0, speed, 1)]))
    return steps


def check_refused(recs, first, reasons):
    before = recs[first - 1]
    for r, reason in zip(recs[first:], reasons):
        assert r["wp_result"] == 1, r
        assert r["tx_flags"] == reason, (r["tx_flags"], reason)
        changed = [k for k in KEEP if r[k] != before[k]]
        assert changed == [], (changed, r, before)


@emulator
def test_a_doorway_that_cannot_scroll_is_refused_and_changes_nothing(built):
    """transition_begin refuses (TX_REFUSED) a Fade_Transition record, a Transition_Speed other than 1, 2, 4 and 8 (R12.2 is the Build_Tool's check; the Engine does not
    trust it), a Transition_Axis that does not fit the outgoing or the destination Room_Type (R11.6, R11.7), and an Entry_Position more than a byte off the destination's
    screen on the Transition_Axis; the Room, the Camera, the ring, the data window, the staged picture and the Player are left exactly as they were."""
    h = [(RIGHT, 2, (32, 168), 1, 4),          # the Fade_Transition mode
         (RIGHT, 2, (32, 168), 0, 3), (RIGHT, 2, (32, 168), 0, 16), (RIGHT, 2, (32, 168), 0, 0),
         (UP, 2, (112, 24), 0, 4), (DOWN, 2, (112, 24), 0, 4),        # a vertical axis out of a Horizontal_Scrolling Room
         (RIGHT, 1, (112, 24), 0, 4),          # a horizontal axis into a Vertical_Scrolling Room
         (RIGHT, 2, (300, 168), 0, 4), (LEFT, 0, (100, 168), 0, 4)]    # the entry off the destination's screen on the Transition_Axis (start ends at Camera 512); the other coordinate of the Entry_Position is not read after a Transition_Scroll (R12.10), so it cannot refuse
    steps = refusal_steps(built, 0, (740, 168), h)
    recs, _ = play(built, steps, REFUSE_READS)
    check_refused(recs, 3, [0] * len(h))
    v = [(LEFT, 2, (32, 168), 0, 4), (RIGHT, 0, (32, 168), 0, 4), (UP, 0, (32, 168), 0, 4)]     # a horizontal axis out of a Vertical_Scrolling Room, a vertical one into a horizontal Room
    steps = refusal_steps(built, 1, (112, 300), v)
    recs, _ = play(built, steps, REFUSE_READS)
    check_refused(recs, 3, [0] * len(v))


@emulator
def test_a_scroll_that_starts_with_the_camera_off_a_16_pixel_line_is_refused_and_changes_nothing(built):
    """Task 9.7. A Doorway region deeper than 8 pixels (a warning, R11.21) can trigger while the Camera is between two 16 pixel lines. The window of the transition starts
    on a unit line, so the picture would jump by up to 15 pixels on the first frame (measured before the fix: 2 pixels sideways at Camera 290, 9 vertically at 409). The
    Engine now refuses with TX_UNALIGNED, as for TX_BAD_PHASE, and changes nothing; the frame loop runs a Fade_Transition for that Doorway (rules.c, TF_FALLBACK).
    Sideways at Camera 290 (a unit of 18, so the odd-column refusal does not hide it) and vertically at Camera 409, in both directions, then the same Rooms with the Camera on a line scroll."""
    for room, pos, attempts in ((0, (410, 168), [(RIGHT, 2, (32, 168), 0, 4), (LEFT, 2, (200, 168), 0, 4)]), (1, (112, 500), [(UP, 2, (112, 150), 0, 4), (DOWN, 2, (112, 24), 0, 4)])):
        recs, _ = play(built, refusal_steps(built, room, pos, attempts), REFUSE_READS)
        assert recs[2]["rl_cam"] % 16 != 0, recs[2]["rl_cam"]
        check_refused(recs, 3, [TX_UNALIGNED] * len(attempts))
    for room, pos, attempt in ((0, (740, 168), (RIGHT, 2, (32, 168), 0, 4)), (1, (112, 700), (UP, 2, (112, 150), 0, 4))):
        recs, _ = play(built, refusal_steps(built, room, pos, [attempt]), REFUSE_READS)
        assert recs[2]["rl_cam"] % 16 == 0 and recs[3]["wp_result"] == 0, (room, recs[2]["rl_cam"], recs[3]["wp_result"])


@emulator
def test_a_non_scrolling_room_outside_one_nametable_page_refuses_the_mirroring_switch(second):
    """Design gap (guide, open items): the 100 wide Room's right end is at ring column 20, so the hub arrives at horizontal ring origin 4, across NT0 and NT1. The mirroring
    switch of R12.13 cannot keep that picture, so an up Doorway refuses with TX_BAD_PHASE and changes nothing, while the left Doorway (same mirroring) still scrolls."""
    rooms = [Room(second, i) for i in range(len(second.rooms))]
    rng = random.Random(SEED)
    legs = [(RIGHT, 2, tuple(doorway_case(rooms[0], RIGHT)[4]["entry"]), False)]
    steps, plan = chain_steps(second, rooms, 0, (1540, 168), legs, 4, rng)
    first = len(steps)
    rec = record_bytes(UP, 1, (112, 1856))
    steps.append(Step(0))
    steps.append(Step(6, [("pp_map", i, v, 1) for i, v in enumerate(rec)] + [("tr_rec", 0, second.sym["pp_map"], 2), ("wp_speed", 0, 4, 1)]))
    rec = record_bytes(LEFT, 0, (1540, 168))
    steps.append(Step(6, [("pp_map", i, v, 1) for i, v in enumerate(rec)] + [("tr_rec", 0, second.sym["pp_map"], 2), ("wp_speed", 0, 4, 1)]))
    recs, _ = play(second, steps, REFUSE_READS + [("tx_w0u", 0, 1)])
    assert recs[first]["rl_index"] == 2 and recs[first]["rl_orig"] == 4 and recs[first]["stream_mirror"] == 0
    check_refused(recs, first + 1, [TX_BAD_PHASE])
    assert recs[first + 2]["wp_result"] == 0 and recs[first + 2]["tx_w0u"] == 4 and recs[first + 2]["rl_orig"] == 0     # 4 - 16 - 84 = -96, origin 0


@emulator
def test_an_odd_width_room_refuses_a_scroll_at_its_right_end(tmp_path_factory):
    """Design gap (guide, open items): a 47 wide Room's right end starts at ring column 31, so the Room after it would start at an odd ring column and share its first
    Attribute_Table byte with the outgoing Room's last column. transition_begin refuses with TX_ODD_COLUMN and changes nothing; the left end (ring column 0) scrolls."""
    odd = sized_project(tmp_path_factory, "transition_odd", 47, 40)
    rooms = [Room(odd, i) for i in range(len(odd.rooms))]
    assert (rooms[0].type, rooms[0].w) == (HORIZONTAL, 47)
    steps = refusal_steps(odd, 0, (47 * 16 - 40, 168), [(RIGHT, 2, (32, 168), 0, 4)])
    recs, _ = play(odd, steps, REFUSE_READS)
    assert recs[2]["rl_cam"] == 31 * 16
    check_refused(recs, 3, [TX_ODD_COLUMN])
    steps = refusal_steps(odd, 0, (20, 168), [(LEFT, 2, (200, 168), 0, 4)])
    recs, _ = play(odd, steps, REFUSE_READS)
    assert recs[2]["rl_cam"] == 0 and recs[3]["wp_result"] == 0 and recs[3]["rl_orig"] == 16


# ------------------------------------------------------------------------------------------------ cycles
# Limits of engine/docs/cpu-budget.md, section "Transition_Scroll (task 9.2)". transition_step is timed from its first instruction to wp_after: the return half of the
# banked call and the probe's store of the result are inside (an upper bound); the first half of the banked call (about 85 cycles) and interrupts are not.
STEP_ENTRY_LIMIT = 6000         # a frame that builds a Metatile column or row (the builders alone are up to about 1,400, queue_column or queue_row about 1,550 to 2,000)
STEP_PLAIN_LIMIT = 4200         # a frame without one
BEGIN_LIMIT = 8000              # transition_begin, once per transition (the frame loop calls it on the first frame of the transition, see the guide)
VBLANK_LIMIT = 2273             # the NMI's PPU work (nmi to nmi_ppu_done, frame.s) must end inside vblank

NMI_LUA = r"""
local nmi_t0, nmi_max, in_ppu = 0, 0, false
on_exec("nmi", function() nmi_t0 = cycles(); in_ppu = true end)
on_exec("nmi_ppu_done", function()
  if in_ppu then
    local d = cycles() - nmi_t0
    if d > nmi_max then nmi_max = d; info("nmi_vblank_max", nmi_max) end
    in_ppu = false
  end
end)
"""


@emulator
def test_the_transition_frames_stay_inside_the_cycle_budget(built, rooms):
    out = {}
    nmi = 0
    for start_room, start_pos, legs in ((0, (740, 168), CHAIN1_LEGS), (2, (100, 168), chain2_legs())):
        for speed in (1, 8):
            rng = random.Random(SEED)
            here, resolved = start_room, []
            for direction, dest, entry in legs:
                if dest is None:
                    d = doorway_case(rooms[here], direction)[4]
                    resolved.append((direction, d["dest_room"], tuple(d["entry"]), True))
                else:
                    resolved.append((direction, dest, tuple(entry), False))
                here = resolved[-1][1]
            steps, plan = chain_steps(built, rooms, start_room, start_pos, resolved, speed, rng)
            fill_trigger_writes(built, rooms, steps, plan, start_room)
            from test_world import lua_steps, parse_records
            from harness import run_rom
            result = run_rom(built.rom, built.sym, NMI_LUA + lua_steps(steps, READS), timeout_s=270, allow_lag=True)
            assert result.ok, (result.failed, result.output[-800:])
            recs = parse_records(result.info["records"], READS)
            nmi = max(nmi, int(result.info["nmi_vblank_max"]))
            for mark in plan:
                axis = "vertical" if mark["direction"] >= UP else "horizontal"
                b = recs[mark["begin"]]
                if b["cycles"]:
                    out["begin"] = max(out.get("begin", 0), b["cycles"])
                for at in mark["frames"]:
                    r, prev = recs[at], recs[at - 1]
                    if not r["cycles"]:
                        continue
                    key = (axis, r["stream_queued"] != prev["stream_queued"])
                    out[key] = max(out.get(key, 0), r["cycles"])
    begin = out.pop("begin")
    print("worst cycles: transition_begin", begin, "transition_step (axis, with an entry)", out, "NMI vblank work", nmi)
    assert begin <= BEGIN_LIMIT, begin
    assert set(out) == {("horizontal", True), ("horizontal", False), ("vertical", True), ("vertical", False)}
    assert max(v for (a, e), v in out.items() if e) <= STEP_ENTRY_LIMIT, out
    assert max(v for (a, e), v in out.items() if not e) <= STEP_PLAIN_LIMIT, out
    assert 0 < nmi <= VBLANK_LIMIT, nmi

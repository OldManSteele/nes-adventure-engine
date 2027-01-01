"""Screenshots of the mage game (task 30.8): build/mage-shots/<name>.png, taken headless in Mesen (emu.takeScreenshot).
The script boots the `--game` ROM, presses START on the title, waits for gameplay in Room start, and then follows a list of steps: hold a direction for some frames, press a button, take a shot.
Run: .venv/bin/python test_harness/screenshot_mage.py   (optionally the step list name: start, tour)"""
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR)); sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom                     # noqa: E402
from nesbuild.build import build_project                      # noqa: E402

PROJECT = REPO / "games" / "mage"
# (action, value, frames): "hold" a pad mask for frames, "shot" a name, "wait" frames, "setx" / "sety" put the Player at a Room pixel (a RAM write)
STEPS = {
    "start": [("wait", 0, 30), ("shot", "start", 0), ("hold", 0x20, 2), ("wait", 0, 20), ("shot", "frost_selected", 0)],
    "hall": [("wait", 0, 20), ("shot", "hall_0", 0), ("hold", 0x01, 150), ("shot", "hall_1", 0),
             ("hold", 0x01, 200), ("wait", 0, 60), ("shot", "hub_0", 0)],
    "hub": [("wait", 0, 20), ("shot", "hub_start", 0), ("hold", 0x01, 8), ("wait", 0, 10), ("hold", 0x08, 30), ("shot", "hub_ladder", 0),
            ("hold", 0x08, 120), ("shot", "climb_mid", 0), ("wait", 0, 40), ("shot", "climb_0", 0), ("hold", 0x08, 160), ("shot", "climb_1", 0),
            ("hold", 0x08, 200), ("shot", "climb_2", 0)],
    "climb": [("wait", 0, 20), ("shot", "climb_bottom", 0), ("setx", 112, 0), ("sety", 40, 0), ("wait", 0, 3), ("shot", "climb_moving", 0),
              ("wait", 0, 30), ("shot", "climb_top", 0), ("wait", 0, 30), ("shot", "climb_falling", 0), ("wait", 0, 40), ("shot", "climb_low", 0),
              ("wait", 0, 30), ("shot", "transition", 0), ("wait", 0, 60), ("shot", "hub_from_climb", 0)],
    "spells": [("wait", 0, 20), ("shot", "bg_start", 0), ("hold", 64, 1), ("wait", 0, 3), ("shot", "missile_0", 0), ("wait", 0, 3), ("shot", "missile_1", 0), ("wait", 0, 3), ("shot", "missile_2", 0), ("wait", 0, 3), ("shot", "missile_3", 0), ("wait", 0, 90), ("hold", 32, 2), ("wait", 0, 30), ("hold", 64, 1), ("wait", 0, 3), ("shot", "frost_0", 0), ("wait", 0, 3), ("shot", "frost_1", 0), ("wait", 0, 3), ("shot", "frost_2", 0), ("wait", 0, 3), ("shot", "frost_3", 0), ("wait", 0, 90), ("hold", 32, 2), ("wait", 0, 30), ("hold", 64, 1), ("wait", 0, 3), ("shot", "fire_0", 0), ("wait", 0, 3), ("shot", "fire_1", 0), ("wait", 0, 3), ("shot", "fire_2", 0), ("wait", 0, 3), ("shot", "fire_3", 0), ("wait", 0, 90)],
    "ladder": [("wait", 0, 20), ("hold", 0x01, 10), ("wait", 0, 10), ("shot", "lad_0_ground", 0), ("hold", 0x08, 20), ("shot", "lad_1_climb20", 0),
               ("hold", 0x08, 30), ("shot", "lad_2_climb50", 0), ("wait", 0, 20), ("shot", "lad_3_still", 0), ("hold", 0x08, 60), ("shot", "lad_4_climb110", 0),
               ("hold", 0x08, 60), ("shot", "lad_5_climb170", 0), ("hold", 0x08, 120), ("shot", "lad_6_after", 0), ("hold", 0x08, 60), ("shot", "lad_7_climbroom", 0),
               ("hold", 0x04, 120), ("shot", "lad_8_down", 0), ("hold", 0x80, 2), ("wait", 0, 30), ("shot", "lad_9_jumpoff", 0)],
    "castle": [("wait", 0, 30), ("shot", "castle_gnome_0", 0),
               ("wait", 0, 12), ("shot", "castle_gnome_1", 0), ("wait", 0, 12), ("shot", "castle_gnome_2", 0)],
    "cave": [("wait", 0, 20), ("shot", "cave_0", 0)] + [x for k in range(60) for x in (("wait", 0, 4), ("shot", f"cave_fb_{k:02d}", 0))],
    "kill": [("wait", 0, 30), ("hold", 0x01, 1), ("wait", 0, 5), ("hold", 64, 2), ("wait", 0, 40), ("hold", 64, 2)] + [x for k in range(40) for x in (("wait", 0, 2), ("shot", f"kill_{k:02d}", 0))],
    "door": [("wait", 0, 20), ("setx", 236, 0), ("wait", 0, 20), ("hold", 0x08, 2), ("wait", 0, 30), ("shot", "door_fade", 0), ("wait", 0, 200), ("shot", "door_cave", 0),
             ("hold", 0x08, 2), ("wait", 0, 230), ("shot", "door_back", 0)],
    "study_castle": [("wait", 0, 30), ("shot", "study_castle", 0)],      # task 29.3: the two study rooms; "study_door" goes in from the hub and out again (the Area_Intro shows in the shot at 60 frames)
    "cave_door": [("wait", 0, 30), ("shot", "cave_door", 0), ("hold", 0x08, 2), ("wait", 0, 40), ("shot", "cave_door_intro", 0)],
    "study_fire": [("wait", 0, 30), ("shot", "study_fire", 0)],
    "study_door": [("wait", 0, 20), ("shot", "hub_door", 0), ("hold", 0x08, 2), ("wait", 0, 40), ("shot", "study_intro", 0), ("wait", 0, 200), ("shot", "study_in", 0),
                   ("hold", 0x08, 2), ("wait", 0, 240), ("shot", "study_back", 0)],
    "boss": [("wait", 0, 20), ("shot", "boss_card", 0), ("wait", 0, 25), ("shot", "boss_card_2", 0), ("wait", 0, 55), ("shot", "boss_fight_0", 0), ("wait", 0, 40), ("shot", "boss_fight_1", 0), ("hold", 0x01, 60), ("shot", "boss_fight_2", 0)],      # task 29.4: the boss room (the title card, then the fight)
    "bars": [("wait", 0, 30), ("shot", "bars_start", 0), ("hold", 64, 2), ("wait", 0, 2), ("shot", "bars_cast", 0), ("wait", 0, 60),
             ("hold", 0x80, 3), ("wait", 0, 6), ("hold", 0x80, 40), ("shot", "bars_hover_40", 0), ("hold", 0x80, 50), ("shot", "bars_hover_90", 0),
             ("wait", 0, 30), ("shot", "bars_fall", 0), ("wait", 0, 40), ("shot", "bars_refill_40", 0), ("wait", 0, 100), ("shot", "bars_refilled", 0)],      # task 31.5: the three bars
    "tome": [("wait", 0, 30), ("shot", "tome_room", 0)],
    "tour": [("wait", 0, 20), ("shot", "start_0", 0),
             ("hold", 0x01, 120), ("shot", "start_1", 0),
             ("hold", 0x01, 120), ("shot", "start_2", 0),
             ("hold", 0x01, 120), ("shot", "start_3", 0),
             ("hold", 0x01, 160), ("wait", 0, 40), ("shot", "next_0", 0),
             ("hold", 0x01, 120), ("shot", "next_1", 0),
             ("hold", 0x01, 160), ("wait", 0, 40), ("shot", "next_2", 0)],
}
LUA = """
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function shot(name)
  local png = emu.takeScreenshot()
  local hex = {}
  for i = 1, #png do hex[i] = string.format('%02x', png:byte(i)) end
  info('shot_' .. name, table.concat(hex))
  info('room_' .. name, rd8('rl_index'))
  local en = {}
  for e = 0, 3 do en[#en + 1] = rd8(sym('enemy_state') + e) .. '@' .. (rd8(sym('enemy_xl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) & 15)) .. ',' .. rd8(sym('enemy_yl') + e) end
  info('en_' .. name, table.concat(en, ' '))
  info('st_' .. name, rd8('ph_state') .. ' x ' .. (rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2)) .. ' y ' .. (rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2)) .. ' cam ' .. rd8('rl_cam') .. ' fl ' .. rd8('fl_mode') .. '/' .. rd8('fl_phase') .. ' vy ' .. rd8(sym('ph_vy') + 1))
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  shot('title')
  pad_now = 0x10; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  for _, s in ipairs(STEPS) do
    if s[1] == 'wait' then wait(s[3])
    elseif s[1] == 'hold' then pad_now = s[2]; wait(s[3]); pad_now = 0
    elseif s[1] == 'shot' then shot(s[2])
    elseif s[1] == 'setx' then wr8(sym('ph_x') + 1, s[2] % 256); wr8(sym('ph_x') + 2, s[2] // 256)
    elseif s[1] == 'sety' then wr8(sym('ph_y') + 1, s[2] % 256); wr8(sym('ph_y') + 2, s[2] // 256) end
  end
  finish()
end
local co = coroutine.create(run)
on_frame(function(f)
  if f > 20000 then expect_true('finished in time', false, 'timeout'); finish(); return true end
  if coroutine.status(co) ~= 'dead' then
    local ok, err = coroutine.resume(co)
    if not ok then expect_true('script error', false, tostring(err)); finish(); return true end
  end
  return coroutine.status(co) == 'dead'
end)
"""


START_ROOM = {"boss": "boss_fire", "tome": "tome_room", "hall": "hall", "hub": "hub", "climb": "climb", "ladder": "hub", "cave": ("cave", 380), "door": "hall", "castle": ("start", 560), "kill": ("start", 560), "study_castle": "study_castle", "study_fire": "study_fire", "study_door": ("hub", 24), "cave_door": ("cave", 168)}


def project_copy(tmp: Path, room) -> Path:
    """A copy of games/mage whose Starting_State is the Entry_Position of `room` (its map's entry_x and entry_y), or (room, x) for another x on the floor."""
    import json
    import shutil
    room, x = (room, None) if isinstance(room, str) else room
    dst = tmp / "mage"
    shutil.copytree(PROJECT, dst)
    props = {p["name"]: p["value"] for p in json.loads((dst / "maps" / f"{room}.json").read_text())["properties"]}
    if x is not None:
        props["entry_x"] = x
    lines = []
    for line in (dst / "config" / "starting_state.yaml").read_text().splitlines():
        if line.startswith("room:"):
            line = f"room: {room}"
        elif line.startswith("entry_x:"):
            line = f"entry_x: {props['entry_x']}"
        elif line.startswith("entry_y:"):
            line = f"entry_y: {props['entry_y']}"
        lines.append(line)
    (dst / "config" / "starting_state.yaml").write_text("\n".join(lines) + "\n")
    return dst


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "start"
    steps = STEPS[which]
    table = "STEPS = {" + ",".join("{'%s', %s, %d}" % (a, (repr(v).replace("'", "'") if isinstance(v, str) else str(v)), n) for a, v, n in steps) + "}\n"
    with tempfile.TemporaryDirectory() as tmp:
        project = project_copy(Path(tmp), START_ROOM[which]) if which in START_ROOM else PROJECT
        assert build_project(project, Path(tmp) / "build", game=True) == 0
        out = Path(tmp) / "build" / "mage-game"
        r = run_rom(out / "mage-game.nes", load_symbols(out / "mage-game.lbl"), table + LUA, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    dest = REPO / "build" / "mage-shots"
    dest.mkdir(parents=True, exist_ok=True)
    for k, v in r.info.items():
        if k.startswith("shot_"):
            name = k[5:]
            (dest / f"{name}.png").write_bytes(bytes.fromhex(v))
            print(dest / f"{name}.png", "room", r.info.get("room_" + name), r.info.get("st_" + name), "enemies", r.info.get("en_" + name))
    if r.failed or r.exit_code:
        print("FAILED", r.exit_code, r.failed, r.output[-800:])


main()

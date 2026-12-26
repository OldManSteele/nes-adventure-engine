"""Write the Game_Project `games/light_demo` (task 28.5 part 2B-2): the playable demo of the Lights for Mesen. It is games/light_worst (the worst-case Light project: three unlit Rooms `start`,
`hub` and `climb`, the light spell `torch`, the `fireball` with a Light of radius 2, the `pistol`, a Patrol and a Sine_Flyer, `lights: {max: 3, max_bytes_per_frame: 1, player_radius: 1}`) with:
  game.yaml          id light_demo, title LIGHT DEMO, lights.max_bytes_per_frame 2 (measured safe for this content in task 28.5 part 2B-2: zero lag frames in the worst-case runs; a fireball's Light
                     needs about 1.5 bytes a frame to keep up with the shot, and while an Enemy is live every other frame builds no byte)
  game.yaml (fade)   `lights.fade: true` (the fade experiment, docs/maintainer-notes/task-28/28.5-fade-experiment.md): a Light is a plus that fades from its centre cell; the corner cells stay dim
  starting_state     the Player starts at the top of the Vertical_Scrolling Room `climb` (x 40, y 24), so the first thing the game shows is a fall down the whole dark Room on its bricks, with the Camera
                     streaming rows; the gap in the floor (column 7) is the Doorway down: a vertical Transition_Scroll to `hub`; `hub` west is a Fade_Transition to `start`, `start` east a horizontal
                     Transition_Scroll back to `hub`
  weapons.yaml       the fireball: one shot on screen at a time and a Light of radius 1 (3 by 3 cells), set with the user
  sprites            the fireball Sprite: the spark art in sprite palette 2 (all red, 0x16)
Controls: START on the title; D-pad left and right walk; A jumps; SELECT changes the weapon (short blade, pistol, torch, fireball); B uses it (the torch lights the Player for 90 frames, 5 Mana; the
fireball is a shot with a Light, 2 Mana); START pauses.
    .venv/bin/python build_tool/scripts/make_light_demo.py [--out DIR]       # default: games/light_demo
It reads games/light_worst and writes only the output directory. Build and run: `nesbuild build games/light_demo --game` (build/light_demo-game/light_demo-game.nes)."""
from __future__ import annotations
import argparse
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "light_worst"
GAME_ID = "light_demo"
STARTING_STATE = "room: climb\nentry_x: 40\nentry_y: 24\nmax_health: 50\nmain_weapon: short_blade\nabilities: [Pistol, Torch, Fireball]\n"
def write_light_demo(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c = out / "config"
    g = (c / "game.yaml").read_text().replace("id: light_worst", f"id: {GAME_ID}").replace("title: Template Game", "title: Light Demo").replace("max_bytes_per_frame: 1,", "max_bytes_per_frame: 2,").replace("player_radius: 1}", "player_radius: 1, fade: true}")
    (c / "game.yaml").write_text(g)
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    w = (c / "weapons.yaml").read_text()
    old = "projectile: bolt, max_projectiles: 2, fire_interval: 6, light_radius: 2}"
    assert old in w
    w = w.replace(old, "projectile: bolt, max_projectiles: 1, fire_interval: 6, light_radius: 1}").replace("a Light of radius 2 (2 Mana, 2 at once,", "a Light of radius 1 (2 Mana, 1 at once,")
    (c / "weapons.yaml").write_text(w)
    # The fireball gets its own red Sprite (sprite palette 2), so it does not blend into the background or share the colours of the other shots.
    ar = (c / "areas.yaml").read_text()
    old = "      - [39, 55, 48]              # palette 1: shots and sparks\n"
    assert old in ar
    old2 = "      - [26, 42, 48]\n"
    assert old2 in ar
    ar = ar.replace(old2, "      - [22, 22, 22]              # palette 2: the fireball (all red); no other Sprite uses it\n")
    (c / "areas.yaml").write_text(ar)
    sp = (c / "sprites.yaml").read_text()
    spark = sp[sp.index("  - name: spark"):]
    sp = sp.rstrip("\n") + "\n" + spark.replace("name: spark", "name: fireball", 1).replace("palette: 1", "palette: 2", 1)
    (c / "sprites.yaml").write_text(sp)
    pr = (c / "projectiles.yaml").read_text()
    old = "lifetime: 40, sprite: spark}"
    assert old in pr
    # The fireball flies in a parabolic arc: speed 48 (3 px a frame) and lift 28 (1.75 px a frame up) start it about 30 degrees above the horizontal (tan 30 = 0.58); gravity 2 bends it down.
    old_m = "{name: bolt, motion: straight, speed: 48,"
    assert old_m in pr
    pr = pr.replace(old_m, "{name: bolt, motion: arc, speed: 48, gravity: 2, lift: 28,")
    # The fireball lives until it hits a surface or leaves the Camera_View: lifetime 255 (the maximum) and free_outside_view (game-wide: the pistol bullet goes at the view edge too).
    pr = pr.replace(old, "lifetime: 255, sprite: fireball}")
    (c / "projectiles.yaml").write_text("free_outside_view: true\n" + pr)
    t = (c / "text.yaml").read_text().replace("title: TEMPLATE GAME", "title: LIGHT DEMO")
    (c / "text.yaml").write_text(t)
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/light_demo)")
    a = ap.parse_args()
    write_light_demo(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()

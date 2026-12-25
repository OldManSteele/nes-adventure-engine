"""Command line entry point. The build command itself arrives in task 1.3 and task 6.1."""

from __future__ import annotations

import argparse
import subprocess
import sys

from pathlib import Path

from . import __version__
from .spike import BuildError, build_spike, check_determinism
from .tools import check_tools, format_report, setup_dotnet, setup_famistudio_app, setup_mesen


def cmd_versions(_args: argparse.Namespace) -> int:
    statuses = check_tools()
    print(format_report(statuses))
    return 0 if all(s.ok for s in statuses) else 1


def cmd_build_spike(args: argparse.Namespace) -> int:
    try:
        out = build_spike(Path(args.out))
    except BuildError as e:
        print(f"build failed at stage '{e.stage}': {e.reason}", file=sys.stderr)
        return 1
    print(f"wrote {out.rom}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    from .build import build_project
    return build_project(Path(args.project), Path(args.build_root) if args.build_root else None, playtest=args.playtest, world=args.world_probe, tour=args.tour, combat=args.combat_probe, combat_world=args.combat_world, arena=args.arena, hud=args.hud, sprites=args.sprites, sound=args.sound, boss=args.boss_probe, flow=args.flow, boss_sprites=args.boss_sprites, flow_sound=args.flow_sound, message=args.message, hooks=args.hooks, anim_tiles=args.anim_tiles, game=args.game, popup=args.popup)


def cmd_build_demo(args: argparse.Namespace) -> int:
    try:
        out = build_spike(Path(args.out), demo=True)
    except BuildError as e:
        print(f"build failed at stage '{e.stage}': {e.reason}", file=sys.stderr)
        return 1
    print(f"wrote {out.rom}")
    return 0
def cmd_build_overscan(args: argparse.Namespace) -> int:
    from .overscan import build_overscan
    try:
        out = build_overscan(Path(args.out))
    except BuildError as e:
        print(f"build failed at stage '{e.stage}': {e.reason}", file=sys.stderr)
        return 1
    print(f"wrote {out.rom}")
    return 0
def cmd_check_determinism(args: argparse.Namespace) -> int:
    try:
        same, a, b = check_determinism(Path(args.out))
    except BuildError as e:
        print(f"build failed at stage '{e.stage}': {e.reason}", file=sys.stderr)
        return 1
    if same:
        print(f"deterministic: sha256 {a}")
        return 0
    print(f"NOT deterministic:\n  run1 {a}\n  run2 {b}", file=sys.stderr)
    return 1


def cmd_setup_tools(_args: argparse.Namespace) -> int:
    try:
        exe = setup_mesen()
        print(f"Mesen ready: {exe}")
        app = setup_famistudio_app()
        runtime = setup_dotnet()
    except (RuntimeError, OSError, subprocess.CalledProcessError) as e:
        print(f"setup failed: {e}", file=sys.stderr)
        return 1
    if app is None:
        print("FamiStudio application: none pinned for this platform (builds with music need it, DR3)")
    else:
        print(f"FamiStudio application ready: {app}")
    if runtime is None:
        print(".NET runtime: none pinned for this platform (install .NET 8 and set DOTNET_ROOT)")
    else:
        print(f".NET runtime ready: {runtime}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nesbuild", description="NES Adventure Engine Build_Tool")
    parser.add_argument("--version", action="version", version=f"nesbuild {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("versions", help="print pinned and installed tool versions").set_defaults(func=cmd_versions)
    b = sub.add_parser("build", help="build a Game_Project (the single build command, R2.3); output goes to build/<project>/")
    b.add_argument("project", help="path of the Game_Project directory, for example games/template")
    b.add_argument("--build-root", default=None, help="directory that holds build/<project>/ (default: build/ in the repository)")
    b.add_argument("--playtest", action="store_true",
                   help="build the playable stand-in demo of the Non_Scrolling Room `hub` (task 8.7) instead of the view-only ROM; output goes to build/<project>-playtest/")
    b.add_argument("--world-probe", action="store_true",
                   help="build the task 9 test ROM (the Camera and the Doorway and Door triggers with their probe, task 9.1) instead of the view-only ROM; output goes to build/<project>-world/")
    b.add_argument("--tour", action="store_true",
                   help="build the tour of task 9.6 (a playable walk through six Rooms in two Areas, `games/tour`) instead of the view-only ROM; output goes to build/<project>-tour/")
    b.add_argument("--boss-probe", action="store_true",
                   help="build the task 11.1 Boss test ROM (the combat ROM plus boss.c with -D BOSS and the Boss probe operations, `games/boss_probe`); output goes to build/<project>-boss/")
    b.add_argument("--combat-probe", action="store_true",
                   help="build the task 10.1 test ROM (the weapon runtime with its probe, `games/combat_probe`) instead of the view-only ROM; output goes to build/<project>-combat/")
    b.add_argument("--combat-world", action="store_true",
                   help="build the task 10.5 combined test ROM (the task 9 code and the combat code in one ROM, spawn.s in code bank 6) instead of the view-only ROM; output goes to build/<project>-combatworld/")
    b.add_argument("--arena", action="store_true",
                   help="build the task 10.7 arena demo (the tour loop with the combat code, tour_run and playtest.c and spawn.s in code bank 6, `games/arena`) instead of the view-only ROM; output goes to build/<project>-arena/")
    b.add_argument("--hud", action="store_true",
                   help="build the task 13.1 HUD demo (the tour code base with -D HUD and the `hud` table, `games/hud_demo`) instead of the view-only ROM; output goes to build/<project>-hud/")
    b.add_argument("--sprites", action="store_true",
                   help="build the task 13.3 sprite demo (the tour code base plus generated/sprite_budget.s and the OAM builder oam_build.s, `games/sprite_demo`) instead of the view-only ROM; output goes to build/<project>-sprites/")
    b.add_argument("--anim-tiles", action="store_true",
                   help="build the task 13A.13 Tile_Animation demo (the tour code base: its main loop runs anim_tick, `games/anim_demo`) instead of the view-only ROM; output goes to build/<project>-animtiles/")
    b.add_argument("--sound", action="store_true",
                   help="build the task 13.4 part C sound demo (the tour code base with -D SOUND_EVENTS: the sound events with priorities, jingles and the low-health loop of engine/src/sound.inc, `games/sound_demo`) instead of the view-only ROM; output goes to build/<project>-sound/")
    b.add_argument("--boss-sprites", action="store_true",
                   help="build the task 13.3 part E2 boss sprite demo (the --hud --boss-probe code base plus the OAM builder oam_build.s with the Bosses and the drops and Items categories, `games/boss_sprites`); output goes to build/<project>-bosssprites/")
    b.add_argument("--hooks", action="store_true",
                   help="build the task 13.6 Game_Hooks demo (the --hud --boss-probe code base with -D HOOKS, config/hooks.yaml, hooks/*.c in one code bank and the generated hook_table.c and hook_table.h, `games/hook_demo`); output goes to build/<project>-hooks/")
    b.add_argument("--message", action="store_true",
                   help="build the task 13.5 part D message demo (the --hud --boss-probe code base with -D MESSAGES and the generated message_text.s of `strings`, `games/message_demo`); output goes to build/<project>-message/")
    b.add_argument("--flow-sound", action="store_true",
                   help="build the task 13.4 part E flow music ROM (the --flow ROM plus the Sound_Engine with the converted tracks of audio.yaml and the music requests of the flow turned into songs, `games/flow_sound`); output goes to build/<project>-flowsound/")
    b.add_argument("--flow", action="store_true",
                   help="build the task 12.4 game flow test ROM (the combined combat world ROM with the Boss and Items code plus flow.c with -D FLOW, lives, death sequence, Ready_Screen, Game Over and Continue; a project with items.yaml, `games/checkpoint_world`); output goes to build/<project>-flow/")
    b.add_argument("--game", action="store_true",
                   help="build the task 14.1 game ROM (the --flow-sound ROM with the HUD, the OAM builder and the game loop of game.c, the template and the Reference_Game); output goes to build/<project>-game/")
    b.add_argument("--popup", action="store_true",
                   help="build the task 15A.1 Message_Popup probe (the --game ROM, which links the popup by itself when its content has a message, plus -D POPUP_PROBE: SELECT shows a framed popup over the visible Room through an MMC3 IRQ chain, `games/popup_world`); output goes to build/<project>-popup/")
    b.set_defaults(func=cmd_build)
    bs = sub.add_parser("build-spike", help="build the Milestone 1 spike ROM")
    bs.add_argument("--out", default="build/spike", help="output directory")
    bs.set_defaults(func=cmd_build_spike)
    bd = sub.add_parser("build-demo", help="build the demo ROM for the hardware test (task 4.5): a build option of the spike sources")
    bd.add_argument("--out", default="build/demo", help="output directory (demo.nes, demo.map, demo.lbl)")
    bd.set_defaults(func=cmd_build_demo)
    bo = sub.add_parser("build-overscan", help="build the overscan test ROM (R49.19): a static ruler to measure what a display hides")
    bo.add_argument("--out", default="build/overscan", help="output directory (overscan.nes, overscan.map, overscan.lbl)")
    bo.set_defaults(func=cmd_build_overscan)
    sub.add_parser("setup-tools", help="download and verify the pinned Mesen build and FamiStudio application").set_defaults(func=cmd_setup_tools)
    cd = sub.add_parser("check-determinism", help="build twice and compare ROM hashes")
    cd.add_argument("--out", default="build/determinism", help="work directory")
    cd.set_defaults(func=cmd_check_determinism)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

"""Task 14.2 part C1: check a Game_Project against the R50.3 minimums of the Reference_Game slice.
Usage: .venv/bin/python build_tool/scripts/check_slice.py games/dust_and_iron [--no-build]
R50.3: at least 8 Rooms, 1 Area, 2 Abilities, 3 different built-in Enemy_Archetypes, 1 Boss, the HUD, music and sound effects.
The counts come from the Limit_Report (Rooms, Areas, Abilities, Boss definitions, HUD elements, Music data size); the Limit_Report has no row for the
Archetype kinds, the music tracks or the sound events, so those come from config/enemies.yaml and config/audio.yaml. Without --no-build the project is built
with `--game` first (any Config_Error is a miss) and the Limit_Report is the one that build prints, with the real music size. Exit 0 when every minimum is met."""
from __future__ import annotations
import argparse
import io
import re
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import yaml                                              # noqa: E402
from nesbuild.codegen import builtin_enemy_archetypes    # noqa: E402
from nesbuild.diagnostics import ConfigErrors            # noqa: E402
from nesbuild.limits import format_report, limit_report_for_project   # noqa: E402

REPORT_ROWS = ("RAM total", "Unallocated reserve", "Zero page", "Flag_Bitfield", "PRG bank", "Fixed-bank use", "Total ROM size", "Music data size", "Sound_Engine RAM")


def config(project: Path, name: str) -> dict:
    p = project / "config" / name
    return (yaml.safe_load(p.read_text()) or {}) if p.is_file() else {}


def row_count(lines: list[str], name: str) -> int | None:
    """The first number on the Limit_Report line that starts with `name` (None for a missing line or a `not yet available` row)."""
    for line in lines:
        m = re.match(rf"\s+{re.escape(name)}\s+(\d+)\b", line)
        if m and "not yet available" not in line:
            return int(m.group(1))
    return None


def check(project: Path, build: bool = True) -> tuple[list[tuple[str, str, str, bool]], list[str], list[str]]:
    """Returns (table rows (name, found, required, ok), the Limit_Report lines, problems). A problem (a failed build) is also a miss."""
    project = Path(project).resolve()
    problems: list[str] = []
    lines: list[str] = []
    if build:
        from nesbuild.build import build_project
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            status = build_project(project, Path(tmp), out=out, err=err, game=True)
        if status != 0 or err.getvalue().strip():
            problems.append("build with --game: " + (err.getvalue().strip() or out.getvalue().strip() or f"status {status}"))
        lines = out.getvalue().splitlines()
    if not lines:
        try:
            lines = format_report(limit_report_for_project(project)[0])
        except ConfigErrors as e:
            problems.append(f"Config_Errors while loading: {e}")
    loaded = bool(lines)
    enemies = config(project, "enemies.yaml").get("enemies") or []
    builtin = {a.name for a in builtin_enemy_archetypes() if not a.reserved}
    kinds = sorted({e.get("archetype") for e in enemies} & builtin)
    audio = config(project, "audio.yaml")
    tracks, sounds = audio.get("tracks") or [], audio.get("sounds") or []
    hud = config(project, "hud.yaml")
    hud_n = row_count(lines, "HUD elements")
    if hud_n is None:
        hud_n = len(hud.get("elements") or {}) + len(hud.get("icons") or [])
    music_bytes = row_count(lines, "Music data size")
    def count(row: str, fallback: int) -> int:       # the Limit_Report row; the config files when the project does not load (the load error is a miss of its own)
        n = row_count(lines, row)
        return fallback if n is None and not loaded else (n or 0)
    listed = lambda file, key: len(config(project, file).get(key) or [])      # noqa: E731
    table = [
        ("Rooms", count("Rooms", len(list((project / "maps").glob("*.json")))), 8),
        ("Areas", count("Areas", listed("areas.yaml", "areas")), 1),
        ("Abilities", count("Abilities", listed("abilities.yaml", "abilities")), 2),
        ("Built-in Enemy_Archetypes in use", len(kinds), 3),
        ("Bosses", count("Boss definitions", listed("bosses.yaml", "bosses")), 1),
        ("HUD elements (and a HUD picture bank)", hud_n if hud.get("graphics") else 0, 1),
        ("Music tracks", len(tracks), 1),
        ("Sound effects", len(sounds), 1),
    ]
    rows = [(n, str(f), f">= {r}", f >= r) for n, f, r in table]
    if build:
        rows.append(("Music data size (bytes, from the build)", str(music_bytes or 0), "> 0", bool(music_bytes)))
        rows.append(("Build with --game, no Config_Error, no warning", "no" if problems else "yes", "yes", not problems))
    elif problems:
        rows.append(("Project loads with no Config_Error", "no", "yes", False))
    if kinds:
        rows[3] = (rows[3][0], f"{len(kinds)} ({', '.join(kinds)})", rows[3][2], rows[3][3])
    return rows, lines, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project", type=Path)
    ap.add_argument("--no-build", action="store_true", help="read the config and the Limit_Report of the load stage only (no ROM build)")
    args = ap.parse_args(argv)
    rows, lines, problems = check(args.project, build=not args.no_build)
    width = max(len(r[0]) for r in rows)
    print(f"R50.3 check of {args.project}")
    print(f"{'Minimum':<{width}}  {'Found':<32} {'Required':<9} Result")
    for name, found, need, ok in rows:
        print(f"{name:<{width}}  {found:<32} {need:<9} {'ok' if ok else 'MISS'}")
    print("Limit_Report lines (RAM, zero page, ROM banks):")
    shown = [l for l in lines if any(l.lstrip().startswith(k) for k in REPORT_ROWS) or l.lstrip().startswith("Zero page")]
    for l in shown:
        print(l if len(l) <= 120 else l[:117] + "...")
    for p in problems:
        print("PROBLEM:", p)
    misses = [r[0] for r in rows if not r[3]]
    print("PASS" if not misses else "FAIL: " + "; ".join(misses))
    return 0 if not misses else 1


if __name__ == "__main__":
    sys.exit(main())

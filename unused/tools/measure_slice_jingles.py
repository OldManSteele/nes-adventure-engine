"""Task 15 part A, a MEASUREMENT tool (not a test): what -D SOUND_JINGLES (the second sound stream, the Item jingles and the low-health loop) costs in the slice game ROM. Builds a copy of games/dust_and_iron with
`nesbuild.rom.compile_all` called with sound=True (that adds -D SOUND_JINGLES to the C and assembler flags, nothing else) and the two Config_Error checks of the game ROM (`check_game_features`) switched off,
in a temporary directory, and prints the link result (or the overflowing segment) and, when it links, the zero page, RAM and segment sizes against the normal --game build.
Usage from the repository root:  .venv/bin/python test_harness/measure_slice_jingles.py
Since task 15 part B5 the --game build links -D SOUND_JINGLES itself and `check_game_features` is gone, so both builds are the same and the tool prints no delta (kept as the record of the part A method)."""
import inspect
import io
import re
import shutil
import sys
import tempfile
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "build_tool"))
import nesbuild.build as nb                            # noqa: E402
import nesbuild.rom as romlib                          # noqa: E402
def sizes(mp: str):
    tail = mp.split("Segment list:")[1].split("Exports list")[0]
    res = {}
    for line in tail.splitlines():
        m = re.match(r"^(\S+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})", line)
        if m:
            res[m.group(1)] = int(m.group(4), 16)
    return res
def main():
    root = Path(tempfile.mkdtemp(prefix="msj"))
    out = {}
    for label, jingles in (("normal", False), ("jingles", True)):
        dst = root / label / "dust_and_iron"
        shutil.copytree(REPO / "games" / "dust_and_iron", dst)
        orig_compile, orig_check = romlib.compile_all, getattr(nb, "check_game_features", None)
        if jingles:
            def patched(*a, **k):
                bound = inspect.signature(orig_compile).bind(*a, **k)
                bound.arguments["sound"] = True
                return orig_compile(*bound.args, **bound.kwargs)
            romlib.compile_all = patched
            if orig_check is not None:
                nb.check_game_features = lambda models, errors: None
        err = io.StringIO()
        rc = nb.build_project(dst, root / label / "build", game=True, out=io.StringIO(), err=err)
        romlib.compile_all = orig_compile
        if orig_check is not None:
            nb.check_game_features = orig_check
        print(label, "build exit code", rc)
        if rc:
            print(err.getvalue()[-1800:])
        mp = root / label / "build" / "dust_and_iron-game" / "dust_and_iron-game.map"
        if mp.exists():
            out[label] = sizes(mp.read_text())
    if len(out) == 2:
        print(f"{'segment':12}{'normal':>8}{'jingles':>9}{'delta':>7}")
        for k in out["normal"]:
            a, b = out["normal"][k], out["jingles"].get(k, 0)
            if a != b:
                print(f"{k:12}{a:>8}{b:>9}{b - a:>7}")
main()

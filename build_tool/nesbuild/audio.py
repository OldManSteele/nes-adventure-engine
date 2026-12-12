"""Audio conversion (task 3.2, decision DR3, R46.8, R46.12): FamiStudio text export -> ca65 music and sound-effect data.

The converter is the command line of the pinned FamiStudio application (4.5.4), run headless through the pinned .NET 8 runtime:

    dotnet FamiStudio.dll <export.txt> famistudio-asm-export     music.s -famistudio-asm-format:ca65 -export-songs:<n,..>
    dotnet FamiStudio.dll <export.txt> famistudio-asm-sfx-export sfx.s   -famistudio-asm-format:ca65 -export-songs:<n,..>

What the command line does not do, and this module does instead:
  * It exits with code 0 on every error (a bad input file, a bad song index). The result is judged from its output text and from
    the files that it wrote.
  * It exports a note that names an unknown instrument silently, without an instrument. The export text is checked first.
  * It writes the features that a song needs into the header of the music file ("; FAMISTUDIO_USE_VIBRATO = 1"). The list is
    compared with the defines that engine/src/audio.s turns on, so a song that needs a feature that is off is a build error here
    and not a BRK at run time (R46.12). Expansion audio chips are refused before that comparison (R49.18). DPCM data (a .dmc file) is refused the same way while the DPCM option is off.
"""
from __future__ import annotations
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from .spike import BuildError
from .tools import REPO_ROOT, platform_key
CLI_TIMEOUT_S = 120
_ENGINE_CONFIG = object()        # "check against engine/src/audio.s" (the default of convert_export)
class AudioError(BuildError):
    def __init__(self, reason: str):
        super().__init__("audio", reason)
@dataclass(frozen=True)
class AudioConversion:
    music_s: Path
    sfx_s: Path | None
    music_label: str                 # the exported label of the music data, music_data_<project name>
    required_flags: list[str]        # the FAMISTUDIO_* defines that the songs need, in the order that FamiStudio lists them
    log: str                         # what the command line printed
    dpcm: Path | None = None         # the DPCM sample data (music.dmc) the music needs, to be placed at FAMISTUDIO_DPCM_OFF in the fixed banks
# ---- finding the runtime and the application ----
def find_dotnet() -> Path:
    """The .NET 8 runtime: the one that setup-tools unpacked, else DOTNET_ROOT, else `dotnet` on the PATH."""
    candidates = [REPO_ROOT / "tools" / "dotnet" / platform_key() / "dotnet"]
    if os.environ.get("DOTNET_ROOT"):
        candidates.append(Path(os.environ["DOTNET_ROOT"]) / "dotnet")
    found = shutil.which("dotnet")
    if found:
        candidates.append(Path(found))
    for c in candidates:
        if c.is_file():
            return c
    raise AudioError("the .NET 8 runtime that the FamiStudio application needs was not found. "
                     "Run `python -m nesbuild setup-tools` (it unpacks the pinned runtime into tools/dotnet), or install .NET 8 "
                     "and set DOTNET_ROOT")
def find_famistudio_dll() -> Path:
    base = REPO_ROOT / "tools" / "famistudio" / platform_key()
    for rel in ("FamiStudio.dll", "FamiStudio.app/Contents/MacOS/FamiStudio.dll"):
        if (base / rel).is_file():
            return base / rel
    raise AudioError(f"the FamiStudio application was not found in {base}. Run `python -m nesbuild setup-tools`")
def _run_cli(args: list[str], cwd: Path) -> str:
    dotnet, dll = find_dotnet(), find_famistudio_dll()
    env = dict(os.environ, DOTNET_ROOT=str(dotnet.parent), DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    try:
        out = subprocess.run([str(dotnet), str(dll), *args], cwd=cwd, env=env, capture_output=True, text=True,
                             timeout=CLI_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise AudioError(f"the FamiStudio command line did not finish within {CLI_TIMEOUT_S} seconds") from None
    except OSError as e:
        raise AudioError(f"the FamiStudio command line could not be started: {e}") from None
    return out.stdout + out.stderr
def famistudio_cli_version() -> str:
    """The version that the application's own help text names (the pin is checked against it)."""
    text = _run_cli(["-help"], REPO_ROOT)
    m = re.search(r"FamiStudio (\d+\.\d+\.\d+) Command-Line Usage", text)
    if not m:
        raise AudioError(f"the FamiStudio command line printed no version:\n{text.strip()[:400]}")
    return m.group(1)
# ---- the export text ----
_NAME = re.compile(r'^\s*([^"=\s]+)\s*(.*?)\s*$')           # the two expressions that FamiStudio uses to read its text format
_ATTR = re.compile(r'([^"=\s]+)\s*=\s*"((?:""|[^"])+)"')
def _split(line: str) -> tuple[str, dict[str, str]] | None:
    m = _NAME.match(line)
    if not m:
        return None
    attrs = m.group(2)
    if _ATTR.sub("", attrs).strip():
        return None
    return m.group(1), {k: v.replace('""', '"') for k, v in _ATTR.findall(attrs)}
def check_export_text(text: str, name: str) -> None:
    """Reject an export that FamiStudio would read wrongly without saying so: a first line that is not 'Project', and
    references (instrument, arpeggio, DPCM sample, pattern instance) to names that are not defined."""
    lines = text.splitlines()
    first = _split(lines[0]) if lines else None
    if first is None or first[0] != "Project":
        raise AudioError(f"{name}: not a FamiStudio text export: the first line must be a 'Project' line")
    parsed = [(i, _split(ln)) for i, ln in enumerate(lines, 1) if ln.strip()]
    defined = {"Instrument": set(), "Arpeggio": set(), "DPCMSample": set()}
    for _, p in parsed:
        if p and p[0] in defined and "Name" in p[1]:
            defined[p[0]].add(p[1]["Name"])
    patterns: set[str] = set()
    for i, p in parsed:
        if p is None:
            raise AudioError(f"{name}:{i}: line cannot be read as a FamiStudio text export line")
        kind, a = p
        if kind in ("Song", "Channel"):
            patterns = set()
        elif kind == "Pattern" and "Name" in a:
            patterns.add(a["Name"])
        elif kind == "PatternInstance" and a.get("Pattern") not in patterns:
            raise AudioError(f"{name}:{i}: pattern '{a.get('Pattern')}' is not defined")
        elif kind == "Note":
            if "Instrument" in a and a["Instrument"] not in defined["Instrument"]:
                raise AudioError(f"{name}:{i}: instrument '{a['Instrument']}' is not defined")
            if "Arpeggio" in a and a["Arpeggio"] not in defined["Arpeggio"]:
                raise AudioError(f"{name}:{i}: arpeggio '{a['Arpeggio']}' is not defined")
        elif kind == "DPCMMapping" and a.get("Sample") not in defined["DPCMSample"]:
            raise AudioError(f"{name}:{i}: DPCM sample '{a.get('Sample')}' is not defined")
# ---- expansion audio chips (R49.18): an MMC3 board has none, so a song for one is refused before anything else ----
_EXP_FLAG = re.compile(r"^;\s*FAMISTUDIO_EXP_(\w+)\s*=\s*[1-9]\d*\s*$", re.M)
def expansion_chips_in_text(text: str) -> list[str]:
    """The chips named by `Expansions="..."` on the Project line of a FamiStudio text export (none: an empty list)."""
    first = _split(text.splitlines()[0]) if text.strip() else None
    value = first[1].get("Expansions", "") if first and first[0] == "Project" else ""
    return [c.strip() for c in value.split(",") if c.strip() and c.strip().lower() != "none"]
def expansion_chips_in_header(music_s_text: str) -> list[str]:
    """The chips named by FAMISTUDIO_EXP_* defines in the header of an exported music file."""
    header = "\n".join(ln for ln in music_s_text.splitlines() if not ln or ln.startswith(";"))
    return _EXP_FLAG.findall(header)
def expansion_error(export_name: str, tracks: list[str], chips: list[str]) -> AudioError:
    """The Config_Error for a song that uses expansion chips: file, track, every chip, and the requirement."""
    names = chips[0] if len(chips) == 1 else ", ".join(chips[:-1]) + " and " + chips[-1]
    plural = "chip" if len(chips) == 1 else "chips"
    return AudioError("\n".join(f"{export_name}: track '{t}' uses the {names} expansion {plural}, which an MMC3 board cannot play; "
                                 "only the 2A03 channels are supported (R49.18)" for t in tracks))
# ---- the features that the engine configuration has on ----
_DEFINE = re.compile(r"^\s*(FAMISTUDIO_\w+)\s*=\s*(\d+)\s*(?:;.*)?$")
_IFDEF = re.compile(r"^\s*\.if(n?)def\s+(\w+)\s*(?:;.*)?$", re.I)
_ENDIF = re.compile(r"^\s*\.endif\b", re.I)
def enabled_features(audio_s_text: str, defines: Iterable[str] = ()) -> set[str]:
    """The FAMISTUDIO_* defines that a configuration file sets to a non-zero value (comments do not count). A define inside `.ifdef NAME` ... `.endif` counts only when
    NAME is in `defines` (the symbols of the build, for example TOUR); `.ifndef` is the reverse. Blocks nest."""
    defines = set(defines)
    stack: list[bool] = []
    found = set()
    for ln in audio_s_text.splitlines():
        if (m := _IFDEF.match(ln)):
            stack.append((m.group(2) in defines) != bool(m.group(1)))
        elif _ENDIF.match(ln):
            if stack:
                stack.pop()
        elif all(stack) and (m := _DEFINE.match(ln)) and int(m.group(2)) != 0:
            found.add(m.group(1))
    return found
def engine_enabled_features(engine: Path | None = None, defines: Iterable[str] = ()) -> set[str]:
    engine = Path(engine) if engine is not None else REPO_ROOT / "engine"
    return enabled_features((engine / "src" / "audio.s").read_text(), defines)
_FLAG = re.compile(r"^;\s*(FAMISTUDIO_\w+)\s*=\s*\d+\s*$")
def required_flags(music_s_text: str) -> list[str]:
    """The defines that FamiStudio lists in the header of the music file ('; Required flags for <project>:')."""
    flags = []
    for ln in music_s_text.splitlines():
        if ln and not ln.startswith(";"):
            break
        if (m := _FLAG.match(ln)):
            flags.append(m.group(1))
    return flags
def missing_features(required: Iterable[str], enabled: set[str], dpcm_bytes: int = 0) -> list[str]:
    """The defines that the music needs and the engine configuration leaves off; DPCM data counts as FAMISTUDIO_CFG_DPCM_SUPPORT."""
    missing = sorted(f for f in required if f not in enabled)
    if dpcm_bytes and "FAMISTUDIO_CFG_DPCM_SUPPORT" not in enabled:
        missing.append("FAMISTUDIO_CFG_DPCM_SUPPORT")
    return missing
DPCM_FLAG = "FAMISTUDIO_CFG_DPCM_SUPPORT"
DPCM_LIMITATION = ("DPCM is not supported (known limitation, design.md section 11 item 15): the DMC's sample fetches stall the CPU and "
                   "delay the Scroll_Split writes past the legal window (measured up to 5 dots late on 1 to 16 of about 370 frames, "
                   "cause inferred). Play drums on the noise channel.")
def feature_error(export_name: str, per_track: list[tuple[str, list[str]]]) -> AudioError:
    """The Config_Error of R46.12: the file, the track and the feature, one line per track. A song with DPCM samples gets the
    DPCM limitation as a last line (DPCM cannot be enabled)."""
    lines = [f"{export_name}: track '{track}' needs {', '.join(feats)}" + (" (DPCM samples)" if DPCM_FLAG in feats else "")
             for track, feats in per_track]
    text = ("\n".join(lines) + "\nengine/src/audio.s leaves these off. A song that uses a feature that is off would hit BRK at "
            "run time (R46.12). Enable the define (it costs ROM and RAM, see ram-budget.md) or remove the feature from the song")
    if any(DPCM_FLAG in feats for _, feats in per_track):
        text += "\n" + DPCM_LIMITATION + " Remove the DPCM channel and samples from the song."
    return AudioError(text)
def dpcm_enabled_error() -> AudioError:
    """The Config_Error for an engine configuration that turns DPCM on (decision of task 5)."""
    return AudioError(f"engine/src/audio.s turns on {DPCM_FLAG}. {DPCM_LIMITATION} Remove the define.")
# ---- the conversion ----
def _problems(log: str) -> list[str]:
    return [ln.strip() for ln in log.splitlines() if re.match(r"\s*(Error|Warning)\b", ln)]
def convert_export(export: Path, out_dir: Path, music_songs: Iterable[int], sfx_songs: Iterable[int] = (),
                   enabled=_ENGINE_CONFIG) -> AudioConversion:
    """Convert the songs of a FamiStudio text export. `music_songs` and `sfx_songs` are the zero-based song indices that go
    into the music file and into the sound-effect file (FamiStudio keeps a sound effect as a song). `enabled` is the set of
    FAMISTUDIO_* defines that the engine has on (default: read engine/src/audio.s); None skips the feature check."""
    export, out_dir = Path(export).resolve(), Path(out_dir).resolve()
    text = export.read_text()
    check_export_text(text, export.name)
    music_songs = list(music_songs)
    chips = expansion_chips_in_text(text)
    if chips:
        names = song_names(text)
        raise expansion_error(export.name, [names[s] if s < len(names) else f"song {s}" for s in music_songs], chips)
    if enabled is _ENGINE_CONFIG:
        enabled = engine_enabled_features()
    if enabled is not None and DPCM_FLAG in enabled:
        raise dpcm_enabled_error()
    out_dir.mkdir(parents=True, exist_ok=True)
    music_s, sfx_s, dmc = out_dir / "music.s", out_dir / "sfx.s", out_dir / "music.dmc"
    for stale in (music_s, sfx_s, dmc):
        stale.unlink(missing_ok=True)
    def run(command: str, target: Path, songs: Iterable[int]) -> str:
        args = [str(export), command, str(target), "-famistudio-asm-format:ca65",
                "-export-songs:" + ",".join(str(int(s)) for s in songs)]
        log = _run_cli(args, out_dir)
        problems = _problems(log)
        if problems:
            raise AudioError(f"FamiStudio reported a problem with {export.name}:\n" + "\n".join(problems))
        if not target.is_file():
            raise AudioError(f"FamiStudio wrote no {target.name} for {export.name}. Its output:\n{log.strip()}")
        return log
    log = run("famistudio-asm-export", music_s, list(music_songs))
    sfx_list = list(sfx_songs)
    if sfx_list:
        log += run("famistudio-asm-sfx-export", sfx_s, sfx_list)
    music_text = music_s.read_text()
    label = re.search(r"^(music_data_\w+):", music_text, re.M)
    if not label:
        raise AudioError(f"{music_s.name} has no music_data_<project> label")
    flags = required_flags(music_text)
    if expansion_chips_in_header(music_text):
        names = song_names(text)
        raise expansion_error(export.name, [names[s] if s < len(names) else f"song {s}" for s in music_songs],
                              expansion_chips_in_header(music_text))
    if enabled is not None and missing_features(flags, enabled, dmc.stat().st_size if dmc.is_file() else 0):
        raise feature_error(export.name, _features_per_track(export, list(music_songs), enabled, out_dir))
    return AudioConversion(music_s, sfx_s if sfx_list else None, label.group(1), flags, log, dmc if dmc.is_file() else None)
def _features_per_track(export: Path, songs: list[int], enabled: set[str], out_dir: Path) -> list[tuple[str, list[str]]]:
    """Export each music song on its own to find which track needs which missing feature (the flags are per export)."""
    names = song_names(export.read_text())
    probe = out_dir / "probe"
    probe.mkdir(exist_ok=True)
    result = []
    for song in songs:
        target = probe / f"song{song}.s"
        _run_cli([str(export), "famistudio-asm-export", str(target), "-famistudio-asm-format:ca65", f"-export-songs:{song}"], out_dir)
        dmc = target.with_suffix(".dmc")
        missing = missing_features(required_flags(target.read_text()), enabled, dmc.stat().st_size if dmc.is_file() else 0)
        if missing:
            result.append((names[song] if song < len(names) else f"song {song}", missing))
    shutil.rmtree(probe)
    return result
def song_names(text: str) -> list[str]:
    return [p[1].get("Name", "") for ln in text.splitlines() if (p := _split(ln)) and p[0] == "Song"]
def audio_data_source(conv: AudioConversion, export_name: str, empty_sfx: bool = False) -> str:
    """The assembler file that places the converted data in the music bank under the names that audio.s imports."""
    # With DPCM, the sample list of music.s is relative to FAMISTUDIO_DPCM_PTR, a constant that famistudio_ca65.s computes from
    # FAMISTUDIO_DPCM_OFF. audio.s must export it with `.export FAMISTUDIO_DPCM_PTR: absolute` (music.s imports it as absolute).
    lines = [f"; Generated by nesbuild from {export_name} (task 3.2, decision DR3). Do not edit.",
             '.segment "BANK5"', f'.include "{conv.music_s.name}"']
    if conv.sfx_s is not None:
        lines.append(f'.include "{conv.sfx_s.name}"')
    if conv.sfx_s is None and empty_sfx:
        lines.append(empty_sfx_table().rstrip("\n"))        # `sounds` is imported by audio.s even when the game has no effects (task 9.6)
    if conv.dpcm is not None:
        # the sample data is read by the DMC at FAMISTUDIO_DPCM_OFF ($C000 to $FFC0, a multiple of 64): the linker configuration
        # must define a DPCM segment there (a configuration without one fails to link, which is what an engine with DPCM off needs)
        lines += ['.segment "DPCM"', f'.incbin "{conv.dpcm.name}"']
    lines += [f"music_data = {conv.music_label}", ".export music_data"]
    return "\n".join(lines) + "\n"


# ---- several tracks, several files (task 9.6, part 3) ----
# audio.yaml names one export file per track, but the Sound_Engine plays one music data block (one FamiStudio project). merge_exports puts the tracks
# into one project: song k of the project is track k of audio.yaml. The files must agree on the tempo mode (the engine is built for one of them) and must
# not define two different things under one name.
_TOP = re.compile(r"^\t(?=\S)")


def _blocks(text: str) -> tuple[str, list[tuple[str, str, list[str]]]]:
    """The Project line and the blocks below it, each as (kind, name, lines): a block is a line with one tab of indentation and the deeper lines after it."""
    lines = text.rstrip("\n").split("\n")
    blocks: list[tuple[str, str, list[str]]] = []
    for ln in lines[1:]:
        if _TOP.match(ln):
            p = _split(ln)
            blocks.append((p[0] if p else "", p[1].get("Name", "") if p else "", [ln]))
        elif blocks:
            blocks[-1][2].append(ln)
    return lines[0], blocks


def merge_exports(files: list[Path]) -> str:
    """One FamiStudio text export with the song of every file, in the order of `files`. A file has exactly one Song. Instruments, arpeggios and DPCM samples of the
    files are shared by name: the same name with different lines is an error (so is a repeated Song name)."""
    project: str | None = None
    tempo = None
    shared: dict[tuple[str, str], list[str]] = {}
    order: list[tuple[str, str]] = []
    songs: list[tuple[str, list[str]]] = []
    for f in files:
        text = Path(f).read_text()
        check_export_text(text, Path(f).name)
        head, blocks = _blocks(text)
        p = _split(head)
        mode = p[1].get("TempoMode", "FamiStudio") if p else ""
        if tempo is None:
            project, tempo = head, mode
        elif mode != tempo:
            raise AudioError(f"{Path(f).name}: tempo mode {mode} but {tempo} in the first track: the Sound_Engine is built for one tempo mode, so every track of a "
                             "Game_Project needs the same one")
        n_songs = sum(1 for k, _, _ in blocks if k == "Song")
        if n_songs != 1:
            raise AudioError(f"{Path(f).name}: a track file holds exactly one song, this one holds {n_songs}")
        for kind, name, lines in blocks:
            if kind == "Song":
                if any(name == s for s, _ in songs):
                    raise AudioError(f"{Path(f).name}: song name '{name}' is used by two tracks")
                songs.append((name, lines))
            elif (kind, name) in shared:
                if shared[(kind, name)] != lines:
                    raise AudioError(f"{Path(f).name}: {kind.lower()} '{name}' is defined differently in another track file; rename one of them")
            else:
                shared[(kind, name)] = lines
                order.append((kind, name))
    out = [project or ""]
    for key in order:
        out += shared[key]
    for _, lines in songs:
        out += lines
    return "\n".join(out) + "\n"


def convert_tracks(project: Path, tracks: list[dict], out_dir: Path, enabled=_ENGINE_CONFIG, sounds: list[dict] | None = None) -> AudioConversion:
    """Merge the track files of audio.yaml (`tracks`: name and file, project-relative) and convert the result: song k is track k. Writes `tracks.txt` (the merged export) and
    the converted data to `out_dir`. `sounds` (the sound effects of audio.yaml, same fields) are one song each after the tracks; they go to sfx.s, and the effect index of the
    Sound_Engine is the place in the list (arena build; without sounds nothing changes)."""
    sounds = sounds or []
    files = []
    for t in list(tracks) + list(sounds):
        f = Path(project) / t["file"]
        if not f.is_file():
            raise AudioError(f"audio.yaml: '{t['name']}': the file {t['file']} does not exist")
        files.append(f)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    merged = out_dir / "tracks.txt"
    merged.write_text(merge_exports(files))
    return convert_export(merged, out_dir, music_songs=range(len(tracks)), sfx_songs=range(len(tracks), len(files)), enabled=enabled)


def empty_sfx_table() -> str:
    """The `sounds` table of a build with no sound effects (audio.s imports it): one list, no effect."""
    return ".export sounds\nsounds:\n    .word effects, effects\neffects:\n"


def _config_records(models, stem: str, key: str) -> list:
    from .limits import _records
    return _records(models, stem, key)


def tracks_of(models) -> list[dict]:
    """The `tracks` of audio.yaml as plain dicts (name, file), in file order: the song index of a track is its place in this list."""
    return [{"name": str(t["name"]), "file": str(t["file"])} for t in _config_records(models, "audio", "tracks")]


def sounds_of(models) -> list[dict]:
    """The `sounds` of audio.yaml as plain dicts (name, file), in file order: the effect index of a sound is its place in this list."""
    return [{"name": str(t["name"]), "file": str(t["file"])} for t in _config_records(models, "audio", "sounds")]


def tour_music_header(models) -> str:
    """tour_music.h for tour.c (task 9.6 part 3): the song index of the Area_Intro jingle (`area_intro_jingle` of audio.yaml) and `tour_area_song(area)`, the song of each Area
    (`music` of areas.yaml, a track name), one `case` per Area (R31.18: a switch, no table). An Area without `music` plays song 0."""
    names = [t["name"] for t in tracks_of(models)]
    out = ["/* tour_music.h: generated by the Build_Tool (task 9.6 part 3). Do not edit. Song k is track k of audio.yaml: " + ", ".join(f"{k} {n}" for k, n in enumerate(names)) + ". */"]
    jingle = None
    for file in sorted(models):
        data = models[file]
        if file.split(".", 1)[0] == "audio" and isinstance(data, dict) and data.get("area_intro_jingle"):
            jingle = str(data["area_intro_jingle"])
    if jingle is None or jingle not in names:
        raise AudioError(f"audio.yaml: area_intro_jingle '{jingle}' is not one of the tracks ({', '.join(names)})")
    out.append(f"#define TOUR_SONG_INTRO {names.index(jingle)}")
    for k, snd in enumerate(sounds_of(models)):        # the arena's sound effects: TOUR_SFX_<NAME> is the effect index (the place in `sounds`)
        out.append(f"#define TOUR_SFX_{re.sub('[^0-9A-Za-z]', '_', snd['name']).upper()} {k}")
    out += ["static unsigned char tour_area_song(unsigned char area)", "{", "    switch (area) {"]
    for k, area in enumerate(_config_records(models, "areas", "areas")):
        music = area.get("music")
        if music is None:
            continue
        if str(music) not in names:
            raise AudioError(f"areas.yaml: Area '{area.get('name')}': music '{music}' is not one of the tracks ({', '.join(names)})")
        out.append(f"    case {k}: return {names.index(str(music))};")
    out += ["    default: return 0;", "    }", "}", ""]
    return "\n".join(out)

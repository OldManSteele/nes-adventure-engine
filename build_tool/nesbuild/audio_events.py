"""Audio events (task 13.4 part B; R46.1, R46.5, R46.6, R46.7, R46.9, R46.11; docs/spec-proposals/audio-13-4.md decisions 3, 5, 7, 8).
Reads `events`, `low_health`, the sound priorities, the flow tracks and the Item `jingle` of the audio assignments and writes two files that
only the --sound ROM includes (engine/src/sound.inc, part C): generated/audio_events.h (C macros) and generated/audio_events.inc (ca65 tables).
The jingle length is computed from the FamiStudio text export of the track (no .NET needed): the Sound_Engine has no end-of-song signal.
"""
from __future__ import annotations
import math
import re
from pathlib import Path
from typing import Any, Mapping
from .audio import AudioError, _split, sounds_of, tracks_of, _config_records
from .diagnostics import ErrorList
EVENTS = ("weapon_fire", "melee_swing", "item_collect", "extra_life", "damage", "death", "ability_acquired", "boss_defeat",
          "insufficient_ammo", "grapple", "grapple_miss", "blocked")        # the event index is the place in this list
NONE = 0xFF
STREAM0, STREAM1 = 0, 15              # audio.h AUDIO_SFX_STREAM0 / AUDIO_SFX_STREAM1
DEFAULT_LOOP_FRAMES = 24
FLOW = (("title_music", "TITLE"), ("ready_jingle", "READY"), ("game_over_jingle", "OVER"), ("area_intro_jingle", "AREA_INTRO"), ("win_jingle", "WIN"))
def _audio(models: Mapping[str, Any]) -> Mapping[str, Any]:
    return next((d for f, d in sorted(models.items()) if f.split(".", 1)[0] == "audio" and isinstance(d, dict)), {})
def has_events(models: Mapping[str, Any]) -> bool:
    a = _audio(models)
    return bool(a.get("events") or a.get("low_health"))
def files_present(models: Mapping[str, Any], project: Path) -> bool:
    return all((Path(project) / str(r["file"])).is_file() for k in ("tracks", "sounds") for r in _config_records(models, "audio", k))
def check_audio_files(models: Mapping[str, Any], project: Path, errors: ErrorList) -> None:
    """R46.7: every track and sound whose file does not exist is a Config_Error (file, line, field), in every build."""
    for key in ("tracks", "sounds"):
        for rec in _config_records(models, "audio", key):
            f = str(rec["file"])
            if not (Path(project) / f).is_file():
                errors.add_text("config/audio.yaml", getattr(rec, "key_lines", {}).get("file", getattr(rec, "line", 1)),
                                f"{key}[{rec['name']}].file", "an audio file that exists in the Game_Project (R46.7)", f"{f} (not found)")
def song_frames(text: str, name: str = "track") -> int:
    """The length in frames of the first song of a FamiStudio text export (one pass, loops not repeated)."""
    proj = _split(text.splitlines()[0]) if text.strip() else None
    song = next((p[1] for ln in text.splitlines() if (p := _split(ln)) and p[0] == "Song"), None)
    if proj is None or song is None:
        raise AudioError(f"{name}: no Song line, the length of the jingle cannot be computed")
    rows = int(song.get("Length", "1")) * int(song.get("PatternLength", "1"))
    if proj[1].get("TempoMode") == "FamiTracker":
        speed, tempo = int(song.get("FamiTrackerSpeed", "6")), int(song.get("FamiTrackerTempo", "150"))
        return math.ceil(rows * speed * 150 / tempo)
    groove = [int(v) for v in re.split(r"[-,]", song.get("Groove", "")) if v.strip()] or [int(song.get("NoteLength", "6"))]
    return math.ceil(rows * sum(groove) / len(groove))
def track_frames(project: Path, models: Mapping[str, Any]) -> list[int]:
    return [song_frames((Path(project) / t["file"]).read_text(), t["name"]) for t in tracks_of(models)]
def event_tables(models: Mapping[str, Any]) -> dict:
    """Everything the two files hold, as plain values."""
    a = _audio(models)
    sounds = {s["name"]: k for k, s in enumerate(sounds_of(models))}
    prio = {str(r["name"]): int(r["priority"]) for r in _config_records(models, "audio", "sounds")}
    names = [t["name"] for t in tracks_of(models)]
    ev = a.get("events") or {}
    effect = [sounds[ev[e]] if e in ev else NONE for e in EVENTS]
    priority = [prio[ev[e]] if e in ev else 0 for e in EVENTS]
    low = a.get("low_health")
    low_t = None
    if low:
        low_t = {"effect": sounds[low["sound"]], "priority": prio[low["sound"]], "stream": STREAM1,
                 "percent": int(low["threshold_percent"]), "loop_frames": int(low.get("loop_frames", DEFAULT_LOOP_FRAMES))}
    items = [next(r for r in _config_records(models, "items", "items") if str(r["name"]) == n) for n in sorted(str(r["name"]) for r in _config_records(models, "items", "items"))]
    ijingle = [names.index(str(r["jingle"])) if r.get("jingle") else NONE for r in items]
    return {"effect": effect, "priority": priority, "stream": [STREAM0] * len(EVENTS), "low": low_t, "item_jingle": ijingle,
            "flow": {key: names.index(str(a[key])) for key, _ in FLOW if a.get(key) in names}, "track_names": names}
def _macro(s: str) -> str:
    return re.sub("[^0-9A-Za-z]", "_", s).upper()
def audio_events_files(project: Path, models: Mapping[str, Any]) -> tuple[str, str]:
    """(audio_events.h, audio_events.inc). Deterministic: the same inputs give the same bytes."""
    t, frames = event_tables(models), track_frames(project, models)
    h = ["/* audio_events.h: generated by the Build_Tool (task 13.4 part B). Do not edit. Event index -> effect index is audio_event_effect (audio_events.inc). */"]
    for k, e in enumerate(EVENTS):
        h.append(f"#define AEV_{e.upper()} {k}")
    h += [f"#define AEV_COUNT {len(EVENTS)}", f"#define AEV_NONE {NONE}"]
    for key, label in FLOW:
        if key in t["flow"]:
            h.append(f"#define AUDIO_SONG_{label} {t['flow'][key]}")
    for k, n in enumerate(t["track_names"]):
        h.append(f"#define AUDIO_SONG_{_macro(n)} {k}")
        h.append(f"#define AUDIO_FRAMES_{_macro(n)} {frames[k]}")
    if t["low"]:
        lo = t["low"]
        h += [f"#define AUDIO_LOW_HEALTH_EFFECT {lo['effect']}", f"#define AUDIO_LOW_HEALTH_PERCENT {lo['percent']}",
              f"#define AUDIO_LOW_HEALTH_LOOP_FRAMES {lo['loop_frames']}", f"#define AUDIO_LOW_HEALTH_PRIORITY {lo['priority']}",
              f"#define AUDIO_LOW_HEALTH_STREAM {lo['stream']}"]
    h.append("")
    def byte(label: str, vals: list[int]) -> list[str]:
        return [f".export {label}", f"{label}:"] + ([f"    .byte {', '.join(str(v) for v in vals)}"] if vals else []) + [""]
    inc = ["; audio_events.inc: generated by the Build_Tool (task 13.4 part B). Do not edit. Included by engine/src/sound.inc (task 13.4 part C, the --sound ROM only).",
           f"AEV_COUNT = {len(EVENTS)}"]
    if t["low"]:
        lo = t["low"]
        inc += [f"AUDIO_LOW_HEALTH_EFFECT = {lo['effect']}", f"AUDIO_LOW_HEALTH_PERCENT = {lo['percent']}",
                f"AUDIO_LOW_HEALTH_LOOP_FRAMES = {lo['loop_frames']}", f"AUDIO_LOW_HEALTH_PRIORITY = {lo['priority']}"]
    inc += byte("audio_event_effect", t["effect"]) + byte("audio_event_priority", t["priority"]) + byte("audio_event_stream", t["stream"])
    inc += [".export audio_jingle_frames", "audio_jingle_frames:"] + [f"    .word {f}" for f in frames] + [""]
    inc += byte("item_jingle", t["item_jingle"])
    return "\n".join(h), "\n".join(inc)
def event_ids_inc() -> str:
    """generated/audio_events_ids.inc (task 13.4 part D1): the AEV_* event ids as ca65 equates only (no label), for the SOUND_EVENT hooks of engine/src/sound_hook.inc in any assembly file."""
    lines = ["; audio_events_ids.inc: generated by the Build_Tool (task 13.4 part D1). Do not edit. The event ids of R46.1 (the place in EVENTS), the same as audio_events.h."]
    lines += [f"AEV_{e.upper()} = {k}" for k, e in enumerate(EVENTS)]
    return "\n".join(lines) + "\n"
def music_bytes(*sources: Path | None) -> int:
    """The size of converted music and effect data: .byte items count 1, .word items 2 (the sizes of the .s files of FamiStudio's ca65 export)."""
    total = 0
    for p in sources:
        if p is None:
            continue
        for ln in Path(p).read_text().splitlines():
            m = re.match(r"\s*\.(byte|word)\s+([^;]*)", ln)
            if m:
                total += (1 if m.group(1) == "byte" else 2) * len([v for v in m.group(2).split(",") if v.strip()])
    return total

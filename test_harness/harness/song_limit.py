"""Per-song limit on the worst `famistudio_update` tick (decision of task 5, DR9; design 3.4 plans 3,700 cycles for the update).

The limit is measured, not estimated: the song plays in the emulator and every tick of one loop is timed, with the game's number of
effect streams busy. A song whose worst tick is over the limit is refused with a message that names the song, the track and the
pattern and row where that tick happens, so that a composer can thin that pattern. The Build_Tool does not run an emulator (its
output is deterministic and CI on Linux has no Mesen), so this check lives in the harness; task 7.5 adds the Build_Tool side.
"""
from __future__ import annotations
import re

SONG_UPDATE_LIMIT = 3700         # cycles: the Sound_Engine line of design 3.4 (DR9)
CHANNELS = ("pulse1", "pulse2", "triangle", "noise", "dpcm")


def song_timing(song_text: str, song_index: int = 0) -> dict:
    """Track name and FamiTracker-tempo timing of one song of a FamiStudio text export (rows x speed x 150 / tempo frames)."""
    songs = re.findall(r'^\s*Song .*$', song_text, re.M)
    line = songs[song_index]
    get = lambda key: re.search(rf'\b{key}="([^"]*)"', line).group(1)
    tempo, speed = int(get("FamiTrackerTempo")), int(get("FamiTrackerSpeed"))
    return {"track": get("Name"), "length": int(get("Length")), "pattern_length": int(get("PatternLength")),
            "tempo": tempo, "speed": speed, "frames_per_row": speed * 150 / tempo}


def locate(timing: dict, position: int) -> tuple[int, int]:
    """(pattern, row), both counted from 0, of a frame `position` frames into one pass of the song. The engine's rows last 5 or 6
    frames, so the position is rounded to the nearest row (a row start is within half a row of the formula)."""
    row = round(position / timing["frames_per_row"]) % (timing["length"] * timing["pattern_length"])
    return divmod(row, timing["pattern_length"])


def refusal_message(song: str, timing: dict, cycles: int, position: int, effect_streams: int, channels: list[str],
                    limit: int = SONG_UPDATE_LIMIT) -> str:
    pattern, row = locate(timing, position)
    return (f"{song}: track '{timing['track']}' is refused: its worst famistudio_update tick costs {cycles} cycles with "
            f"{effect_streams} effect streams active, over the limit of {limit} cycles. "
            f"The worst tick is at pattern {pattern}, row {row} (both counted from 0; frame {position} of the loop; channels reading their stream: "
            f"{', '.join(channels) or 'none'}). Thin that pattern: fewer channels starting at once, fewer instrument changes.")


def check_song(song: str, song_text: str, cycles: dict, ticks: range, first: int, effect_streams: int, channels_at,
               limit: int = SONG_UPDATE_LIMIT, song_index: int = 0) -> str | None:
    """None when every tick in `ticks` (one loop; `first` is the tick where the loop starts) costs at most `limit` cycles, else
    the refusal message. `cycles` maps a tick to its cycles with `effect_streams` busy; `channels_at(tick)` names the channels
    that read their stream on that tick."""
    worst = max(ticks, key=lambda k: (cycles[k], -k))
    if cycles[worst] <= limit:
        return None
    return refusal_message(song, song_timing(song_text, song_index), cycles[worst], worst - first, effect_streams,
                           list(channels_at(worst)), limit)


def measurement_entry(song: str, song_text: str, cycles: dict, ticks: range, first: int, effect_streams: int, song_index: int = 0) -> dict:
    """The worst tick of one song as one entry of the measurement file that the Build_Tool reads (task 7.5, `nesbuild.limits`). `song`
    is the song file as the project's `audio.yaml` names it (for example `audio/town.txt`), the key the Build_Tool matches on. Pattern
    and row are counted from 0 and the earliest of equal ticks is named, as in `check_song`."""
    worst = max(ticks, key=lambda k: (cycles[k], -k))
    timing = song_timing(song_text, song_index)
    pattern, row = locate(timing, worst - first)
    return {"song": song, "track": timing["track"], "effect_streams": effect_streams, "cycles": cycles[worst],
            "pattern": pattern, "row": row}


def write_measurements(path, entries: list[dict]) -> None:
    """Write the measurement file: `{"format": 1, "tracks": [...]}`, entries sorted by song so the file is stable."""
    import json
    from pathlib import Path
    Path(path).write_text(json.dumps({"format": 1, "tracks": sorted(entries, key=lambda e: e["song"])}, indent=2, sort_keys=True) + "\n")

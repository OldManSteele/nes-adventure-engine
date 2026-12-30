# Audio of the HUD demo
Two tracks, one FamiStudio text export each (`config/audio.yaml`; song 0 theme, 1 intro). No third-party music.
| File | Used for | What it is |
|---|---|---|
| `theme.txt` | the music of both Areas (song 0) | the `Theme` song of `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo |
| `intro.txt` | the Area_Intro jingle (song 1) | task 13.4 part E: the real jingle of `games/sound_demo/audio/intro.txt` (original, CC0, 72 frames; it replaces the `Blip` stand-in) |
Written by `build_tool/scripts/make_hud_demo.py` (`derive_spike_songs` of `make_template.py`).

## Task 13.4 part D2: the sound events of the boss sprite ROM
The ROM is built with `-D SOUND_EVENTS -D SOUND_JINGLES` (Item collection, extra life, Ability acquisition, Boss defeat and the locked Door). Songs 2 and 3 and the five effects are copies of the files of `games/sound_demo/audio` (original, CC0, written by `build_tool/scripts/make_sound_demo.py`; `make_boss_sprites_sound.py` copies them).
| File | Used for | What it is |
|---|---|---|
| `item_jingle.txt` | the jingle of the Item heart (song 2) | original, 36 frames |
| `ability_jingle.txt` | the jingle of the Ability Item relic (song 3) | original, 72 frames |
| `item.txt`, `extra_life.txt`, `ability.txt`, `boss_defeat.txt`, `blocked.txt` | effects 0 to 4 of `config/audio.yaml` | original, one flat note per channel |
## Task 13.4 part E: the Boss music
| File | Used for | What it is |
|---|---|---|
| `boss_theme.txt` | the music of the Boss warden (song 4) | `theme.txt` with the lead (Square 1) one octave lower, song name `Boss` (original test data, CC0) |

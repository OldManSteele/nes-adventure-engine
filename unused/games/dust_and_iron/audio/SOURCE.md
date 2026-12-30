# Audio of Dust and Iron (task 14.2 part B1)
Original test data, public domain (CC0). No third-party music (the third-party rule allows Mars in `games/tour` and `games/arena` only). Song k = track k, effect k = sound k (`config/audio.yaml`).
| File | Used for | What it is |
|---|---|---|
| `frontier.txt` | the music of Frontier Town (song 0) | a copy of `games/flow_sound/audio/theme.txt` with the song renamed "Frontier" |
| `boss.txt` | the Bandit Chief (song 1) | `frontier.txt` at `FamiTrackerSpeed` 6 instead of 10 (faster), song renamed "Showdown" |
| `title.txt` | the title screen (song 2) | `games/flow_sound/audio/title.txt` with the song renamed "Title" |
| `ready.txt`, `over.txt`, `intro.txt` | the Ready_Screen, Game Over and Area_Intro jingles (songs 3 to 5) | copies of the files of `games/flow_sound/audio` |
| `shot.txt`, `hurt.txt`, `lasso_hit.txt`, `lasso_miss.txt`, `swing.txt`, `death.txt`, `no_ammo.txt` | the sound effects (effects 0 to 6) | copies of the files of `games/drift_demo/audio` |
| `song_limits.json` | the measured worst tick of each track, read by the build | written by `write_file()` of `test_harness/tests/test_dust_and_iron_song_limits.py` |
| `item.txt`, `extra_life.txt`, `ability.txt`, `boss_defeat.txt`, `blocked.txt` | the item, extra life, Ability, Boss defeat and locked gate events (effects 7 to 11) | copies of the files of `games/sound_demo/audio` (original, CC0, written by `build_tool/scripts/make_sound_demo.py`) |
| `item_jingle.txt`, `ability_jingle.txt` | the Item jingles (songs 6 and 7; items.yaml `jingle`, task 15 part B5) | copies of the files of `games/sound_demo/audio` (original, CC0, written by `build_tool/scripts/make_sound_demo.py`) with the song renamed "ItemJingle" and "AbilityJingle" (`ready.txt` and `over.txt` hold songs of the same original names) |
| `low_health.txt` | the low-health loop (effect 12; audio.yaml `low_health`, task 15 part B5) | a copy of `games/sound_demo/audio/low_health.txt` (original, CC0) |

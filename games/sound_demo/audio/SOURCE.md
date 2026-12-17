# Audio of the sound demo
Task 13.4 part C. Song k is track k and effect k is sound k of `config/audio.yaml`.
| File | Used for | What it is |
|---|---|---|
| `canyon.txt` | the music of both Areas (song 0) | the `Theme` song of the project's own `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo (a byte-for-byte copy of `games/tour/audio/canyon.txt`) |
| `intro.txt` | the Area_Intro jingle (song 1) | original, 60 frames |
| `item_jingle.txt` | the Item jingle (song 2) | original, 36 frames |
| `ability_jingle.txt` | the Ability jingle (song 3) | original, 72 frames |
| `fire.txt`, `swing.txt`, `item.txt`, `extra_life.txt`, `hurt.txt`, `death.txt`, `ability.txt`, `boss_defeat.txt`, `no_ammo.txt`, `lasso_hit.txt`, `lasso_miss.txt`, `blocked.txt` | the 12 events of R46.1 (effects 0 to 11) | original, one flat note per channel |
| `low_health.txt` | the low-health loop (effect 12, Square2, 4 frames, restarted every 24 frames) | original |
The jingles and effects are written by `build_tool/scripts/make_sound_demo.py` (public domain, CC0; decision 6 of `docs/spec-proposals/audio-13-4.md`) and may be replaced.

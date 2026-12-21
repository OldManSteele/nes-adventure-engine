# Audio of the sprite demo
Two tracks, one FamiStudio text export each, byte-for-byte copies of the tour's files. `config/audio.yaml` lists them; the Build_Tool merges them into one project (song 0 canyon, 1 intro). There is no Mars here: the user lifted the project's third-party audio rule for Mars for `games/tour` and the arena only (see `test_harness/fixtures/audio/third_party/README.md`), so both Areas play canyon.
| File | Used for | What it is |
|---|---|---|
| `canyon.txt` | the music of both Areas (song 0) | the `Theme` song of the project's own `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo |
| `intro.txt` | the Area_Intro jingle (song 1), a stand-in | the `Blip` song of the same file, in FamiTracker tempo |
## canyon.txt and intro.txt
Derived by `build_tool/scripts/make_template.py` from `spike_sample.txt`, one song each. The file is in FamiStudio tempo, and Mars needs FamiTracker tempo (137 and speed 5, 5.47 frames a row), which a FamiStudio-tempo song cannot share a Sound_Engine with. So the two songs were re-written in FamiTracker tempo with the same timing in frames: `Theme` has tempo 150, speed 10 (10 frames a row, times and durations divided by 10); `Blip` has tempo 150, speed 2 (2 frames a row, times and durations and the pattern length divided by 2). Notes, instruments and envelopes are unchanged.

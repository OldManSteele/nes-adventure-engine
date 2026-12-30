# Audio of the HUD demo
Two tracks, one FamiStudio text export each (`config/audio.yaml`; song 0 theme, 1 intro). No third-party music.
| File | Used for | What it is |
|---|---|---|
| `theme.txt` | the music of both Areas (song 0) | the `Theme` song of `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo |
| `intro.txt` | the Area_Intro jingle (song 1), a stand-in | the `Blip` song of the same file, in FamiTracker tempo. The real jingle comes with task 13.4 |
Written by `build_tool/scripts/make_hud_demo.py` (`derive_spike_songs` of `make_template.py`).

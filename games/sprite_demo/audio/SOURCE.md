# Audio of the tour
Three tracks, one FamiStudio text export each. `config/audio.yaml` lists them; the Build_Tool merges them into one project (song 0 meadow, 1 canyon, 2 intro).
| File | Used for | What it is |
|---|---|---|
| `meadow.txt` | the Meadow Area music (song 0) | **Mars** from "NES Shooter Music (5 tracks, 3 jingles)", see below |
| `canyon.txt` | the Canyon Area music (song 1) | the `Theme` song of the project's own `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo |
| `intro.txt` | the Area_Intro jingle (song 2), a stand-in | the `Blip` song of the same file, in FamiTracker tempo. The real jingle comes with task 13.4 and R46.1 |
## meadow.txt: Mars
| Field | Value |
|---|---|
| Title | Mars (a track of "NES Shooter Music (5 tracks, 3 jingles)") |
| Author | SketchyLogic |
| URL | https://opengameart.org/content/nes-shooter-music-5-tracks-3-jingles |
| License | CC0 1.0 (public domain dedication), confirmed by the user on the page above on 2026-12-03 |
| Derivation | `Mars.ftm` (FamiTracker) was exported with the pinned FamiStudio 4.5.4 (`famistudio-txt-export`) and reduced to the 2A03 channels, because an MMC3 board has no expansion audio: `build_tool/nesbuild/strip_expansion.py --no-dpcm` removed the VRC6 channels and instruments and the DPCM channel and sample (DPCM is not supported, design.md section 11 item 15). The 2A03 channels are unchanged. `meadow.txt` is a byte-for-byte copy of `test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/mars-2a03-nodpcm.txt` (see the SOURCE.md there). |
The user lifted the project's third-party audio rule for Mars and for `games/tour` only (see `test_harness/fixtures/audio/third_party/README.md`).
## canyon.txt and intro.txt
Derived by `build_tool/scripts/make_template.py` from `spike_sample.txt`, one song each. The file is in FamiStudio tempo, and Mars needs FamiTracker tempo (137 and speed 5, 5.47 frames a row), which a FamiStudio-tempo song cannot share a Sound_Engine with. So the two songs were re-written in FamiTracker tempo with the same timing in frames: `Theme` has tempo 150, speed 10 (10 frames a row, times and durations divided by 10); `Blip` has tempo 150, speed 2 (2 frames a row, times and durations and the pattern length divided by 2). Notes, instruments and envelopes are unchanged.

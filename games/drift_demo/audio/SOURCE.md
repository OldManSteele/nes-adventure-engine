# Audio of the drift demo (a copy of the arena's audio folder, task 13B.6; the two tracks replaced in task 14.1)
Two tracks and seven sound effects, one FamiStudio text export each. The effects (`shot.txt`, `hurt.txt`, `lasso_hit.txt`, `lasso_miss.txt`, `swing.txt`, `death.txt`, `no_ammo.txt`, effect index 0 to 6) are original sounds of one to three notes written by `sound_files` in `build_tool/scripts/make_arena.py` (public domain, CC0; task 13.4 part D1) and may be replaced; `config/audio.yaml` names the event each one plays. `config/audio.yaml` lists them; the Build_Tool merges them into one project (song 0 meadow, 1 intro). Every Area uses song 0 (Mars). There is no other music in this folder: never Theme or Blip of `spike_sample.txt`, no Mercury (4,403 cycles, over the DR9 limit of 3,700).
| File | Used for | What it is |
|---|---|---|
| `meadow.txt` | the music of every Area, the title, the ready and game over tracks (song 0) | a copy of `games/flow_sound/audio/theme.txt`, an original test song (CC0); task 14.1 replaced the copy of Mars that task 13B.6 had taken from `games/arena`: the third-party rule allows Mars in `games/tour` and `games/arena` only |
| `intro.txt` | the Area_Intro jingle (song 1) | a copy of `games/flow_sound/audio/intro.txt`, an original test jingle (CC0); task 14.1 replaced the excerpt of Mars |
## Mars
| Field | Value |
|---|---|
| Title | Mars (a track of "NES Shooter Music (5 tracks, 3 jingles)") |
| Author | SketchyLogic |
| URL | https://opengameart.org/content/nes-shooter-music-5-tracks-3-jingles |
| License | CC0 1.0 (public domain dedication), confirmed by the user on the page above on 2026-12-03 |
| Derivation | `Mars.ftm` (FamiTracker) was exported with the pinned FamiStudio 4.5.4 (`famistudio-txt-export`) and reduced to the 2A03 channels, because an MMC3 board has no expansion audio: `build_tool/nesbuild/strip_expansion.py --no-dpcm` removed the VRC6 channels and instruments and the DPCM channel and sample (DPCM is not supported, design.md section 11 item 15), on 2026-12-03. The 2A03 channels are unchanged. `meadow.txt` is a byte-for-byte copy of the derived file (see the SOURCE.md next to it). |
## intro.txt: the excerpt
| Field | Value |
|---|---|
| Derived from | `meadow.txt` (Mars), by `cut_intro` in `build_tool/scripts/make_arena.py`, run by `.venv/bin/python build_tool/scripts/make_arena.py` |
| Method | The song has one pattern. On each of the four channels it is the pattern that Mars plays in the 4th pattern slot (time 3), rows 0 to 31 of its 64 (a note that runs past row 31 is shortened to it). `Length` is 1, `PatternLength` is 32 and the song is named "Intro" (two songs of one name are refused). Instruments, tempo (137) and speed (5) are unchanged, and no note is edited. 32 rows are about 175 frames; the Area_Intro lasts 180 |
| Date | 2026-12 (task 10.7 part F) |
The user lifted the project's third-party audio rule for Mars and for `games/tour` and `games/arena` only (see `test_harness/fixtures/audio/third_party/README.md`).

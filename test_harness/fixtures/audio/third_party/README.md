# Third-party audio fixtures
Music written by other people, used only as test input for the audio converter and the sound engine measurements.
It is never shipped in a ROM and never copied into a Game_Project. One exception, decided by the user for task 9.6: Mars (CC0 1.0, `sketchylogic-nes-shooter/mars-2a03-nodpcm.txt`) is copied to `games/tour/audio/meadow.txt` and ships in the tour ROM, for `games/tour` only; the rule stays in force for everything else. The exception is extended to `games/arena` (decision 3 of task 10.7, `docs/spec-proposals/combat-10-7.md`): the same file is copied to `games/arena/audio/meadow.txt` and ships in the arena ROM, where every Area uses it. The arena's Area_Intro jingle `games/arena/audio/intro.txt` is a short excerpt of Mars made by `build_tool/scripts/make_arena.py` (see `games/arena/audio/SOURCE.md`). The arena has no other music.
| Folder | Title | Author | Source | License | Files | Modifications |
|---|---|---|---|---|---|---|
| `sketchylogic-nes-shooter` | NES Shooter Music (5 tracks, 3 jingles) | SketchyLogic | https://opengameart.org/content/nes-shooter-music-5-tracks-3-jingles | CC0 1.0 | `Mars.ftm`, `Mercury.ftm`; derived: `mercury-2a03.txt`, `mercury-2a03-nodpcm.txt`, `mars-2a03.txt`, `mars-2a03-nodpcm.txt` | originals unchanged; the four `.txt` files are modified works (VRC6 channels and instruments removed, and DPCM in the `-nodpcm` files, by `build_tool/nesbuild/strip_expansion.py` on 2026-12-03), see its `SOURCE.md`. The pack has 5 tracks and 3 jingles; only Mercury and Mars are kept here (as the sources of the 2A03-only derived copies used by the tests), the others are VRC6-only and can be downloaded again from the source URL |
Rules:
* Every pack has its own folder with a `SOURCE.md` (title, author, URL, license) and a row in the table above.
* Licenses with NC (non-commercial) or ND (no derivatives) terms are not accepted. Covers or transcriptions of commercial music are not accepted.
* A derived file (a modified copy of an original) is allowed only if the license allows modification. It is listed in `SOURCE.md` with the script that made it and the date, and the originals stay unchanged.
* Our own fixtures (for example `../spike_sample.txt`) are not third-party and stay outside this folder.
* Zip archives are git-ignored (`test_harness/fixtures/**/*.zip`).

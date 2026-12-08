# Task 5 notes: real FamiTracker songs against DR5, DR6 and DR9 (2A03-only copies of Mercury and Mars)

Status: working notes for the non-hardware part of task 5. Task 5 stays open (hardware run pending). `docs/task-guides/task-05/README.md` is not written.
In the third run nothing in `design.md`, the requirements, `milestones.md`, `ram-budget.md`, `engine/src/audio.s`, the linker configuration of the engine or the demo ROM was changed; the fourth run edited the spec files listed under "Decisions applied" (not the requirements, `milestones.md`, `engine/src/audio.s` or the demo ROM). The default spike ROM is byte-identical to the one before this run (SHA-256 `9bc2a1a7...91bb8`, built before and after). The `.ftm` originals are unchanged (their SHA-256 is pinned in the new test).

## Decisions applied (fourth run)

The user decided on the proposals below. Task 5 stays open (hardware run pending). The 16 strict xfail tests and `KNOWN_FAILURES` are gone; every test passes normally.

1. **Per-song limit, plan unchanged.** DR9 keeps 3,700 cycles (design 3.4). A song whose worst `famistudio_update` tick, with the game's 2 effect streams busy, is over 3,700 is refused. **It lives in the harness**: `test_harness/harness/song_limit.py` (`check_song`, host-tested in `test_song_limit.py`) and the loop test of `test_audio_real_song.py`. Reason: the Build_Tool is deterministic and does not run an emulator, and CI on Linux has no Mesen (design 1 and DR3). Task 7.5 got a bullet so that the Build_Tool reports and enforces it per Game_Project (a measurement step run by the harness, or a conservative static estimate). The build does not depend on Mesen. Message for Mercury (no DPCM): `mercury-2a03-nodpcm.txt: track 'New song' is refused: its worst famistudio_update tick costs 4412 cycles with 2 effect streams active, over the limit of 3700 cycles. The worst tick is at pattern 5, row 0 (both counted from 0; frame 1729 of the loop; channels reading their stream: pulse1, pulse2, triangle, noise). Thin that pattern: fewer channels starting at once, fewer instrument changes.` Mars (no DPCM, worst 3,532 with two effects) passes. The pattern and row come from the frame position in the loop, rounded to the nearest row by the tempo formula.
2. **DPCM stays off, a known limitation** (design.md section 11 item 15, status "Known limitation; DPCM refused (R46.12) until a split-safe method exists"). Before, a game could enable it by defining `FAMISTUDIO_CFG_DPCM_SUPPORT` in `audio.s`. Now `nesbuild.audio.convert_export` refuses that configuration (`dpcm_enabled_error`) and adds the limitation to the R46.12 refusal of a DPCM export (`DPCM_LIMITATION`). Both texts are tested exactly (`test_audio_convert.py`, `test_audio_real_song.py`). Drums use the noise channel. Revisit if a game needs sampled drums. The cause (DMC DMA stalls) is still inferred, not logged per frame.
3. **Controller double-read:** a bullet in task 8.4 (read until two consecutive reads match; harness fault test).
4. **`ram-budget.md`:** the measured real-song sizes and the projection (Mars 177 / 243 to 297, Mercury 191 / 229 to 283, zero page 8, ROM 2,200 and 2,436) are beside the plan row. The stale "RAM 492 of 936" in the Demo build text is now "492 of 1046" (no test reads that sentence; the tested tables are unchanged).
5. **DR5:** one sentence: a DPCM sample budget in the fixed banks (about 1 KB estimated) is deferred until a game enables DPCM. Proposal 3 below (the 1 KB budget and Config_Error) is therefore not applied.

How the 16 former xfail tests read now (`test_audio_real_song.py`):
* Mercury without DPCM (5 tests: 1 loop, 4 Room runs): `loop[mercury-2a03-nodpcm]` asserts the exact per-song refusal above (Mars's twin asserts that the song is accepted). The four Room runs still check the NMI, the split window and the stack; instead of the old 4,000 limit they assert that the Room run's worst update is over 3,700, in agreement with the refusal (Mars's runs assert at most 3,700).
* The DPCM variants (11 tests: Mercury loop 1, Room runs 4 and padded 2; Mars Room runs 3 and padded 1): replaced by `test_the_converter_refuses_every_track_...` (the exact Config_Error of each of the four derived tracks; the two with DPCM end with the limitation text) and `test_enabling_dpcm_to_play_a_dpcm_track_is_refused_too` (the exact error for an `audio.s` that turns DPCM on). The DPCM variants are no longer built or played; Mars without DPCM plays within the limit in the Room, padded and loop tests.
The DPCM build path (the `DPCM` linker segment and `FAMISTUDIO_DPCM_OFF` in the test copy) was removed from the test, because the converter now refuses it; the measured DPCM figures of this file stay as the record.

## Result (third run)

The user decided to make 2A03-only derived copies of Mercury and Mars (CC0 allows modification). Four derived tracks were made, built into feature-enabled copies of the engine and measured in Mesen 2.1.1. In short:
* **DR6 holds.** The Sound_Engine needs 177 bytes (Mars) and 191 bytes (Mercury) of RAM with the features these songs use, against the 196 that DR6 assumes. Zero page stays 8.
* **DR9 holds for Mars and does not hold for Mercury.** Mars: worst `famistudio_update` 3,335 (no DPCM) and 3,491 (DPCM), 365 and 209 under the plan of 3,700; with two effects 3,532 and 3,773 (73 over, on 1 tick of the loop). Mercury: 4,007 (no DPCM) and 4,386 (DPCM), **307 and 686 over the plan** and over the 4,000 test limit; with two effects 4,403 and 4,794 (**up to 1,094 over**). The frame still has room: the worst whole NMI is 7,252 cycles and leaves 22,528 of 29,780, above the 20,000 that the tests require.
* **New problem: DPCM delays the split.** With DPCM playing, the split IRQ's timed writes land late on some frames: the first write up to dot 289 (legal up to 284) and the last write up to dot 324 (it must be before dot 321). Mars: 1 to 4 frames of about 370 in 4 of 6 runs. Mercury: 4 to 16 frames in all 6 runs. Without DPCM every frame is correct, with the IRQ landing in the update as well. The likely cause is the DMC's sample reads, which stall the CPU for up to 4 cycles each (12 dots); see "The split with DPCM".
* **DR5:** the feature code fits the `$E000` bank (Mercury's set: 7,547 of 8,186 bytes, 639 free). DPCM data fits the `$C000` bank of the spike (Mercury's 3,840 bytes leave 64 bytes; Mars's 640 leave 3,264). Against DR5's full-Engine estimate for `$C000` (about 6.8 KB), Mars's 640 bytes fit and Mercury's 3,840 bytes do not: about **2,450 bytes are missing**.

### Step 1: the derived files

#### The strip script
`build_tool/nesbuild/strip_expansion.py` (new, 114 lines; `python -m nesbuild.strip_expansion IN.txt OUT.txt [--chip VRC6 ...] [--no-dpcm]`). It reads a FamiStudio text export and writes it again without:
* every `Channel` block of the named chips (the channel line and all deeper-indented lines: patterns, notes, instances). Chip channel names are matched by prefix (`VRC6`, `VRC7`, `FDS`, `MMC5`, `N163`, `S5B`, `EPSM`), so any FamiStudio expansion chip works;
* every `Instrument` with `Expansion="<chip>"`, with its envelope lines;
* the chip in `Expansions="..."` on the Project line (the attribute is removed when no chip is left, which is how FamiStudio writes a 2A03 project);
* with `--no-dpcm`: the `DPCM` channel, every `DPCMSample` and `DPCMMapping` line, and the instruments that hold only DPCM mappings.
Every other line is copied byte for byte. The default is every chip named on the Project line; an unknown chip name is an error. No dates or random values: the output depends only on the input and the options. Host tests: `build_tool/tests/test_strip_expansion.py` (7 tests).

#### How the files were made (2026-12-03)
```sh
export DOTNET_ROOT=$PWD/tools/dotnet/darwin-arm64
FS="tools/dotnet/darwin-arm64/dotnet tools/famistudio/darwin-arm64/FamiStudio.app/Contents/MacOS/FamiStudio.dll"
P=test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter
$FS $P/Mercury.ftm famistudio-txt-export /tmp/rs/Mercury.txt        # and Mars.ftm -> /tmp/rs/Mars.txt
.venv/bin/python -m nesbuild.strip_expansion /tmp/rs/Mercury.txt $P/mercury-2a03.txt              # 753 -> 450 lines
.venv/bin/python -m nesbuild.strip_expansion /tmp/rs/Mercury.txt $P/mercury-2a03-nodpcm.txt --no-dpcm   # 753 -> 334 lines
.venv/bin/python -m nesbuild.strip_expansion /tmp/rs/Mars.txt $P/mars-2a03.txt                    # 955 -> 510 lines
.venv/bin/python -m nesbuild.strip_expansion /tmp/rs/Mars.txt $P/mars-2a03-nodpcm.txt --no-dpcm         # 955 -> 487 lines
```
FamiStudio's import printed the same warnings as before (VRC6 saw volume; for Mercury "Stop note found at beginning of loop point, orphan stop note added" on Square 1). These are about the import of the `.ftm`, not about the derived files.

#### Checks
* **FamiStudio reads each derived file back.** `famistudio-txt-export` of each derived file gives the same text except the first line, where FamiStudio adds its defaults `Name="Untitled" Author="Unknown"` (the `.ftm` import has no name either). `famistudio-asm-export` of each writes music data with no `Error` or `Warning` line.
* **The converter no longer refuses them for the chip.** `convert_export` with the engine's own configuration now refuses them only for the features (R46.12), for example `track 'New song' needs FAMISTUDIO_USE_FAMITRACKER_TEMPO, FAMISTUDIO_USE_VOLUME_TRACK, FAMISTUDIO_CFG_DPCM_SUPPORT (DPCM samples)` for Mars. With those features on (a copy of the engine) it converts them. Tested per track.
* **No drift.** `test_audio_real_song.py` exports the `.ftm` again, runs the strip script and compares with the stored file, for all four. It also checks that the four 2A03 melodic channel blocks are the original's line for line, and the SHA-256 of `Mercury.ftm` and `Mars.ftm`.
* `SOURCE.md` and `third_party/README.md` list the four files as modified works (VRC6 channels and instruments removed, and DPCM in the `-nodpcm` files, by `build_tool/nesbuild/strip_expansion.py` on 2026-12-03, derived from the CC0 originals). `test_third_party_fixtures.py` now checks that every non-`.ftm` file of a pack is listed in `SOURCE.md` with the script that made it, and that the README row does not say "none".

#### Per-track report
Feature flags are FamiStudio's "Required flags" for the derived export. Note counts are the `Note` lines with a pitch in the pattern definitions of the export (a pattern that plays several times is counted once); "pitches" is the number of distinct pitches. I did not listen to any of them.

| Track | Features needed (besides 2 SFX streams, NTSC) | DPCM samples (in the export / bytes) | Square1 | Square2 | Triangle | Noise | DPCM |
|---|---|---|---|---|---|---|---|
| `mercury-2a03` | FAMITRACKER_TEMPO, VOLUME_TRACK, SLIDE_NOTES, VIBRATO, CFG_DPCM_SUPPORT | 3 (crag_snare, kick, NSTOM3) / 3,840 | 22 notes, 14 pitches, "Synth" | 6, 2, "Synth" | 96, 4, "TriangleBass" | 96, 3 (Bk, Chk, Snare) | 96, 3 |
| `mercury-2a03-nodpcm` | FAMITRACKER_TEMPO, VOLUME_TRACK, SLIDE_NOTES, VIBRATO | 0 / 0 | same | same | same | same | removed |
| `mars-2a03` | FAMITRACKER_TEMPO, VOLUME_TRACK, CFG_DPCM_SUPPORT | 1 (kick) / 640 | 98, 13, "PulseBass" (96), "PulseSurge" (2) | 100, 3, "PulseBass" (90), "PulseSurge" (10) | 100, 1, "TriangleBass" | 105, 4 (Snare, Chk, Bk) | 7, 1 |
| `mars-2a03-nodpcm` | FAMITRACKER_TEMPO, VOLUME_TRACK | 0 / 0 | same | same | same | same | removed |

Removed VRC6 parts: Mercury VRC6 Square1 "PulseLead" (23 notes, 7 pitches), VRC6 Square2 "Twinkle" (96, 9), Saw "SawBass" (96, 4). Mars VRC6 Square1 and Square2 "Horns" (14 and 11 notes), Saw "HornStab"/"Horns" (34). Each file defines 4 samples; only the mapped ones are exported (Mercury 3, Mars 1, `tamborin` is unused in both).

**Melody: mostly gone in both.** Judged from instrument names and note counts only:
* Mercury's lead ("PulseLead") and its arpeggio line ("Twinkle") were on VRC6. What is left is a sparse pulse "Synth" line (22 notes), a 4-pitch triangle bass and drums (noise and DPCM on every row). It is bass and drums with some pulse fill.
* Mars's lead ("Horns") was on VRC6. What is left is a busy pulse riff ("PulseBass", 13 pitches on pulse 1, 3 on pulse 2), a one-pitch triangle drone and noise drums, with one DPCM kick (7 notes). It keeps more of its music on the 2A03 than Mercury.
The measurement is still valid for the 2A03 cost of these patterns, instruments and effects: every 2A03 channel plays on almost every row, which is the expensive case. A song with its melody on the 2A03 would have similar row starts with more pitch changes; the cost per row start is what matters (below).

### Step 2: the measurements

#### Method
Every figure comes from `test_harness/tests/test_audio_real_song.py` (run with `NES_REAL_SONG_REPORT=<file>` it writes them all as JSON). For each derived track:
* A **copy of the engine** (`engine/` copied to a temporary directory) gets exactly the defines the track needs, added after `FAMISTUDIO_CFG_SFX_STREAMS = 2` in its `audio.s`. For the DPCM variants also `FAMISTUDIO_CFG_DPCM_SUPPORT = 1`, `FAMISTUDIO_DPCM_OFF = $D0C0` and `.export FAMISTUDIO_DPCM_PTR: absolute` (the music data refers to the samples relative to it), and the copy's `mmc3_spike.cfg` gets a test-only segment `DPCM: load = PRGC, align = $40` after `TESTRODATA`. The build links once to find where the segment lands, then again with `FAMISTUDIO_DPCM_OFF` set to that address; the test checks that the address did not move and that the ROM bytes there are the `.dmc` file.
* The music is the derived track (song 0); the sound effect is the "Blip" of `spike_sample.txt` (song 1), because the pack has no effects. `build_spike` got an `audio_sfx_export` option for this.
* **Loop:** the ROM plays two passes and the start of a third (about 5,000 and 5,800 frames). The loop length is measured from the engine's channel pointers (`famistudio_chn_ptr_lo/hi`): the sequence of pointer states, one entry per row, repeats exactly every pass, and the ticks where it starts again are the loop starts. (The tick sequence itself does not repeat exactly from pass to pass in FamiTracker tempo mode, because a row lasts 5 or 6 frames.) The cycle figures are over the first full loop (ticks 1 to L; tick 0, the start of the song, is reported apart).
* **Two effects:** both effect streams restarted every 24 ticks, for one pass. Each effect lasts 24 ticks, so both streams are busy on almost every tick, including every worst tick of the music.
* **Rooms:** the Room scripts of tasks 2.4 and 2.5 (Streaming column or row and a full generic PPU queue on every frame) only run about 400 frames. So a second copy of the engine runs the song ahead inside `audio_init`, with the NMI off, to 40 ticks before the worst tick of the loop; the Room run then contains that tick. The test checks that the worst update in the Room run is the worst tick of the loop (within 16 cycles; with DPCM playing, the DMC's reads add a few cycles: 4,388 against 4,386). The NMI timing, IRQ masking, stack and PPU scroll checks are those of `test_audio.py` (3.1 and 3.2).
* **Split with the IRQ inside the update:** the 3.2 padded build (a counted wait of about 2,570 cycles at the start of the sound call) of the run-ahead copy, in both Rooms.

#### Results per variant

| Figure | `mars-2a03-nodpcm` | `mars-2a03` | `mercury-2a03-nodpcm` | `mercury-2a03` |
|---|---|---|---|---|
| Loop length, measured (formula rows x speed x 150 / tempo) | **2,813 frames**, twice (2,802.9) | 2,813, twice | **2,420**, twice (2,417.3) | 2,420, twice |
| Ticks of a loop on which the APU registers change | 2,492 of 2,813 | 2,492 | 1,888 of 2,420 | 1,888 |
| APU written on every tick of two passes | yes | yes | yes | yes |
| `famistudio_update`, music alone: min / mean / max | 755 / 1,140 / **3,335** | 755 / 1,144 / **3,491** | 717 / 1,300 / **4,007** | 720 / 1,339 / **4,386** |
| Mean on ticks with a row start / without | 1,804 / 993 | 1,830 / 992 | 1,900 / 1,163 | 2,074 / 1,172 |
| Tick 0 (song start) | 2,817 | 2,918 | 2,587 | 2,813 |
| Two effects: min / mean / max | 792 / 1,374 / **3,532** | 792 / 1,378 / **3,773** | 717 / 1,539 / **4,403** | 720 / 1,581 / **4,794** |
| Ticks of a loop over 3,700 (alone / two effects) | 0 / 0 | 0 / 1 | 4 / 6 | 6 / 6 |
| Whole sound call, worst (alone / two effects) | 3,476 / 3,673 | 3,636 / 3,914 | 4,148 / 4,669 | 4,529 / 5,057 |
| Worst whole NMI, horizontal / vertical | 5,448 / 5,450 | 5,656 / 5,610 | 6,327 / 6,282 | 6,723 / 6,680 |
| Worst whole NMI with two effects, horizontal / vertical | 5,692 / 5,648 | 6,097 / 6,051 | 6,847 / 6,802 | **7,252** / 7,204 |
| Frame left after the NMI, least | 24,088 | 23,683 | 22,933 | 22,528 |
| PPU work of the NMI (horizontal / vertical) | 2,003 / 2,010 | 2,021 / 2,028 | 2,003 / 2,010 | 2,021 / 2,028 |
| Hardware stack, worst (padded build) | 20 (26) | 22 (26) | 24 (26) | 24 (26) |
| Split write window, first write, dots (legal 248 to 284) | 259 to 278 | 259 to **288** | 259 to 279 | 259 to **289** |
| Split: frames with a write at or after dot 321, of about 370 per run | 0 | 1, 4, 1, 0 (h, h+fx, v, v+fx) | 0 | 7, 6, 11, 4 |
| Second split, last dot (vertical; must be under 309) | 281 | 282 | 281 | **296** |
| Padded build: frames with the IRQ in the sound call / IRQs inside the update (h, v) | 70 / 67, 80 / 79 | 70 / 68, 79 / 78 | 245 / 177, 233 / 160 | 291 / 213, 281 / 203 |
| Padded build: split correct on every frame (h, v) | yes, yes | yes, **1 frame late** | yes, yes | **16 and 6 frames late** |
| Sound_Engine RAM / zero page / ROM | 177 / 8 / 2,200 | 177 / 8 / 2,305 | 191 / 8 / 2,436 | 191 / 8 / 2,541 |
| Glue ROM (unchanged) | 121 | 121 | 121 | 121 |
| Music data (FamiStudio's size report: header + instruments + song) | 702 (19 + 148 + 535) | 732 (19 + 148 + 561 + 4 sample list) | 633 (19 + 129 + 485) | 722 (19 + 129 + 562 + 12) |
| Music bank used (with signature byte and effect) | 728 | 758 | 659 | 748 |
| DPCM bytes, place | none | 640, `$D0C0`-`$D33F` | none | 3,840, `$D0C0`-`$DFBF` |
| DPCM samples started (address and length registers) | none | `$43:$27` (the kick, 625 bytes) | none | `$43:$4C`, `$57:$27`, `$61:$77` (snare, kick, tom) |
| `$E000` bank used, of 8,186 | 7,206 | 7,311 | 7,442 | **7,547** (639 free) |
| `$C000` bank used: Engine + test code, + DPCM | 3,584 + 696 | 3,584 + 696, + 8 alignment + 640 (3,264 free) | 3,584 + 696 | 3,584 + 696, + 8 + 3,840 (**64 free**) |
| Engine zero page / RAM / reserve | 101 / 428 / 877 | 101 / 428 / 877 | 101 / 442 / 863 | 101 / 442 / 863 |
| Totals (with test segments) zero page / RAM / reserve (limits 136, 1,046, at least 205) | 107 / 475 / 824 | 107 / 475 / 824 | 107 / 489 / 810 | 107 / 489 / 810 |

Mars's DPCM channel has only 7 notes (one kick sample), so its DPCM cost and its split problem are small; Mercury's DPCM channel plays a sample on every row.

#### What happens on the worst ticks
The worst ticks are the starts of patterns: Mercury's 7 patterns are 345.7 frames long, and its six worst ticks are 346, 692, 1,037, 1,383, 1,729 and 2,074. Mars's worst ticks are 352, 704, 2,110 and 2,462 (pattern starts, 351.6 frames each) and 528 and 1,934 (half patterns). On each of them every 2A03 channel reads its stream (the pointer moves on all 4 or 5 channels), and most channels jump to a pattern that FamiStudio stored once and refers to again (the pointer goes back). A row start costs about 810 cycles more than a tick without one on average (Mars 1,804 against 993). At a pattern start each channel also loads its instrument; the 3.2 guide measured about 200 cycles per instrument load. Mercury is more expensive than Mars on every kind of tick; it is the one that uses slide notes and vibrato (code that runs per channel on every tick), and its mean is 1,300 against 1,140. I did not separate the cost of each feature.

DPCM costs: the sample start on a row adds about 380 cycles to the update (Mercury 4,386 against 4,007 on the same tick) and the DMC's reads stall the CPU while a sample plays (about 4 cycles per sample byte; at the rate the songs use, rate 15, one byte every 432 CPU cycles, about 1 percent of the CPU while a sample plays).

Two effects add 197 (no DPCM) and 282 (DPCM) cycles at Mars's worst tick and up to 408 at Mercury's (4,794 against 4,386 at tick 1,729).

#### The split with DPCM
With DPCM the split write window moves late on a few frames, by up to 5 dots for the first write (289 against 284) and past dot 321 for the last write (up to 324), and the second split of the vertical Room moves up to 296. It happens:
* only in the DPCM variants; the same songs without DPCM, the same Rooms and the same padded builds are correct on every frame;
* also on frames where the IRQ does not land in the sound update (Mars runs with `irqs_in_update` 0 fail too), so it is not caused by the sound update;
* more often in Mercury (a sample on every row) than in Mars (7 kicks per loop).
The likely cause: the DMC fetches each sample byte with a DMA that stalls the CPU for up to 4 cycles (12 PPU dots). When a fetch falls inside the IRQ handler's counted wait or between its writes, the writes move by that amount. Without DPCM the first write lands by dot 279, 5 dots (under 2 CPU cycles) before the limit of 284, so one stall of 12 dots is enough to cross it; the check also requires every write of the handler before dot 321. **I did not verify this frame by frame** (no log of the DMC fetch cycles was taken); it is the explanation that fits all the observations. It is also a known NES effect (DMC DMA delays raster-timed code). A related known effect on the NTSC 2A03 that I did **not** test: a DMC fetch during a read of `$4016` can corrupt the controller read (the read must be repeated until two match). The engine's controller read (task 4.1) does one read pass; that would need a check before DPCM is enabled.

### Verdicts

| Decision | What it says | Measured | Verdict |
|---|---|---|---|
| **DR5** (fixed banks) | `$E000` 6,978 of 8,186 (spike); full Engine about 6.3 KB in `$E000` and 6.8 KB in `$C000` by estimate; fallback "drop unused audio features (708 bytes)" | Features add 228 (Mars), 333 (Mars + DPCM), 464 (Mercury), 569 (Mercury + DPCM) bytes to the Sound_Engine in `$E000`: 7,206 to 7,547 of 8,186. DPCM data in `$C000`: 640 or 3,840 bytes | **Holds for the code** (with Mercury's set, 639 bytes of `$E000` are left in the spike; DR5's full-Engine `$E000` estimate grows from about 6.3 to 6.9 KB). **DPCM was not in DR5.** In the spike `$C000` both fit (64 bytes left for Mercury). Against DR5's full-Engine `$C000` estimate (6.8 KB, about 1.4 KB left): Mars's 640 fit with about 750 left; **Mercury's 3,840 are about 2,450 bytes short** (the estimated leftovers of both fixed banks together, about 2.7 KB once Mercury's feature code is in `$E000`, are still about 1,130 bytes short, and the samples are one block, which ld65 cannot split across the two memory areas of the config). |
| **DR6** (RAM) | Sound_Engine 196 with the music features; reserve projection 224 to 278 | 177 (Mars), 191 (Mercury), with or without DPCM; zero page 8 | **Holds**, 5 to 19 bytes under the row. The projection improves by the same: 229 to 283 with Mercury's set, 243 to 297 with Mars's. |
| **DR9** (update budget) | Plan 3,700 for `famistudio_update`; the budget is the frame and the next NMI; worst NMI 5,822 left at least 23,958 | Mars 3,335 / 3,491 (alone), 3,532 / 3,773 (two effects); Mercury 4,007 / 4,386, 4,403 / 4,794. Worst NMI 7,252, frame left 22,528 | **Holds for Mars** (365 and 209 under; with two effects 168 under and 73 over on 1 tick). **Does not hold for Mercury**: 307 and 686 over alone, 703 and 1,094 over with two effects. **The frame budget holds**: 22,528 left, 1,430 less than DR9 states, above the 20,000 test minimum. **The split part of DR9 holds without DPCM and fails with DPCM** (see above). |

### Cost of enabling these features (and DPCM) in the default build
If `engine/src/audio.s` turned on the union of what these two songs need (FAMITRACKER_TEMPO, VOLUME_TRACK, SLIDE_NOTES, VIBRATO, DPCM):
* ROM: +569 bytes in `$E000` (1,972 to 2,541; the bank goes from 6,978 to 7,547 of 8,186). Without DPCM +464.
* RAM: +17 bytes (174 to 191), within the 196 row of `ram-budget.md`. Zero page +0.
* DPCM needs a DPCM segment in `$C000`-`$FFBF` in the real linker config, `FAMISTUDIO_DPCM_OFF` set to its address, and the export of `FAMISTUDIO_DPCM_PTR`. The data itself is the game's (0 to 3,840 bytes for these songs).
* CPU: per tick, the slide and vibrato code runs on every channel even when no note slides (Mercury's mean is 160 cycles above Mars's).
* **It would break the default song.** `FAMISTUDIO_USE_FAMITRACKER_TEMPO` is a mode switch, not an addition: with it on, the engine reads tempo in FamiTracker form, and the hand-written song (`audio_data.s`) and the 3.2 sample are in FamiStudio tempo. The default build would need a FamiTracker-tempo test song. The other features are additions.
* With DPCM on and a song that uses samples, the split check fails on some frames (above) until the split timing is changed.
So enabling them by default is not proposed. R46.12's plan (the Build_Tool sets the defines a game's music needs) stays the right model; these figures are the price per feature.

### Proposals for the user to approve (nothing applied)
1. **DR9:** keep the plan of 3,700 cycles for the update but make it a limit on the music, not only on the engine: "a song whose worst tick, with two effects, exceeds 3,700 cycles is a build warning; over 4,000 an error" (measured per song in the emulator, as this test does). Mercury would be refused, Mars accepted. Alternatively raise the plan to 5,000 cycles (Mercury with two effects: 4,794) and the NMI's planned worst to about 7,300 (frame left 22,500); the main loop then has 22,500 cycles instead of 23,958. Choose one. Add to DR9: "with slide notes and vibrato on, plan about 160 cycles more per tick on average, and at a pattern start with 5 channels about 4,400".
2. **DR9, split timing with DPCM (needs a decision before any game uses DPCM):** either (a) DPCM is not supported while a Scroll_Split is active (the Build_Tool refuses DPCM samples in music for Rooms with a split, R46.12-style), or (b) the split handler is retimed so that its writes keep a margin of one DMC stall (12 dots) on both ends of the window, if the window allows it (it is 36 dots wide, 248 to 284, and the measured jitter without DPCM already uses 20 of them), or (c) the sample is stopped in the frames' split window. (b) is the usual NES answer but needs a hardware check. Until then, keep `FAMISTUDIO_CFG_DPCM_SUPPORT` off in the engine.
3. **DR5 and `ram-budget.md`, a DPCM budget:** "DPCM sample data goes in the fixed bank at `$C000`, after the Engine code, 64-byte aligned (`FAMISTUDIO_DPCM_OFF`). Budget: 1 KB (about 1.4 KB is left by the full-Engine estimate). A game whose DPCM data exceeds the budget is a Config_Error naming the samples and the bytes." With that budget Mars's 640 bytes fit and Mercury's 3,840 do not. Larger sample sets need DPCM bank switching (`FAMISTUDIO_USE_DPCM_BANKSWITCHING` and MMC3 PRG mode 1, which makes `$C000` switchable and fixes `$8000` instead): a design change, not proposed now.
4. **`ram-budget.md`, Sound_Engine section:** add "measured with real music (task 5): FamiTracker tempo and volume track 177 bytes; with slide notes and vibrato 191; DPCM support adds no RAM. ROM: +228, +464, and +105 for DPCM". The 196 row stays.
5. **Controller read with DPCM:** before DPCM is enabled, make the controller read DPCM-safe (read twice, repeat until equal) or show on hardware that it is not needed. Not tested here.
6. **Fixtures:** the derived tracks are bass-and-drums versions. For a measurement with a melody on the 2A03, a plain 2A03 pack would still be useful (option (b) of the second run).

### Tests added and results
* `test_harness/tests/test_audio_real_song.py` (new, emulator, `pytestmark = pytest.mark.emulator` like the 3.2 tests; needs .NET and FamiStudio): 41 tests. Per derived track: the derivation (the stored file is what the strip script makes from the original, the 2A03 channels unchanged, the originals' SHA-256), the converter's refusal with the default configuration (features only, not the chip), the build of the feature-enabled engine copy and its figures within the `ram-budget.md` limits and DR6 (196 + 12), the DPCM placement in `$C000`-`$FFBF` and the bytes there, a full loop (two passes: loop length measured and within 1 percent of the tempo formula, APU written on every tick, the DPCM samples started lie in the DPCM data, `famistudio_update` within the 4,000 test limit of 3.2, with and without two effects), the worst NMI in both Rooms at the song's worst tick (the 3.2 checks: IRQ masking, PPU work inside vblank, frame left at least 20,000, stack, the split window, the second split) and the padded build with the IRQ inside the update.
  **Result: 25 passed, 16 xfailed, 154 s (2 min 34 s)**; the slowest test (fixture set-up) 19 s. The 16 expected failures are the findings above, marked `xfail(strict=True)` with the reason in the test (`KNOWN_FAILURES`): Mercury over the 4,000 limit (2 loop tests and the 4 Room tests of the no-DPCM variant), DPCM split timing (Mars: 3 Room runs and 1 padded run; Mercury with DPCM: 4 Room runs and 2 padded runs). Strict means a run in which one of them passes fails, so the list must change with a fix or with a new limit. **The limits in the test are the current ones; the user decides whether to change DR9 (proposal 1 and 2), and then the list.**
* `build_tool/tests/test_strip_expansion.py` (new, host): 7 tests, 0.2 s.
* `build_tool/tests/test_third_party_fixtures.py` (changed): new test that every derived file is listed as a modified work with its script.
* Runs (all with `pytest -q` and a timeout): `test_audio_real_song.py` 25 passed, 16 xfailed, 154 s; `build_tool/tests/test_audio_convert.py`, `test_third_party_fixtures.py`, `test_strip_expansion.py` 40 passed, 10 s; `test_harness/tests/test_audio_converted_song.py` 9 passed, 22 s. The full suite and `scripts/ci.sh` were not run (user instruction).
* Test-first: the strip script was written before its tests (the derivation needed to exist to measure); the real-song test was written before the measurements and its first runs failed on the test itself (a link error for `FAMISTUDIO_DPCM_PTR`, the loop detection, which first assumed an exact frame period) before it failed on the findings.

### Files changed
* New: `build_tool/nesbuild/strip_expansion.py`; `build_tool/tests/test_strip_expansion.py`; `test_harness/tests/test_audio_real_song.py`; `test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/{mercury-2a03,mercury-2a03-nodpcm,mars-2a03,mars-2a03-nodpcm}.txt`.
* Changed: `build_tool/nesbuild/audio.py` (`AudioConversion.dpcm`, the `.dmc` file when the music has samples; `audio_data_source` puts it in a segment `DPCM` with `.incbin`, so a config without that segment fails to link); `build_tool/nesbuild/spike.py` (`build_spike(..., audio_sfx_export=...)`: the effect from another export; `--bin-include-dir` for the converted audio directory); `build_tool/tests/test_third_party_fixtures.py`; `test_harness/fixtures/audio/third_party/README.md`; `.../sketchylogic-nes-shooter/SOURCE.md`; this file.
* Not changed: `engine/` (all of it), `design.md`, the requirements, `milestones.md`, `ram-budget.md`, `tasks.md`, the `.ftm` files. The default spike ROM and the demo ROM build as before.

### Not verified
* **I cannot hear the music.** Whether the derived tracks sound right, and the judgement "melody mostly gone", come from instrument names and note counts.
* The DMC DMA explanation of the late split writes is inferred, not logged frame by frame. Mesen's DMC DMA timing against real hardware: not checked. The controller-read corruption with DPCM: not tested.
* Everything is Mesen 2.1.1 on macOS arm64; no hardware run (checkpoint 5). FamiStudio and .NET on Linux: not run.
* The full-Engine fixed-bank figures in the DR5 verdict are DR5's estimates plus the measured deltas, not a build.
* The CC0 license is still taken from OpenGameArt's credits file and needs the user's confirmation on the page.
* Scratch files are in `/tmp/rs/` (exports, the JSON report of the last full run `report.json`, debug scripts).

## Second run (survey; kept for the record)

**Still not measured. None of the eight tracks is plain 2A03.** Every `.ftm` of the pack exports with `Expansions="VRC6"` and 8 channels (the five 2A03 channels plus VRC6 Square1, Square2 and Saw). Step 4 said to stop and report in that case, so no feature build, ROM, cycle count or RAM figure was made, and DR5, DR6 and DR9 have no new evidence.
Done in this run: the fixtures moved to `third_party/` (step 1), the converter now refuses expansion chips (step 2), the survey of all eight tracks (step 3, below).

#### Layout (step 1)

```
test_harness/fixtures/audio/spike_sample.txt                      (our own, unchanged)
test_harness/fixtures/audio/third_party/README.md                  (rules and one row per pack)
test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/  SOURCE.md + Boss, IntroJingle, Map, Mars, Mercury, Venus, WarpJingle, WinJingle .ftm
```
The old folder `shooter-music/` held only the `FTMs/` folder and a `.DS_Store`; both were removed after the `mv`. `.gitignore` has `test_harness/fixtures/**/*.zip`.
Two things differ from what the first run's notes said and what the instruction assumed:
* **`SOURCE.md` did not exist** in the old folder (the first run's notes say it was written; it was not found). It is written now, listing all eight files, the pack, the author, the URL and CC0 1.0. The license is still taken from OpenGameArt's collection credits file and **needs the user's confirmation on the page**.
* **`FTM.zip` is not in the repository.** It is at `~/Downloads/FTM.zip`. It was not moved, because that is outside the workspace. To move it: `mv ~/Downloads/FTM.zip test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/` (git-ignored by the new rule).
`test_harness/harness/fixtures.py` lists no audio fixtures, so it needed no change. The old path appears only in this file (updated). `build_tool/tests/test_third_party_fixtures.py` checks that every pack has a `SOURCE.md` naming a license (not NC or ND), lists its `.ftm` files, and has a row in `third_party/README.md`.

#### Expansion refusal (step 2)

`nesbuild.audio.convert_export` now reads `Expansions=` on the Project line of the text export, and also any `FAMISTUDIO_EXP_*` define in the exported header, before the feature comparison. It refuses with R49.18 ("NTSC is supported; PAL timing and expansion audio chips are out of scope", requirements 08, item 18; R46.12 is the feature check and names expansion chips only as an example of a missing feature). The check also applies when `enabled=None`. For Mercury:
```
audio: mercury.txt: track 'New song' uses the VRC6 expansion chip, which an MMC3 board cannot play; only the 2A03 channels are supported (R49.18)
```
With several chips: "uses the VRC6 and N163 expansion chips". Tests (written first, seen failing, now passing) in `build_tool/tests/test_audio_convert.py`: Mercury exact text; refusal before the feature check with and without an engine configuration; several chips named; chips read from a header; a 2A03-only export (the sample, and one with `Expansions="None"`) converts as before.

### Import (step 1)

The pinned FamiStudio 4.5.4 command line reads `.ftm` directly. `-help` lists "FamiTracker 0.4.6 file (*.ftm)" and "FamiTracker 0.4.6 text file (*.txt)" as inputs. The file header says `FamiTracker Module`, version `$0440` (0.4.6).
From the repository root:
```sh
export DOTNET_ROOT=$PWD/tools/dotnet/darwin-arm64
D=tools/dotnet/darwin-arm64/dotnet
L=tools/famistudio/darwin-arm64/FamiStudio.app/Contents/MacOS/FamiStudio.dll
F=test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/Mercury.ftm
$D $L $F famistudio-txt-export /tmp/merc/mercury.txt                       # FamiStudio text export (what the 3.2 converter reads)
$D $L $F famistudio-asm-export /tmp/merc/direct.s -famistudio-asm-format:ca65 -export-songs:0   # direct to engine data, also works
```
Both worked. The `.ftm` is not accepted by `nesbuild.audio.convert_export`, which requires a FamiStudio text export (first line `Project`). The step for a game's pipeline would be the first command, then `convert_export` on the text file.
FamiStudio warned on import: "VRC6 Saw volumes in FamiStudio are not affected by the duty cycle ... Saw Master Volume". Exit code was 0, as in the 3.2 guide.

### Chip check of Mercury (first run): fails

The text export starts `Project Version="4.5.4" TempoMode="FamiTracker" Expansions="VRC6"`. The one song has 8 channels: Square1, Square2, Triangle, Noise, DPCM, VRC6Square1, VRC6Square2, VRC6Saw. Notes per channel (counted in the export):

| Channel | Notes | Pattern instances | Instrument |
|---|---|---|---|
| Square1 | 52 | 7 | Synth |
| Square2 | 36 | 6 | Synth |
| Triangle | 96 | 7 | TriangleBass |
| Noise | 96 | 7 | Bk, Chk, Snare |
| DPCM | 96 | 7 | Plain/DPCM |
| **VRC6Square1** | 71 | 4 | PulseLead |
| **VRC6Square2** | 96 | 7 | Twinkle |
| **VRC6Saw** | 96 | 7 | SawBass |

Four of the ten instruments are VRC6 instruments.

### Feature report (step 2)

From the direct asm export (`direct.s` header) and the 3.2 converter:
* Required flags: `FAMISTUDIO_EXP_VRC6`, `FAMISTUDIO_USE_FAMITRACKER_TEMPO`, `FAMISTUDIO_USE_VOLUME_TRACK`, `FAMISTUDIO_USE_SLIDE_NOTES`, `FAMISTUDIO_USE_VIBRATO`. DPCM is used: 4 samples, 4 mappings, 3,840 bytes in `direct.dmc` (`FAMISTUDIO_CFG_DPCM_SUPPORT`).
* Song: one song ("New song"), 7 pattern slots of 64 rows, loop point 0, FamiTracker tempo mode, tempo 139, speed 5. By my estimate (5 x 150 / 139 = 5.4 frames per row, 448 rows) that is about 2,400 frames, 40 seconds. Not measured.
* 23 pattern definitions over 8 channels, 10 instruments, 4 DPCM samples. Effects in use: vibrato (12 `VibratoSpeed` columns), slide notes, and a volume column. No arpeggio, no release notes.
* Refusal by the 3.2 converter (`convert_export` on the text export, engine configuration unchanged), as expected, naming file, track and features:
```
audio: mercury.txt: track 'New song' needs FAMISTUDIO_EXP_VRC6, FAMISTUDIO_USE_FAMITRACKER_TEMPO, FAMISTUDIO_USE_SLIDE_NOTES, FAMISTUDIO_USE_VIBRATO, FAMISTUDIO_USE_VOLUME_TRACK, FAMISTUDIO_CFG_DPCM_SUPPORT (DPCM samples)
engine/src/audio.s leaves these off. ...
```
Note that this check treats `FAMISTUDIO_EXP_VRC6` as one more missing define. It would be satisfied by setting that define, and the build would then link a VRC6 engine for hardware the cartridge lacks. R46.12 and `ram-budget.md` do not say expansion audio is refused as a class. A converter rule that refuses `FAMISTUDIO_EXP_*` with a message about the MMC3 board would be a better error. That is a proposal, not done.

### Survey of the eight tracks (step 3)

Each `.ftm` was exported with the pinned command line (`famistudio-txt-export`, then `famistudio-asm-export ... -export-songs:0`, same commands as above) and read. All have one song, FamiTracker tempo mode, expansion VRC6 on 8 channels, loop point 0 except Boss (1). Frames are **estimated**, not measured: rows x speed x 150 / tempo (Boss has a 32-row first pattern). DPCM bytes are the size of the `.dmc` that the export writes (only mapped samples). Every file defines 4 DPCM samples; IntroJingle, WarpJingle and WinJingle map none, so their export has no `.dmc`.

| Track | Chip | DPCM samples (mapped / bytes) | USE_* features besides EXP_VRC6 | Tempo | Length (est. frames, s) | Patterns | Instruments | Notes on 2A03 / VRC6 channels |
|---|---|---|---|---|---|---|---|---|
| Boss | VRC6 | 4 / 3,840 | FAMITRACKER_TEMPO, VOLUME_TRACK, SLIDE_NOTES, VIBRATO | 200, speed 5 | 2,040 (34.0 s) | 54 | 9 | 632 / 484 (no triangle) |
| IntroJingle | VRC6 | 0 / 0 | FAMITRACKER_TEMPO, VOLUME_TRACK, VOLUME_SLIDES | 150, speed 2 | 128 (2.1 s) | 1 | 1 | 0 / 44 |
| Map | VRC6 | 4 / 4,608 | FAMITRACKER_TEMPO, VOLUME_TRACK, VOLUME_SLIDES | 140, speed 8 | 2,194 (36.6 s) | 12 | 9 | 248 / 190 |
| Mars | VRC6 | 4 / 640 | FAMITRACKER_TEMPO, VOLUME_TRACK | 137, speed 5 | 2,803 (46.7 s) | 32 | 17 | 411 / 404 |
| Mercury | VRC6 | 4 / 3,840 | FAMITRACKER_TEMPO, VOLUME_TRACK, SLIDE_NOTES, VIBRATO | 139, speed 5 | 2,417 (40.3 s) | 23 | 10 | 376 / 263 |
| Venus | VRC6 | 4 / 1,408 | FAMITRACKER_TEMPO, VOLUME_TRACK | 200, speed 8 | 1,536 (25.6 s) | 19 | 18 | 522 / 176 |
| WarpJingle | VRC6 | 0 / 0 | FAMITRACKER_TEMPO, VOLUME_TRACK | 150, speed 2 | 128 (2.1 s) | 1 | 1 | 0 / 19 |
| WinJingle | VRC6 | 0 / 0 | FAMITRACKER_TEMPO, VOLUME_TRACK, VIBRATO | 165, speed 4 | 258 (4.3 s) | 5 | 6 | 71 / 39 |

Boss, Map, Venus and the three jingles were removed from the repository on 2026-12-03 because no test uses them; the survey figures above stay as a record.

(The "Notes" column counts Note lines of the text export, including stop and release lines; it is only a rough sense of where the music sits.) IntroJingle and WarpJingle have no note at all on a 2A03 channel, so without the VRC6 channels they are silent.

### Step 4: not done

No track is plain 2A03, so the rule "stop and report" applies. A 2A03-only derived file (VRC6 channels deleted) would be a modified third-party work, which the first run left to the user. It would also change the song, so figures from it would describe a song that is not the one in the pack.

#### What would be measured, for the record

If the user supplies or approves a 2A03-only track: Venus or Mars are the closest candidates once the VRC6 channels are removed (they need only FAMITRACKER_TEMPO and VOLUME_TRACK, plus DPCM of 1,408 or 640 bytes; Mars has the fewest sample bytes). From the 3.1 option table in `ram-budget.md` the expected cost of those two features is small, but that is the table's number, not a measurement. `test_harness/tests/test_audio_real_song.py` was **not** written: a test that cannot run a real track would be a copy of the 3.2 test.

#### Proposed changes of the second run (superseded by the third run)

* **DR5, DR6, DR9, `ram-budget.md`:** no change proposed, because there is no new figure. Add one sentence to `ram-budget.md`'s Sound_Engine section: "Music from the third-party pack in `fixtures/audio/third_party/` is VRC6 and is refused by the converter (R49.18); real-song figures need a 2A03-only track."
* **A fixture decision:** pick one of (a) a 2A03-only derived Mercury or Venus, recorded in `SOURCE.md` as modified, (b) another OpenGameArt pack that is plain 2A03 (CC0 or CC-BY, no NC or ND), (c) a short original track written for the project like `spike_sample.txt`. Then steps 4 and the test can run unchanged.
* **Doc:** the developer guide should say that FamiTracker modules must first be exported to the FamiStudio text format, and that a module that uses an expansion chip is refused.

### Not verified

No ROM was built and no cycle, RAM or ROM figure was taken in this run. Song lengths are estimates from tempo, speed and row counts. I did not listen to any track. The CC0 license is not confirmed on the page. Tests run: `build_tool/tests/test_audio_convert.py` and `test_third_party_fixtures.py` (32 passed, 10 s), `test_harness/tests/test_audio_converted_song.py` (9 passed, 21 s). Scratch files are in `/tmp/ts/` (exports and survey script).

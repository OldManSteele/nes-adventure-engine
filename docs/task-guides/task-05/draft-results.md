# DRAFT: results file for the spike gate (not the final file)

How to use: after the hardware run, copy this to `test_harness/hardware/results/<date>-<12 characters of the ROM SHA-256>.md` (create the folder; it holds only `.gitkeep` today), fill in every cell marked FILL, delete this paragraph and the title line above, and commit it with the ROM's sources. Pre-filled cells come from the checklist and the task 5 notes. Check each one before you commit.

# Hardware_Test_Checklist results: spike gate

## Run

| Field | Value |
|---|---|
| Date | FILL (YYYY-MM-DD) |
| Tester | FILL |
| ROM build identifier | FILL (first 12 characters of the SHA-256; the notes expect it to start with `cfdda2f5`) and the commit of the sources (`git rev-parse --short HEAD`) |
| ROM SHA-256 | FILL (`shasum -a 256 build/demo/demo.nes`) |
| Checklist | `test_harness/hardware/checklist.md`, spike gate (items H1 to H9) |

## Hardware used (R49.12)

| Field | Value |
|---|---|
| Hardware used | NES-001 with Everdrive N8 Pro |
| Console model | NES-001 (NTSC front-loader). FILL: serial number or revision if known |
| Video standard and connection | NTSC. FILL: composite, S-Video, RGB or the upscaler used |
| Cartridge | Everdrive N8 Pro |
| Firmware | FILL: Everdrive OS and firmware version, or "not shown" |
| Mapper core version | FILL: version, or "not shown" |
| MMC3 chip revision | FPGA mapper core, no MMC3 chip |
| SD card | FILL: brand and size |
| Other | FILL: second power cycle done (yes or no), controller used, anything unusual |

A pass on an Everdrive N8 Pro shows that the design works on real console timing through that mapper core. It does not show that it works on both real MMC3 chip revisions.

## Emulator pre-check (checklist section 3)

| Emulator | Version | Result | Notes |
|---|---|---|---|
| Mesen (GUI) | 2.1.1 | PASS | H1 to H9 looked good in the user's check on 2026-12-03 (build `build/demo/demo.nes`; confirm the SHA-256 matches the hardware ROM). No per-item notes were recorded. |
| FCEUX | FILL (version or "not run") | FILL | |

An emulator pass is a pre-check. It does not count in the table below.

## Items on the hardware

| Item | What | Result (pass / fail / not run) | Notes, and the name of the video of a failure |
|---|---|---|---|
| H1 | Boots to the demo with picture and music (three power cycles) | FILL | |
| H2 | HUD stripes are still in every mode | FILL | |
| H3 | HUD/Playfield boundary is straight and at the same height every frame | FILL | |
| H4 | No HUD stripe rows inside the Playfield, especially at the wrap point of the vertical Room (video attached) | FILL | FILL: name of the video, for example `H4-vertical-wrap.mp4`, and where it is stored |
| H5 | Streaming: scrolling is smooth, with no wrong or garbage columns or rows (walk and run) | FILL | |
| H6 | Music keeps a steady tempo | FILL | |
| H7 | The sound effect plays on its own channel and the music resumes without restarting | FILL | |
| H8 | Manual control responds | FILL | |
| H9 | Pause and next mode work | FILL | |

## Result

| Field | Value |
|---|---|
| Pass or fail | FILL: pass only if every item above shows pass on the hardware |
| Failed items | FILL: list, with mode, control used and the frame counter from the video, or "none" |
| Videos | FILL: file names and where they are stored |
| Scope of the pass | FPGA mapper core only (Everdrive N8 Pro). Not shown: real MMC3 chip revisions. Not tested: DPCM, real songs (the demo plays the hand-written tune), other video setups |
| Next step | FILL: for a pass, the spike gate may close (task 5). For a fail, the task or bug that follows |

# Hardware_Test_Checklist results: spike gate

Copy this file to `test_harness/hardware/results/<date>-<ROM build identifier>.md` and fill it in (R49.16). The checklist is `test_harness/hardware/checklist.md`; the item numbers below are its item numbers. Write **pass**, **fail** or **not run** in each result cell. A release is final only when the hardware column shows pass for every item (R49.17).

## Run

| Field | Value |
|---|---|
| Date | YYYY-MM-DD |
| Tester | name |
| ROM build identifier | first 12 characters of the ROM SHA-256, and the commit of the sources |
| ROM SHA-256 | `shasum -a 256 build/demo/demo.nes` |
| Checklist | `test_harness/hardware/checklist.md`, spike gate (items H1 to H9) |

## Hardware used (R49.12)

| Field | Value |
|---|---|
| Hardware used | summary, for example "NES-001 with flash cartridge" |
| Console model | for example NES-001 (NTSC front-loader), and its serial number or revision if known |
| Video standard and connection | NTSC; composite, S-Video, RGB or the upscaler used |
| Cartridge | for example "flash cartridge" or the name of the reproduction board |
| Firmware | the flash cartridge OS and firmware version the menu or the update file shows ("not shown" if you cannot find it) |
| Mapper core version | the version of the MMC3 core if the menu shows it ("not shown" if not) |
| MMC3 chip revision | the chip revision where known; "FPGA mapper core, no MMC3 chip" for a flash cartridge |
| SD card | brand and size |
| Other | anything that could matter: second power cycle done, controller used, and so on |

A pass on a flash cartridge shows that the design works on real console timing through that mapper core. It does not show that it works on both real MMC3 chip revisions.

## Save item ROM (H10)
| Field | Value |
|---|---|
| ROM build identifier | first 12 characters of the SHA-256 of `build/checkpoint_world-flow/checkpoint_world-flow.nes`, and the commit of the sources |
| Runs | number of power cycles done in each run (two are required) |

## Emulator pre-check (checklist section 3)

| Emulator | Version | Result | Notes |
|---|---|---|---|
| Mesen (GUI) | 2.1.1 | PASS / FAIL | |
| FCEUX | version or "not run" | PASS / FAIL / not run | |

An emulator pass is a pre-check. It does not count in the table below.

## Items on the hardware

| Item | What | Result (pass / fail / not run) | Notes, and the name of the video of a failure |
|---|---|---|---|
| H1 | Boots to the demo with picture and music (three power cycles) | | |
| H2 | HUD stripes are still in every mode | | |
| H3 | HUD/Playfield boundary is straight and at the same height every frame | | |
| H4 | No HUD stripe rows inside the Playfield, especially at the wrap point of the vertical Room (video attached) | | |
| H5 | Streaming: scrolling is smooth, with no wrong or garbage columns or rows (walk and run) | | |
| H6 | Music keeps a steady tempo | | |
| H7 | The sound effect plays on its own channel and the music resumes without restarting | | |
| H8 | Manual control responds | | |
| H9 | Pause and next mode work | | |
| H10 | Save, power off, power on, CONTINUE (flow ROM; not part of the spike gate) | | |

## Result

| Field | Value |
|---|---|
| Pass or fail | pass only if every item above shows pass on the hardware |
| Failed items | list, with mode and control used, and the frame counter from the video |
| Videos | file names and where they are stored |
| Next step | for a fail: the task or bug that follows; for a pass: the spike gate may close |

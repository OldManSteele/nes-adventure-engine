# Hardware_Test_Checklist: spike gate (Milestone 1)

This is the first Hardware_Test_Checklist of the repository (R49.11). It covers the spike gate: the MMC3 Scroll_Split with a HUD_Band, the Horizontal_Scrolling Room, the Vertical_Scrolling Room with its second split at the wrap point, Streaming and the Sound_Engine (R50.2). The checklist for the vertical slice and the release (title screen, Transition_Scroll, save tests, playthrough, R49.13 to R49.15) is added in later tasks.

A run of this checklist ends with a results file (R49.16): copy `test_harness/hardware/results-template.md` and fill it in (section 6). The gate of task 4.5 is passed only when every item H1 to H9 below shows **pass** on the hardware.

The ROM is the **demo ROM**. It needs no test harness: it starts by itself, plays music, and cycles through three modes. See the guide `docs/engineering-notes/task-04/4.5-hardware-test-kit.md` for how it works.

## 1. Build the ROM and note its identity

From the repository root:

```sh
.venv/bin/python -m nesbuild build-demo --out build/demo
shasum -a 256 build/demo/demo.nes
```

The ROM is written to `build/demo/demo.nes` (73,744 bytes). `build/` is git-ignored, so the file is not in the repository: build it on the machine you use for the test. The build is deterministic: the same sources give the same SHA-256. Write the first 12 characters of that SHA-256 in the results file as the ROM build identifier, with the commit of the sources (`git rev-parse --short HEAD`).

## 2. What the demo shows and the controls

The picture is a HUD_Band at the top (32 scanlines, four rows of 8 scanlines) and the Playfield below it. Tile rows 0 and 1 are rows of red and white stripes (decoration), tile row 2 is **one line of white text** and tile row 3 is a last row of stripes, directly above the Playfield. A display hides part of the top of the picture (the measured display hid about 12 scanlines), so **tile rows 0 and 1 may be hidden or cut off, and that is not a failure**. Everything you must read is in tile row 2, and the stripes you judge are in tile row 3. The text line looks like `2 HORIZ AUTO   CYC03 FRM03069`: the mode number and a short name, the state, the cycles and the frame counter, so a phone video shows which test was on screen. (The hint `A PAUSE` of the older ROM is gone; the controls are in the table below.)

| Mode | Name in the text line | What happens in the timed sweep (state AUTO) |
|---|---|---|
| 1 | `1 SPLIT` | The Playfield scrolls sideways, one pixel a frame, for 5 seconds. The HUD stays still. |
| 2 | `2 HORIZ` | The Camera walks right to the end of the Room (2 pixels a frame, about 11 seconds), runs back (16 pixels a frame, about 1.5 seconds), rests 1 second. |
| 3 | `3 VERT` | The Camera walks down to the end of the Room (1 pixel a frame, about 12 seconds), runs back up (16 pixels a frame, about 1 second), rests 1 second. It passes every distance, 1 to 207 scanlines, to the wrap point. |

Then it starts again at mode 1. One full cycle takes about 32 seconds. The counter `CYC nn` in the text line counts completed cycles, `FRM nnnnn` counts frames since power on (60 a second).

| Button | Effect |
|---|---|
| Select | Next mode. Always returns to the timed sweep, not paused. A switch blanks the screen for a moment (3 frames into the split test, about 11 or 12 frames, a fifth of a second, into a Room) and plays the sound effect. |
| A | In the timed sweep: pause or resume (the HUD says `PAUSED`, music goes on). In manual control: plays the sound effect. |
| A direction | Leaves the timed sweep for manual control of the current Room (the HUD says `MANUAL`). Horizontal Room and split test: Right and Left. Vertical Room: Down and Up. No B: 2 pixels a frame (walk). B held: 16 pixels a frame (run). |
| B alone | In manual control: plays the sound effect. With a direction, B is the run key and plays nothing. |
| Start | Back to the timed sweep (also ends a pause). |

The music (a 4 second loop, four channels) plays from power on, in every mode, while paused, in manual control and across switches. It never restarts by itself.

## 3. Emulators first

Run sections 3.1 and 3.2 before the hardware. They find a bug in minutes that would cost an hour at the console. **An emulator is more forgiving than a console**: it does not model the exact timing of the PPU and the MMC3 IRQ counter, bus conflicts, power-on state or the flash cartridge, and it never fails the way a worn contact or an FPGA mapper core does. An emulator pass is a pre-check. It does not replace the hardware run, and it does not count as a pass of any item below.

### 3.1 Mesen (the GUI)

Mesen 2.1.1 is installed by `nesbuild setup-tools` in `tools/mesen/darwin-arm64/Mesen.app`. From the repository root:

```sh
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/demo/demo.nes
```

(`--doNotSaveSettings` before the ROM path keeps your Mesen settings unchanged.) Go through items H1 to H9 below with the keyboard. In Mesen, Settings, Input shows which keys are the controller buttons. Note the result of each item in the results file under "Mesen". Use the debugger only if an item fails.

### 3.2 FCEUX (if available)

Open `build/demo/demo.nes` in FCEUX (File, Open ROM; mapper 4 is detected from the header) and go through H1 to H9 again. FCEUX is optional: write "not run" in the results file if you do not have it. A difference between Mesen and FCEUX in the Scroll_Split is worth noting, even if both look right.

## 4. The hardware run

Hardware for this gate: an NTSC NES front-loader (NES-001) and a flash cartridge. NTSC is the only supported video standard (R49.18).

1. Format a microSD card as FAT32 (or use the card of the flash cartridge) and install the flash cartridge OS and the current firmware as its manual describes. Write down the OS version that the flash cartridge menu or the update file shows: the results file asks for it.
2. Copy `build/demo/demo.nes` to the SD card. Put it **outside** the cartridge's system folder (for example in the card's root or in a folder `spike`).
3. With the console off, put the card in the flash cartridge and the flash cartridge in the console. Switch the console on. In the flash cartridge menu, select `demo.nes` and start it. The flash cartridge chooses the mapper from the iNES header (mapper 4 = MMC3); the demo needs no other setting. If the menu or the firmware shows the version of the MMC3 mapper core, write it down. If it shows none, write "not shown" in the results file.
4. Use a video connection that does not add its own jitter and say which you used (composite, S-Video, RGB, an upscaler). Some upscalers hide or add a line of flicker at the HUD boundary.
5. Run the demo for at least one full cycle (about 32 seconds), then go through H1 to H9. Run it a second time after a power cycle, because the power-on state of RAM and of the mapper differs between starts.
6. **Record a short phone video** (10 to 30 seconds) of every failure, and of the vertical Room at the wrap point (H4) even if it looks right. The frame counter in the HUD_Band shows the mode and the time in the video. Name the files with the item number, for example `H4-vertical-wrap.mp4`, and mention them in the results file. Keep the video out of the repository (size) and write where it is stored.

**Overscan test ROM.** A second ROM, `build/overscan/overscan.nes` (`.venv/bin/python -m nesbuild build-overscan --out build/overscan`), measures how many pixel rows and columns each display hides. It is run the same way as the demo (step 2 and 3, a copy outside the cartridge's system folder), but it is not part of items H1 to H9. Its checklist is `test_harness/hardware/overscan-checklist.md` and its results template is `test_harness/hardware/overscan-results-template.md`.
**What a pass on the flash cartridge shows.** The flash cartridge's MMC3 is an FPGA mapper core, not a real MMC3 chip. A pass proves that the design works on real console timing through that mapper core. It does **not** prove it works on both real MMC3 chip revisions (the two revisions of the chip differ in how the scanline counter behaves when its latch is 0; the design avoids that case, but only a cartridge with each chip can show it). If a cartridge with a real MMC3 chip is available, run the same checklist on it and record its chip revision. Until then the results file says "FPGA mapper core only".

## 5. The items

The look of each mode is described in section 2. "Every mode" means mode 1, mode 2 and mode 3, in the timed sweep, in manual control and while paused.

### H1 Boots to the demo with picture and music

**Look at:** switch the console on (or reset it). Within about 2 seconds the screen shows the HUD_Band with `1 SPLIT` and `AUTO` in its text line, the Playfield below it, and the music starts. Do this three times with a power cycle between.
**Failure:** a black or grey screen, a screen of one flat colour, garbage Tiles, a picture that appears only after a reset, no music, or a mode that does not appear in the HUD_Band. Any of these on one of three starts is a failure (a start that sometimes fails is the worst kind).

### H2 HUD stripes are still in every mode

**Look at:** the row of red and white stripes in tile row 3 of the HUD_Band (the bottom row of the band, just above the Playfield) while the Playfield scrolls underneath, in all three modes, at walk and at run speed. The text line in tile row 2 must stay put too. The stripes of tile rows 0 and 1 are decoration: your display may hide them, and if it shows them they must be still as well, but hidden or cut-off tile rows 0 and 1 are not a failure.
**Failure:** the stripes shake sideways or up and down, flicker, tear, wobble when the Playfield scrolls fast, or the band shows a jitter that comes and goes (for example when a sound effect starts or at a mode switch). A single one-frame flash at the instant of a mode switch is allowed (the screen is blank for a moment by design); anything while a mode runs is not.

### H3 HUD/Playfield boundary is straight and at the same height every frame

**Look at:** the line where the HUD_Band ends and the Playfield begins (just below the stripe row of tile row 3, 32 scanlines from the top). Watch it for a full sweep of each mode.
**Failure:** the boundary is not a straight horizontal line (a step, a ragged edge, a stripe cut off at its bottom), moves up or down by a scanline from one frame to the next, flickers, or shows a one-pixel line of the wrong colour. A line of the first Playfield row repeated, or a missing line, counts as a failure.

### H4 No HUD stripe rows inside the Playfield, especially at the wrap point of the vertical Room

**Look at:** in mode 3, the whole Playfield while the Camera walks down (it passes the wrap point of the 448-line ring about halfway through and once more on the way back). The wrap point moves up the screen from the bottom to the top as the Camera moves: watch for a band of red and white stripes, a band of the HUD text or a band of blank Tiles appearing inside the Playfield. Record a video of this item even when it looks right (section 4, step 6). Also watch the horizontal Room and the split test for stripes inside the Playfield.
**Failure:** any red and white stripes or HUD text in the Playfield, at any distance from the bottom of the screen, even for one frame. A one-scanline flash at the wrap point counts. (The emulator pass cannot decide this: the design relies on the second IRQ landing in the horizontal blank, which is where an FPGA core and a real chip can differ.)

### H5 Streaming: scrolling is smooth, with no wrong or garbage columns or rows at the screen edge

**Look at:** mode 2 (the Camera moves sideways) and mode 3 (up and down), at walk speed (the first part of the sweep) and at run speed (the way back, or manual with B held). Watch the edge of the screen that the new Tiles come in on: the right edge going right, the left edge going left, the bottom edge going down, the top edge going up. The Room is made of Metatiles of 16 by 16 pixels in a repeating pattern, so a wrong column or row is a break in the pattern.
**Failure:** a column or row of wrong, flickering or garbage Tiles at the edge, a pattern break that stays on the screen after it has scrolled in, a pause or jerk in the scrolling (a frame that moves twice as far as the others, or not at all), wrong colours in a block of 2 by 2 Metatiles (the attribute bytes), or the sound stuttering at the moment a column comes in.

### H6 Music keeps a steady tempo

**Look at:** (listen to) the music over at least one full cycle, including the mode switches and the fast scrolling. The tune is a 4 second loop: a lead melody, a second voice, a bass line and a noise beat (24 hits in the loop). The beat must keep the same spacing the whole time. Compare the start and the end of the cycle.
**Failure:** the beat stutters, drags or rushes during scrolling, at a mode switch or when the sound effect plays; a short silence or a click at a switch; the loop restarts from its beginning at a mode switch or at a pause; or the tempo changes between the start and the end of the cycle.

### H7 The sound effect plays on its own channel and the music resumes without restarting

**Look at:** (listen to) the falling blip at every mode switch (Select), and in manual control on A and on B alone. The blip takes the second voice (pulse 2) for a little under half a second. While it plays the lead, the bass and the beat must go on without a break. When it ends the second voice comes back where the music is, not from the start of the loop.
**Failure:** no effect at a switch or on A or B in manual control; an effect that cuts the whole music; the lead, bass or beat stopping or changing while the effect plays; the music jumping back to the start of the loop after the effect; or a pause, a loud click or a different pitch at the end of the effect.

### H8 Manual control responds

**Look at:** in each Room a small yellow box with a black outline, the **marker**, shows the Player (modes 2 and 3; it is not drawn in mode 1 or while the screen is blank). In each mode press a direction (Right in mode 1 and 2, Down in mode 3). The HUD must change to `MANUAL` within two frames. **The marker moves at once, on the first frame of a direction press**: 2 pixels a frame without B, 16 with B held, standing still when the button is released, and moving the other way with the opposite direction. The **screen** scrolls only when the marker leaves the middle third of the screen (mode 2: X 86 to 170; mode 3: lines 70 to 138 of the Playfield), and not at all when the Camera is at a Room end, where the marker walks on and stops **16 pixels before the Room end** (mode 2: 16 pixels from the left and right ends of the Room; mode 3: its bottom edge 16 pixels above the bottom of the Room). That stop is on purpose: the design rule (R10.23) keeps the Player out of the outer Metatile column at each end and the bottom Metatile row, which is the part of the picture that displays hide, so the marker never stands where a display may cut it off. A scroll that starts a moment after the first presses, or no scroll at the Room end, is the Camera rule, not input lag. In mode 1 the arrows scroll the Playfield directly and there is no marker. Start returns to `AUTO`. A or B alone plays the effect.
**Look at (marker):** the marker shows no flicker, no flashing on and off, no jitter or tearing, and no stray copy of it, in the timed sweep, in manual control, at a pause, and at a switch (it must not show on the blank screen, and the first picture of a Room already has it). It never appears in the HUD_Band (the top four tile rows) and stays whole on the screen at the Room ends, where it stops 16 pixels short of the Room end and the screen edge (the picture is not clamped: the Player's own limits do this).
**Failure:** a press that does nothing or only works on some presses, a marker that does not move on the first frame of a press, a direction that moves the wrong way, a move that continues after the release, a speed that is not the walk speed without B and the run speed with B, a Camera that passes the end of the Room, a marker that walks into the last 16 pixels of a Room end (or the bottom 16 lines of mode 3), a screen that tears when the direction changes, or Start that does not return to `AUTO`. For the marker: a marker that flickers, tears, jumps, lags behind the Playfield by a frame (it seems to slide against the blocks while the screen scrolls), shows in the HUD_Band or the blank screen, or is cut off at a screen edge.

### H9 Pause and next mode work

**Look at:** in the timed sweep press A: the HUD says `PAUSED`, the Camera stops, the frame counter keeps counting, the music goes on. Press A again: it resumes where it stopped. Press Select: the screen goes blank for up to a fifth of a second, the effect plays, and the next mode starts from its beginning in the order 1, 2, 3, 1. Press Select while paused or in manual control: the next mode starts in `AUTO`. After a full cycle (about 32 seconds) without a button the demo goes from mode 3 to mode 1 on its own.
**Failure:** a pause that does not stop the Camera, that stops the music or the frame counter, or that does not resume; a Select that does nothing, skips a mode, shows garbage while the new mode loads (more than a blank screen for about a fifth of a second), a blank screen that stays, or leaves the music silent; or a demo that stops cycling by itself.

### H10 Save, power off, power on, CONTINUE (R49.21)
H10 is not part of the spike gate (H1 to H9 decide that gate). It checks the save of tasks 13A.4 and 13A.5 and uses a different ROM, the **flow ROM**, which has the title menu and the save code. The demo ROM has neither.
**Build:** from the repository root:
```sh
.venv/bin/python -m nesbuild build games/checkpoint_world --flow
shasum -a 256 build/checkpoint_world-flow/checkpoint_world-flow.nes
```
Write the first 12 characters of that SHA-256 in the results file (section "Save item ROM"). Run it in Mesen first as a pre-check (section 3.1), then on the hardware.
**Look at:**
1. Switch the console on with no save in the cartridge's battery RAM. The title shows `PRESS START` and no CONTINUE.
2. Press Start. Walk right from the first Room into the second Room (`hub`, the Checkpoint). Wait 2 seconds.
3. Switch the console off, wait 5 seconds, switch it on. The title shows CONTINUE over NEW GAME, with CONTINUE selected.
4. Press Start on CONTINUE. The Ready_Screen shows `LIVES 3` (the starting lives), then the Player stands at the saved Respawn_Location, in the second Room (`hub`), not in the first Room.
5. Reset the console, select NEW GAME. The question `ERASE SAVED GAME` shows with NO selected. Select NO: the menu comes back and a power cycle still shows CONTINUE.
6. Select NEW GAME, then YES. A new game starts in the first Room. Switch the console off and on: the title shows `PRESS START` and no CONTINUE.
Do the run twice (a second power cycle between), because the power-on state of RAM differs between starts.
**Failure:** CONTINUE missing after step 3, or a title that shows CONTINUE with no save (step 1 or 6); CONTINUE that starts in the first Room, with a wrong number of lives, or with garbage on the screen; a question that selects YES first, or erases the save before YES is chosen; a save that is gone after a power cycle when the answer was NO; a save that survives the answer YES; a hang or a black screen in any step. A save that works in Mesen and fails on the hardware is a failure, because battery RAM and power-off behaviour are not modelled the same way in an emulator.
**Not covered by H10:** the saved Abilities, Item_Ammo and maximum values, and a defeated Boss that stays defeated (R49.21). The flow ROM has no Boss and no Items to collect by hand; H10b runs them on the slice ROM, and the emulator harness tests (`test_dust_save_game.py`) cover the same values.
### H10b Save of the full state on the slice ROM (R49.21)
**Build:** `.venv/bin/python -m nesbuild build games/dust_and_iron --game`, then `shasum -a 256 build/dust_and_iron-game/dust_and_iron-game.nes`; write the first 12 characters in the results file. Run it in Mesen first (section 3.1), then on the hardware.
**Look at:**
1. From a New Game, collect the Canteen in the square (the Ability message shows) and any ammo or upgrade Items on the way, and touch the Checkpoint of the square.
2. Switch the console off, wait 5 seconds, switch it on, choose CONTINUE. The Player stands at the Checkpoint, with the same maximum Health, ammo and weapon, and the Canteen still held (the desert drain does not hurt).
3. Defeat the Bandit Chief in the Boss Room (the Boss Room is reached by Doors from the desert through the mine), collect the reward, then power-cycle and CONTINUE. The Boss does not come back, and the reward does not come back.
**Failure:** any value that differs after CONTINUE, a Boss that returns, a reward that returns, garbage on the screen, a hang.
## 6. Record the result

1. Copy `test_harness/hardware/results-template.md` to `test_harness/hardware/results/<date>-<ROM build identifier>.md` (create the folder) and fill in every field and every item: **pass**, **fail** or **not run**, with a note for each fail and the name of the video.
2. Fill in the results table once for each place you ran it (Mesen, FCEUX, hardware). Only the hardware column decides the gate (R49.16, R49.17: a release is final only when every item shows pass).
3. Commit the file with the sources of the ROM build it refers to. If an item fails, write down the mode, the control that was used, and the frame counter from the video.

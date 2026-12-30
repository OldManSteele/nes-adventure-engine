# Design Part 2: Target Runtime and Video

Part of the NES Adventure Engine design. The overview, key decisions, issues, decision record and coverage matrix are in [../design.md](../design.md). Terms are defined in [../requirements/00-introduction-and-glossary.md](../requirements/00-introduction-and-glossary.md). Requirement references use the form "R23.8".

---

## 3. Target Runtime

### 3.1 MMC3 bank layout (R9.5)

PRG mode 0 is used. The last two 8 KB banks are fixed at `$C000` and `$E000`. Registers R6 and R7 map the windows at `$8000` and `$A000`.

| Window | Contents |
|---|---|
| `$C000-$DFFF` (fixed) | cc65 runtime, Engine API for hooks and Archetypes, generated dispatch and trampolines, Hook_Table, Metatile_Table, fixed tables (`room_dir`, enemy, weapon, area, ability, physics, HUD) |
| `$E000-$FFFF` (fixed) | Reset, NMI and IRQ handlers, bank-switch routines, PPU flush, Sound_Engine code, Collision_System, OAM builder, vectors |
| `$8000` (switchable, "code window") | One of: Player (physics, state machine), Enemy (pools, loops, built-in Enemy_Archetypes), Streaming, Boss, World (Room load, transitions) and UI code banks, or the Game_Project hook bank (custom Archetypes and Game_Hooks) |
| `$A000` (switchable, "data window") | One of: Room data bank (current Room), music bank, text bank, graphics/animation data bank |

**Window rules.**

1. During gameplay `$A000` holds the current Room's bank. Collision and Streaming read the Room map straight from ROM (R10.20).
2. The NMI handler maps the music bank at `$A000`, runs the Sound_Engine, then restores the previous value. Any code that writes `$8000`/`$8001` must be safe against the NMI. The Engine keeps a RAM copy of the `$8000` bank-select value. NMI and IRQ save and restore it, which closes the classic MMC3 race between the select write and the data write.
3. Code in the `$8000` window may call fixed-bank API functions and functions in its own bank only (R28.15). It cannot call into `$A000`-window code, because that window holds data only.
4. The Build_Tool places Room blobs in Room-index order. A Room never spans two banks. The largest Room is under 4 KB (256×13 or 16×240), so any Room fits one 8 KB bank.
5. A fixed `room_dir` table (3 bytes per Room, 768 bytes for 256 Rooms) gives each Room's bank and address.

**Fixed-bank pressure.** The fixed banks hold 16 KB. The Sound_Engine (about 3 to 4 KB with sound effects), the cc65 runtime, the assembly hot paths and the Metatile_Table (1280 bytes) all live there. The spike measured the fixed-bank size and the full Engine placed as above did not fit (about 22.8 KB needed, 16.4 KB available; DR5). The fixed banks therefore hold only the interrupt core, bank switching, Sound_Engine, Collision_System, OAM builder, runtime, Engine API, dispatch and the fixed tables. Every other subsystem is in a code bank and is called through one trampoline per subsystem per frame (about 156 cycles per call).

### 3.2 CPU RAM

The allocation in [ram-budget.md](../ram-budget.md) stands as the baseline. This design adds the following decisions. Sizes are **(planning)**.

| Region | Decision |
|---|---|
| Zero page | `#pragma bss-name("ZEROPAGE")` for input, frame counter, Player position and velocity, State_Byte, scroll and Camera values, Room map pointer, loop temporaries. 120 bytes stay free for assembly. |
| `$0100` stack | 64 bytes of hardware stack reserved. The harness measures peak use (R49.9). |
| `$0200` | OAM_Shadow_Buffer. |
| General RAM | Pools as structure-of-arrays (§4). The cc65 software stack is 128 bytes until measured. |
| Reserve | At least 205 bytes over zero page plus general RAM in the Reference_Game build (R9.26, R48.37). |

The Build_Tool computes the RAM total from the formulas of R6.10 to R6.32. The fixed Engine part comes from the linker map of the previous build step. The Game_Config-sized part is `Max_Active_Enemies × entry_size`, `Boss_Slot`, the placement flag array, and so on. The tool therefore links twice: once with a placeholder size to learn the fixed part, then once for the final ROM.

### 3.3 Frame structure

One iteration of the main loop is one frame. The NMI only moves data and ticks audio. Game logic runs in the main loop after the NMI hands over a "frame ready" flag.

```mermaid
sequenceDiagram
  participant HW as PPU/NMI
  participant N as NMI handler (fixed)
  participant M as Main loop
  participant I as IRQ handler (fixed)
  HW->>N: vblank start
  N->>N: OAM DMA (513 cycles)
  N->>N: flush PPU update buffer (Streaming, HUD, palette)
  N->>N: set HUD scroll, HUD CHR banks, IRQ latch
  N->>N: cli, IRQs masked until here, the split IRQ may now interrupt the sound update (DR9)
  N->>N: Sound_Engine update (bank swap and restore)
  N->>M: frame_ready = 1
  M->>M: input, state dispatch, physics, enemies, boss, spawn
  M->>M: build OAM_Shadow_Buffer, build PPU update buffer
  M->>M: wait for next NMI
  HW->>I: scanline 47 IRQ
  I->>I: write Camera scroll, Area CHR banks, acknowledge
```

Rules:

1. The main loop checks for a lag frame. If logic is still running when the NMI fires, the NMI sets `lag_flag` and skips the buffer flush, the OAM DMA and the PPU register setup (`ppu_ctrl`, `ppu_mask` and scroll are not written, so the previous frame's values stay in the PPU). The NMI still runs the Scroll_Split set-up (`split_nmi`: HUD scroll, HUD CHR pair, IRQ), then the `cli`, then the Sound_Engine update (`audio_nmi`: maps the music bank at $A000, runs `famistudio_update`, restores the bank-select value and the $A000 bank), which also runs on lag frames, and the frame counters. It clears `ppu_last_bytes`, increments `lag_count` (saturating at 255) and does not set `frame_ready`. The harness fails any frame with `lag_flag` set (R9.25).
2. Spawn processing runs after Streaming has been queued for the frame (R29.23). The PPU update buffer is built in a fixed order: Streaming first, then palette, then HUD with whatever bytes remain (R45.13).
3. Vblank has about 2273 CPU cycles. The NMI flush has a budget of 80 units (`PPU_FLUSH_BUDGET`). Each entry costs its data length plus 6 units (`PPU_ENTRY_OVERHEAD`), and one unit is about 18 cycles with a plain copy loop. An entry carries at most 32 data bytes (`PPU_ENTRY_MAX`). The flush writes whole entries in order. An entry that does not fit in the remaining budget is deferred to the next frame and counted in `ppu_deferred`; entries are never split or reordered. This gives about 48 to 64 data bytes per frame. A frame with a Streaming entry spends 40 units on it first (`PPU_STREAM_COST`, DR7), which leaves 40 units for generic entries, about 34 data bytes (at most 32 in one entry). The measured worst NMI is 2010 of 2273 cycles. Unrolling the flush to raise throughput is deferred until a later task (HUD updates, palette fades or the Message_Screen fill) shows it is needed (DR8).

### 3.4 Per-frame CPU budget (R9.24) **(planning)**

NTSC gives about 29,780 CPU cycles per frame.

| Item | Cycles |
|---|---|
| NMI: DMA, PPU flush, register setup | 1,900 |
| Sound_Engine update | 3,700 |
| IRQ handler(s) | 200 |
| Input | 460 |
| Player physics, state and collision | 3,240 |
| Enemy_Pool update (8 entries, avg 700) | 5,500 |
| Projectiles (4 + 8) and hit tests | 1,500 |
| Boss update | 2,000 |
| Spawn processing and Spawn_Queue | 800 |
| OAM build (64 entries, flicker rotation) | 3,500 |
| Streaming build | 1,500 |
| HUD build | 800 |
| Game_Hooks (per-frame) | 1,000 |
| Camera and Doorway/Door triggers | 700 |
| **Subtotal** | **26,800** |
| Reserve (R9.24 asks for at least 10 percent, 2,978) | 2,978 |
| Unassigned | 0 |

The Input row is 460 cycles because the controller read (`pad_read_stable`) reads twice to survive a DMC fault (R22.12): 301 cycles measured on a clean bus, 457 with its banked call. The 260 cycles added to Input are taken from the Player physics row (3,500 to 3,240), whose measured worst case is 3,003 with the banked call; the subtotal, the reserve and the unassigned cycles do not change. The Camera and Doorway/Door triggers row (task 9.1) is 700 cycles, all of it the 700 unassigned cycles, so the subtotal goes from 26,100 to 26,800 and the unassigned cycles from 700 to 0; the reserve stays at 2,978, the 10 percent of R9.24 (26,800 + 2,978 = 29,778). The row covers the Camera follow logic and the tests of the Doorways and Doors of a Room; the build of the Streaming column or row is already in the 1,500 of the Streaming build row. The measured worst cases are in `engine/docs/cpu-budget.md` (section "Camera and Room triggers (task 9.1)"). The measured Camera worst case (506 with no new column, up to 2,324 with a row) and trigger worst case (281 to 1,819) are planning figures that exceed the row in the worst frames. The 8.7 frame has real headroom (17,873 of 23,980), and task 15 re-measures the full frame. Items that go over their row are tracked this way (box drawing, status line, hazard scan), not by taking cycles from the reserve. Task 10.2 measured the combat rows with real Enemies (details in `docs/maintainer-notes/task-10/10.2-tables.md`). The Enemy_Pool is 5 entries, not 8: 5 resting Enemies cost 5,260 cycles (about 957 each; walking 8,673, falling 5,185, flying 2,645), inside the 5,500 row. The projectile row of 1,500 is a planning figure that `combat_frame` exceeds: typical 4,454, 4 detonations 11,218. These rows are tracked as the Camera row is, not taken from the reserve; the combined worst frame of 4 detonations, walking Enemies and the 6,271 NMI is 26,162 of 29,780, so 4 Player projectiles stay. Task 15 measures the full frame (the 8.7 hub frame is 17,873 of 23,980 before combat) and falls back to 3 Player projectiles if it does not fit. The documented budget lives in `engine/docs/cpu-budget.md`. The harness reads the cycle counter per frame and compares against it.

The NMI keeps IRQs masked for its PPU work (OAM DMA, buffer flush, PPU registers, Scroll_Split set-up), which must end inside vblank (measured worst 2,010 of 2,273 cycles). It then executes `cli` and runs the sound update, so the split IRQ, due about 5,870 cycles after the NMI starts, can interrupt the update as it interrupts the main loop. Its latency is the instruction in progress (at most 7 cycles), and the split timing is unchanged. The sound update therefore does not count against the time before the split, only against the frame and the next NMI. With a converted FamiStudio export the update costs up to 3,437 cycles (3,629 with two effects) at a loop tick, because each instrument reload costs about 200 cycles, and the worst NMI is 5,822 cycles, leaving at least 23,958 cycles of the frame (task 3.2). The harness tests `test_irqs_are_masked_for_the_ppu_work_and_unmasked_for_the_sound_update_and_the_split_is_unchanged` and the padded tests in `test_audio.py`, where the IRQ lands in the sound update on every frame, fail if the PPU work runs with IRQs enabled, if the update runs with them masked, or if the split, the bank state or the tick count go wrong. See DR9 in design.md section 12.

### 3.5 Game modes

A `game_mode` State_Byte dispatched by `switch` controls the outer loop.

| Mode | HUD_Band | Notes |
|---|---|---|
| BOOT, TITLE | No | Title music. The title shows the game title and the menu NEW GAME and CONTINUE (R52.2, R52.6); CONTINUE is offered only when a valid Save_Record exists, and NEW GAME over a valid Save_Record asks for a confirmation with NO selected first (R52.6). NEW GAME begins a new game (R51.5). An idle counter of 900 frames starts the STORY mode (R51.3). |
| AREA_INTRO | Yes | Part of a Fade_Transition between Areas: black playfield, the Area name centered, the Area intro jingle for the Area_Intro time (default 180 frames), then fade in with the Area music (R13.6, R13.7). |
| STORY | No | The story's Screen_Pages, each for its seconds, a fade through black between pages (R55.8; nothing scrolls). Title music keeps playing. Any button returns to TITLE (R51.4). |
| NAME_ENTRY | No | Reserved (Removed: name entry was dropped from the project.) The mode value stays so the values after it do not move. |
| READY | No | Ready text, lives and the ready jingle for the ready time, then Direct_Load (R51.6). |
| GAME_OVER | No | Game over text and jingle, then TITLE (R51.10). |
| PLAY | Yes | Physics_Step each frame. |
| TRANSITION_SCROLL, TRANSITION_FADE | Yes | Gameplay input and entity updates stopped (R14.2 to R14.7). Audio and Scroll_Split continue. |
| FROZEN sub-modes | Yes | Ability message, title card (R22.8). Player_State is frozen. |
| PAUSE | Yes | Assumption 1. |
| DEATH | Yes | Death animation and sound, lives minus one, then READY (lives left) or GAME_OVER (R51.10). |

The Ability-acquired message (R39.4) and the Boss title card (R32.7) use a **Message_Popup** (decided in docs/spec-proposals/popup-messages-15a.md). The Room stays visible. The popup box is written into the nametable cells that the Camera shows, using only Tiles 0 to 127 of the HUD bank (font, frame and fill Tiles) and the HUD palette 3. The box is a full-width band of whole Tile rows (one scanline shows one CHR bank across its width) with a border drawn inside it: corner Tiles 120 to 123, one side Tile 124 and one rule Tile 125 (Tiles 126 and 127 are the HUD stripes that `chr.s` writes; Tiles 120 to 127 are all reserved in every game, and the Build_Tool draws 120 to 125), the side Tiles in screen columns 2 and 29 and the text in columns 3 to 28 (26 Tiles), so the border lies inside the Title_Safe_Area; the pixels outside a rounded corner show the black fill Tile 0 (decided in docs/spec-proposals/popup-border-15a.md). For the scanlines of the box a second and a third MMC3 IRQ (chained after the HUD split IRQ) write CHR register R0 to the HUD bank and back to the Area bank, so the Area tilesets carry no font. The HUD stays. The Playfield is not blanked; Area changes (Fade_Transition) still go through black.

---

## 4. Video: nametable layout, HUD split, Streaming, transitions

### 4.1 Nametable layout

The HUD_Band occupies tile rows 0 to 5 (48 pixels). The Playfield occupies tile rows 6 to 29 (24 rows, 12 Metatile rows).

| Room_Type | Mirroring | Layout |
|---|---|---|
| Non_Scrolling | Either (set at load) | Playfield in rows 6-29 of the first nametable. HUD in rows 0-5. |
| Horizontal_Scrolling | Vertical mirroring (R10.18): NT0 left, NT1 right | Playfield rows 6-29 of both nametables form a ring of 32 Metatile columns. HUD rows 0-5 of NT0 only. |
| Vertical_Scrolling | Horizontal mirroring: page A (NT0) over page B (NT2) | Ring of 27 Metatile rows. See §4.3. |

The HUD band is 6 tile rows, so attribute byte row 1 (tile rows 4 to 7) is shared: its two top quadrants (rows 4 and 5) are HUD and always palette 3, and its two bottom quadrants (rows 6 and 7) are Playfield. A quadrant is 16 × 16 pixels, so the HUD and the Playfield keep their own palettes. Each Playfield attribute byte is still recomputed from the Room map (§4.4 item 3); for attribute byte row 1 the recompute keeps the top quadrants at palette 3, so no read-modify-write is added.

### 4.2 Scroll_Split and registers (R45.10 to R45.12)

Each frame:

1. **NMI** sets PPU scroll to (0, 0) in NT0, the HUD base. It writes CHR register R0 to the **HUD bank** (128 background tiles, `$00-$7F`, for font and HUD graphics) and R1 to the Area's second background bank. The HUD uses no tile from R1. It loads the MMC3 IRQ latch with `split_line` (47, so the IRQ fires on scanline 46; the value is re-measured in Mesen, task 30.4), reloads the counter and enables the IRQ. All of this happens once per frame.
2. **IRQ** (fixed bank, assembly) acknowledges with `$E000`. It writes the parts of the scroll that do not change the picture yet (first `$2006` write, Y scroll in `$2005`) and selects R0. After a counted wait it writes, on scanline 47 between dot 257 and dot 321, the X scroll (`$2005`), the second `$2006` write and the Area's R0 bank (`$8001`). The `$2006` second write lands after dot 257 of the split scanline, so the horizontal copy at dot 257 has already happened and the new address holds for the next scanline. The IRQ does not write R1.
3. **Why R0 only.** The first build switched R0 and then R1 in the IRQ. Measured in Mesen, the R1 write landed at dot 339, after the first tile fetch of the next line at dot 321, so the first 8 Playfield pixels came from the wrong bank. Writing R0 only ends at dot 306 at worst. The cost is that the HUD has 128 tiles instead of 256 (decision DR2, task 2.3). If the 128 tiles prove too few, or hardware shows the window does not fit, the fallback is to reserve HUD tiles and palette entries in every Area bank instead of switching banks. That would change R45.12.
4. The latch value that puts the split on the last HUD scanline is found empirically in M1 and then fixed as a constant. The IRQ handler has a budget of roughly 25 CPU cycles between dot 258 and the first tile fetch of the next line. Handler code is cycle-counted and tested in the harness (R45.14) and on hardware (R49.13).

5. **Tile_Animation (R10.27 to R10.31, task 13A.13).** An Area with a `tile_animation` stores F frames (2 to 8 including the tileset's own Tiles 128 to 255) of its second background bank in consecutive 2 KB CHR banks directly after R1. The shadow byte `area_r1` (written to R1 by the NMI) is R0 bank + 2 + 2 x frame, and the Engine steps it every `frame_time` main-loop frames. The tick is in the fixed bank and is called once per main-loop pass from the frame loop (gameplay, Transition_Scroll and Fade_Transition passes alike); it does nothing while the game is paused, and a Message_Screen holds it. A Room load into another Area sets frame 0 and reloads the timer. Only R1 changes, so the IRQ window, the HUD bank, the nametables and the PPU queue are untouched. The table `area_chr_table` has 4 bytes per Area: R0 bank, sprite window base, frame count (1 = none) and `frame_time` (0 = none).

**HUD palette.** The four background palettes are global. HUD "own palettes" (R45.12) is implemented by reserving **background palette 3** for the HUD in every Area. Fade_Transition never touches it. The Area palette set therefore supplies palettes 0 to 2. See §11, item 6.

### 4.3 Vertical rooms: the wrap problem and the second split (D8)

Horizontal mirroring gives a 60-row ring (page A rows 0-29, page B rows 0-29). Rows 0-5 of page A hold the HUD. The Playfield window is 24 rows, so as the Camera moves it passes over page A rows 0-5 when the ring wraps from page B row 29 to page A row 0.

Design: the content ring skips the HUD rows. Content ring = page A rows 6-29 followed by page B rows 0-29 = 54 tile rows = **27 Metatile slots** (0 to 11 in page A, 12 to 26 in page B). A Room row `r` lives in slot `(r + ring_origin) mod 27`.

When the window of 12 slots straddles the point where slot 26 is followed by slot 0, the PPU would show page A rows 0-5 (the HUD) instead of slot 0. To prevent it:

1. For a distance d of 2 to 191 scanlines to the wrap point, the IRQ handler, after the first split, **reloads the IRQ counter** (latch d − 1) and leaves the IRQ enabled. The second IRQ fires on scanline 46 + d.
2. The second IRQ writes `$2006` to point at page A row 6 (slot 0), so slot 0 follows slot 26 without a seam.
3. For d = 1 the wrap is one scanline after the first split, too close for a second IRQ. The first IRQ handler waits one scanline and makes the second write itself. A latch of 0 is avoided because MMC3 revisions behave differently with it.
4. When the window does not straddle the wrap, the handler disables the IRQ after the first split.

A fixed delay for every distance is not used: it would cost up to about 23,000 of the 29,780 cycles of a frame. This is decision DR1 (§12 of design.md).

Cost, measured in task 2.5 (Mesen 2.1.1): about 145 cycles per straddling frame (second handler 132 cycles, about 145 with interrupt entry and `rti`), and about 100 more cycles at d = 1. The second write starts at dots 265 to 279 and its window ends by dot 297, against a legal start band of about 244 to 303 measured by picture, which leaves 21 dots of margin early and 24 late. The second split moves from frame to frame by design, so R45.11 ("same scanline every frame") applies to the first split only. See §11, item 1 for the requirement change this needs.

Attribute pairing in this ring follows the **physical** slot, not the Room row parity. Slot 0 (page A rows 6 and 7, the bottom quadrants of attribute byte row 1) pairs with nothing; slots 1-10 pair as (1,2), (3,4) and so on; slot 11 (rows 28 and 29) pairs with nothing. Slots 12-25 pair as (12,13), (14,15) and so on, and slot 26 pairs with nothing. The partner-row function is generated into a 27-byte ROM table.

**Fallback if the spike fails:** an MMC3 board with four-screen VRAM (extra 2 KB on the cartridge) removes the problem. It changes the hardware target in R9.5, so it needs a requirements decision.

### 4.4 Streaming (R10.19, R9.18)

Streaming is a pure function of the Camera position and the Room map in ROM. It keeps no shadow of the nametable.

1. When the Camera crosses a 16-pixel boundary on the Scroll_Axis, the main loop queues one Metatile column (Horizontal) or row (Vertical). Camera speed on the Scroll_Axis is clamped to 16 pixels per frame, which guarantees at most one queue entry per frame. The Player moves at most 16 pixels per frame (R17.6).
2. A column entry is written as two vertical runs using PPU increment-32 mode: 2 tile columns × 24 tiles. If the run crosses the NT0/NT1 boundary, the builder emits two segments.
3. Each Attribute_Table byte is **recomputed from the Room map** for the 2×2 Metatile group, so no read-modify-write is needed. Writing the byte early only touches the neighbor column that is not yet visible, so the result is the same as a later write.
4. Cost per column (planning): 48 tile bytes plus 7 attribute bytes, about 700 cycles. A row costs about 800.
5. Streaming runs ahead of the visible edge by one Metatile.
6. The stream entry uses its own buffer, `stream_buf`, separate from the generic PPU update queue (decision DR7). The generic entry format holds short runs written with increment 1. It cannot hold the two increment-32 runs of 26 tiles that a column needs. The stream entry still counts as the one queue entry of the frame (item 1), and the NMI writes it first (§3.3, rule 2).
7. Budget sharing. In a frame that carries a stream entry, the generic queue is limited to 40 of its 80 budget units. Measured in task 2.4: `stream_flush` takes 701 cycles, and the worst NMI (one column plus a full generic buffer) takes 1970 of the 2273 vblank cycles.
8. Size of `stream_buf`. The buffer must hold the larger of a column entry and a row entry. A column entry is 57 bytes: 2 address bytes, 48 tile bytes, 7 attribute bytes. A row entry (task 2.5, Vertical_Scrolling) is 74 bytes: 2 address bytes, 2 tile rows × 32 tiles = 64 tile bytes, and 8 attribute bytes (one attribute row across the 32-tile width, recomputed from the map as in item 3, using the physical slot pairing of §4.3). The buffer is therefore sized to 74 bytes when task 2.5 adds rows, 13 more than the 61 bytes of task 2.4.

### 4.5 Transition_Scroll (R12)

The state is a 16-bit pixel counter, a direction, a speed and the exit and entry positions. All of it is statically allocated (R14.22).

1. Before frame 1, the mirroring and nametable base are set to match the Transition_Axis (R12.12, R12.13). For a Non_Scrolling start, mirroring is switched in the same vblank as the base nametable select and scroll values, so the picture does not change.
2. Each frame: advance the scroll by `Transition_Speed`, stream a column or row of the destination Room each time a 16-pixel boundary is crossed (R12.11), and move the Player sprite linearly along the Transition_Axis only. The sprite position on that axis is `exit + (entry − exit) × n / N`, computed with an incremental Bresenham step so it is exact on the last frame; the other coordinate stays at the exit value clamped into the destination Doorway span, and the Player's velocity and state are kept (R12.10, R12.17, R14.23).
3. The outgoing Room's Enemy and projectile sprites are drawn at their world positions minus the scroll, so they scroll out (R12.7). They are not updated.
4. The Playfield scrolls. The HUD split runs unchanged.
5. At the end, the Camera is set to the destination bound (R12.16). The Engine fires the Room enter hook, spawns Enemies and starts new Area music if the Area changed (R14.12 to R14.14).

For a vertical Transition_Scroll the ring origin of the destination Room is chosen so that its first row follows the last row of the outgoing Room. `ring_origin` is stored in the Room runtime state.
Known limit: a Transition_Scroll out of a Non_Scrolling Room that spans two nametables along the other axis is refused, and the Engine falls back to a Fade_Transition for that Doorway.

### 4.6 Fade_Transition (R13)

1. **Fade out.** Background palettes 0 to 2 and all sprite palettes step toward black by lowering the NES color luma in 4 steps. The step length is `fade_frames / 4`. Palette 3 (HUD) is untouched.
2. **Load while black.** Rendering stays on so the HUD stays visible. The Playfield is already black, so the destination nametable is written during the black frames at a rate of one Metatile column or row per frame (about 800 cycles of PPU writes): 17 frames at most (a Horizontal_Scrolling Room 17, a one-screen Room 16, a Vertical_Scrolling Room 14). The Engine sets mirroring, Area CHR banks, Camera and the Player position here (R13.3).
3. **Fade in** with the destination palettes.

Total length is `2 × fade_frames + 17` load frames at most. R14.9 requires this to fit in the maximum Room_Transition duration. The Build_Tool therefore adds a check that `2 × fade_frames + 17 ≤ max_transition_frames`, with the default values giving 49 of 64 frames. See §11, item 8.
The backdrop colour at `$3F00` is shared with the HUD_Band, so it fades to black with the Playfield: during a Fade_Transition the HUD's colour 0 background is black, while the entries of HUD palette 3 stay unchanged. HUD Tiles use no colour 0 (R45.28), so the HUD_Band stays unchanged during a fade.

### 4.7 Direct_Load (R14.18 to R14.21)

Direct_Load turns rendering off, writes the whole Playfield in one pass, sets mirroring, scroll, CHR and palettes, places the Player standing with zero velocity, then turns rendering on. The HUD rows are rewritten in the same pass. This is allowed to show a blank screen for a few frames.

**Configured screens (R55).** The title screen, the story, the Ready_Screen, the Game Over screen, the ending and the Credits_Pages are drawn while rendering is off, as the title and the Ready_Screen are drawn now: no IRQ, no Scroll_Split and no HUD_Band on these screens. A Screen_Picture is one nametable (960 cells), its Attribute_Table (64 bytes) and its CHR in the background pattern table ($0000, R0 and R1, two 2 KB banks), with the font Tiles of the game in the same 4 KB; the Build_Tool merges identical Tiles. A Screen_Page change is a fade to black over the Fade_Transition duration, the draw of the next page with rendering off, and a fade in. Decided in docs/spec-proposals/configured-game-flow.md.

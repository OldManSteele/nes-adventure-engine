# DRAFT: design.md wording for after the hardware run (proposals, nothing applied)

These are proposals for the user to approve. Use them only for the items that show **pass** in the filled-in results file. Replace `<results file>` with its path (`test_harness/hardware/results/<date>-<id>.md`) and `<date>` with the run date. If an item fails, do not use the text for the decisions that depend on it; see "If an item fails".

## Section 12 decision table (design.md lines 85, 86, 91, 94): the Outcome cell

The cells now end with "Confirm on hardware at checkpoint 5." Replace that sentence as follows.

| Row | Depends on | Proposed replacement |
|---|---|---|
| DR1 | H2, H3, H4 (video of the wrap point) | `Confirmed on hardware <date> (NES-001, Everdrive N8 Pro, FPGA mapper core; <results file>). Real MMC3 chip revisions not tested.` |
| DR2 | H2, H3 | `Confirmed on hardware <date> (<results file>): the HUD stays still in every mode. FPGA mapper core only.` |
| DR7 | H5 | `Confirmed on hardware <date> (<results file>): no wrong columns or rows at walk and run speed in either Room.` |
| DR9 | H2, H3, H6, H7 | `Confirmed on hardware <date> (<results file>) for the hand-written song and one sound effect: the split is stable and the tempo is steady. Real songs were measured in the emulator only.` |

The DR9 sentence matters: the hardware pass covers the hand-written tune of the demo. The 3,700-cycle limit and the Mercury and Mars figures stay emulator results.

## Section 11 item 1 (design.md line 58)

Line 58 says: "Item 1 stays open until the hardware run of Milestone 1." Proposed replacement: "Item 1 was closed by the hardware run of <date> (<results file>)."
The row of item 1 in the section 11 table (design.md line 62) reads:
`| 1 | HUD and vertical scrolling cannot share a 2 KB nametable ring. | R45.11 limits the fixed scanline to the first split. R45.17 adds the second scroll write. | Open until M1 proves it on hardware. Fallback is four-screen VRAM. |`
Proposed Status cell: `Resolved: proved on hardware <date> (<results file>; FPGA mapper core only).` The Issue and Resolution cells stay. If H2 to H4 do not all pass, leave the row open and add the failure to the Status cell.

## Task 5 bullet (tasks.md, orchestrator only)

The bullet "Fill in decisions DR1, DR2, DR5 and DR6 in design.md section 12" is covered by the above plus the DR5 and DR6 text that already exists. DR7 and DR9 are not in the bullet's list but carry the same "Confirm on hardware" sentence, so they are in the table above.

## If an item fails

* H2, H3 or H4 fails: DR1 and DR2 stay unconfirmed. Fallbacks: DR1, a four-screen VRAM board; DR2, reserve 64 HUD tiles and background palette 3 in every Area bank.
* H5 fails: DR7 stays unconfirmed. Fallback: add an increment-32 entry type to the generic queue.
* H6 or H7 fails: DR9 stays unconfirmed. Fallback: run the sound update in the main loop with catch-up ticks.
Record the failure in the results file first, then decide with the user.

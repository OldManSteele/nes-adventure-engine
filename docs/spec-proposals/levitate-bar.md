# A Levitate charge with a HUD bar, and fine-grained Health and Mana bars
Status: PROPOSED, waiting for the user's approval of the spec text below. Nothing in `.kiro/specs` has been edited.
The user's order (2026-12): Levitate gets a charge that shows as a bar on the HUD (2 seconds by default, set by the game); letting go of A ends it; the charge refills only on the ground, at the same rate it drains; Health and Mana go back to fine-grained bars with partial fill (no hearts and gems), accurate.
The user's answers: (1) re-pressing A in the air resumes the hover with the charge left, this is a key platforming device; (2) the refill is partial; (3) a hover starts only in the air and needs any charge above 0; (4) an empty charge drops the Player at once; (5) the Levitate bar is made to fit, the Health and Mana bars are tile-based with partial fill and accurate; (6) the duration is a Game_Config value.
## What changes, in one table
| Quantity | Now (R57, R45) | Proposed |
|---|---|---|
| Hover budget | `frames` of one hover, once per airtime | a charge of `frames` (default 120 = 2 seconds at 60 Hz); drains 1 per hovering frame, refills 1 per frame on the ground |
| Hover starts | second air press, only after the extra jumps, once per airtime | a fresh A press in the air, after the extra jumps, with charge above 0; as many times as the charge allows |
| Hover ends | release, count 0, landing, hit, Room_Transition | release, charge 0, landing, hit, Room_Transition (the charge is kept, not reset) |
| Refill | none (the hover is re-armed by landing) | +1 per frame while the Player stands on ground (state GROUNDED), up to `frames`; none in the air, on ladders or while hovering |
| Health bar | `segment_size` Health per segment; a heart per segment | `partial_fill`: width Tiles, 8 pixels of fill per Tile, `ceil(value * width * 8 / max)` pixels lit |
| Mana bar | same, a gem per segment | same as the Health bar |
| Levitate bar | none | HUD element `levitate_bar`, same fill rule as the Mana bar, in row 5 of the band |
## Decisions (the user's answers, then my recommendations for what was left open)
- **D1. Charge, not a timer.** Drain and refill are 1 per frame, so "2 seconds to refill 2 seconds" holds exactly. The charge is one RAM byte (replaces `ph_lev_t`; `ph_lev_used` goes away because landing no longer re-arms anything).
- **D2. Fresh press.** The A press that makes a jump does not start a hover; a new press in the air does (as now). Holding A from the jump never hovers by itself.
- **D3. Hit, Room_Transition and Continue.** A hit or Room_Transition ends the hover and keeps the charge. A new game, a Continue and a respawn start with a full charge. (Recommended; the user did not say.)
- **D4. `frames` is optional.** It stays 1 to 255 and defaults to 120 when the Ability omits it. The Physics_Report prints it in frames and seconds. No `seconds` key (one way to say it; `levitate_world` already uses `frames: 90`). 255 frames is 4.25 seconds, the ceiling of one byte.
- **D5. Fill rule.** The fill is rounded up, so a value above 0 always shows at least 1 pixel; it is limited to one pixel short of full unless the value equals the maximum, so a full bar shows only at the maximum (added in 31.4: Mana 254 of 255 would otherwise round up to full). Health (max 20, 10 Tiles = 80 pixels) is exact at 4 pixels per point. Mana (max 255) is exact to within 1 pixel (3.19 points per pixel). The Levitate bar (120 frames over 80 pixels) is 1.5 frames per pixel.
- **D6. The bar length is fixed per game** (the element's `width`, the Mage uses 10 Tiles) and does not grow with `raise_max_mana`; the fill is relative to the current maximum. (Recommended; a growing bar needs a second layout.)
- **D7. Always drawn.** A game that declares `levitate_bar` shows it all the time. It is not hidden until the Ability is found (the Mage starts with it). (Recommended: hiding needs a per-element rule that no other element has.)
- **D8. No change for other games.** `partial_fill` is optional and off by default, so every ROM that does not set it keeps its bytes. The Mage `--game` and `levitate_world` pins move on purpose; I will say so in the report.
- **D9. Tile budget (to be checked in the plan).** A partial-fill bar needs 9 Tiles (0 to 8 pixels of fill). The HUD bank has 16 free Tiles, plus the 4 that the hearts and gems free. The Health bar takes 9, the Mana bar and the Levitate bar share one set of 9 (the same look; the position and a small icon tell them apart): 18 plus 1 icon is 19 of 20. If the plan finds it does not fit, I will report it as a decision before building anything.
## Requirements and design text (old to new)
| File and item | Old | New |
|---|---|---|
| R57.1 | an Ability effect `levitate` with `frames` (1 to 255) | an Ability effect `levitate` with an optional `frames` (1 to 255, default 120), the size of the Levitate_Charge |
| R57.2 | start the hover while airborne, extra jumps spent, a new jump press that stays held | start the hover while airborne, extra jumps spent, the Levitate_Charge above 0, and a new jump press that stays held |
| R57.3 | count down `frames` | drain the Levitate_Charge by 1 per frame |
| R57.4 | end on release, count 0, landing, hit, Room_Transition; at most once per airtime | end on release, charge 0, landing, hit or Room_Transition, keeping the charge; the hover MAY start again in the same airtime while the charge is above 0 |
| R57.7 | the hover lasts at most `frames` frames in one airtime | the frames of hover since the last frame on ground never exceed `frames`; the charge is never above `frames` nor below 0 (invariant properties) |
| R57 new 8 | none | WHILE the Player stands on ground, THE Engine SHALL refill the Levitate_Charge by 1 per frame up to `frames`; it SHALL NOT refill in the air, on a ladder or while hovering |
| R57 new 9 | none | A new game, a Continue and a respawn SHALL start with a full Levitate_Charge |
| R57 new 10 | none | WHEN the HUD has the element `levitate_bar`, THE HUD SHALL draw the charge as a bar (R45 fill rule), redrawn only when the value changes |
| R45 (Health bar, item 3) and R56.7 (Mana bar) | `segment_size` Health or Mana per segment | with `partial_fill: true`: `width` Tiles of 8 pixels, `ceil(value * width * 8 / max)` pixels lit, left to right; without it, as before |
| glossary | none | Levitate_Charge: the hover time that is left, in frames |
| design 5.23 | the hover state, `ph_lev_t`, `ph_lev_used` | the charge byte, the drain in the hover branch, the refill in the GROUNDED branch, the fill rule and the Tile sets in design 6 (HUD) |
## Tasks (proposed, as task 31 after 30.9)
| Task | What |
|---|---|
| 31.1 | Spec text of this proposal (after approval), tasks.md and the task README |
| 31.2 | Build_Tool: `frames` optional, `partial_fill` and `levitate_bar` in the HUD schema, the Physics_Report line, tests |
| 31.3 | Engine: the charge in `physics.s` (drain, refill, resume, reset), the Harness tests with scripted input and the property tests |
| 31.4 | Engine: the HUD fill rule for three bars, the Tile sets, tests |
| 31.5 | Mage and `levitate_world`: the art (`make_hud.py`), `hud.yaml`, the pins, screenshots with `screenshot_mage.py`, the Mesen command |
| 31.6 | Group check (the pins of every other ROM stay equal; the cost of `physics_step` and of the HUD redraw is recorded) |
Long tests for the user's full run: none new beyond the standing list; the physics change touches `physics_step`, so the two 50-sequence Room tests and the two soaks must run once after 31.3.

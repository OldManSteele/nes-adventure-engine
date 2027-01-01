# Moving platforms (R65)
Status: approved by the user 2026-12 ("any questions, go with your recommendations"). Applied: Requirement 65 in `requirements/09-mage-game-features.md`, R1.20 amended, design 5.28.
## The request
Metatiles that float up and down or left and right, stop for a brief moment, then move the other way in a loop, with a configurable speed and stop time.
## Decisions
| # | Decision | Why |
|---|---|---|
| D1 | A platform is an Enemy of a new Archetype `Platform`, drawn by its Sprite_Definition, not a moving background Metatile | Background Metatiles can only move by rewriting the nametable in 8 or 16 pixel steps; Sprites move by the pixel and reuse the Enemy_Pool, spawn and drawing |
| D2 | Parameters `direction` (right, left, down, up), `distance` (8 to 240 pixels), `pause` (0 to 255 frames at each end); the speed is the Enemy's `speed` (1/16 pixel per frame) | Matches the request; one move per Platform keeps the Archetype_State small |
| D3 | Solid from above only, like the `platform` Metatile | No side pushes and no crushing; the Player jumps up through it |
| D4 | The Platform carries a GROUNDED Player standing on its top, by the same whole pixels; a carry on x stops at a solid column | Keeps the rider on it without new physics; no carry into walls |
| D5 | Invulnerable, no Hit_Reaction, no contact damage (Config_Error when set), not frozen or stunned | It is scenery |
| D6 | Config_Error when the path leaves the Room or covers a solid Metatile | A rider could be carried into a wall or the floor |
| D7 | Code in a new code bank 11 of the `--game` ROM, only with `-D PLATFORM`; `freeze_a.s` moves there too; no new RAM | Banks 0, 4, 7 and the fixed bank had no room; other ROMs keep their bytes |
| D8 | In the mage game the Sprite_Definitions were renamed and `spark` removed (the tomes and the lightning use `arcane`) so the 4 OAM cache slots stay apart | With 12 definitions a Sprite drawn every frame shared the mage's slot and the game lagged |

# Proposals for tasks 13A and 13B (camera, aim, default weapon, saves, content catalog)
Status: PROPOSED. The user's answers of this session: saves "fine" as recommended; Camera lock "yes"; no diagonal shooting, "up with left or right fires up, if up is pressed the shot goes up"; default weapon and range upgrade "fine"; the two tasks "ok"; the catalog (abilities, flags, weapons, options) is gone over with the user next. No requirement or design file is edited yet. Each change below is the exact wording to apply once the user approves it; the first sub-task that needs a change applies it and says so.
## 1. Camera locked on the Player (13A.1)
- **R2.13 now:** "... keep the Player within the central third of the screen width."
  **Proposed:** "WHILE a Horizontal_Scrolling Room is active, THE Camera SHALL change only its horizontal position and keep the Player_Position centre at the horizontal centre of the screen (pixel 128), except where the Camera is clamped by criterion 15 or 16."
- **R2.14 now:** the central third of the Playfield height.
  **Proposed:** "WHILE a Vertical_Scrolling Room is active, THE Camera SHALL change only its vertical position and keep the vertical centre of the standing Player_Hitbox (the Player_Position, not the smaller hitbox of a roll) at the vertical centre of the 208-scanline Playfield (the visible area below the HUD_Band), except where the Camera is clamped by criterion 15 or 16."
- Criteria 15 to 17 (clamp at the bounds, the Player moves on to the Room edge) and the Camera initialisation of R14.17 stay. After a Room_Transition or Direct_Load the Camera is set so the Player is centred where the bounds allow.
- Effects: the Camera follows the Player every frame with no dead zone, so the scroll speed equals the Player speed and Streaming needs one column or row per 16 pixels as before; the 50-sequence Room tests and the scroll tests change their expected Camera values.
## 2. Aim without diagonals (13A.2)
- **R4.8 now:** eight Aim_Directions (up-forward, down-forward ...).
  **Proposed:** "WHEN the attack button is pressed with a ranged Weapon equipped, THE Engine SHALL choose the Aim_Direction from the directional input held on that frame: up held (alone or with left or right), up; otherwise forward in the facing direction (the facing direction first updated to the held horizontal side). THE Engine SHALL provide no diagonal Aim_Direction and no Aim_Direction straight down."
- **R4.21:** the invariant stays true (no downward component) and becomes trivial for the Player; it still covers Enemy aimed shots, which keep their own aim (Turret `aimed`) and shot patterns with a fan angle.
- Effects: the Build_Tool precomputes two Player aim vectors instead of five; the `down-forward` and `up-forward` rows are removed from the velocity tables.
## 3. Default Main_Weapon: ranged, short range (13A.3) - SUPERSEDED
Superseded by `catalog-13b.md` ("Melee and the whip"): the Player starts with a whip, the lasso is its upgrade, guns are maximum-range ammo upgrades only, and there is no `range_upgrade` Item or short-range rule. The text below is kept for the record.
- **R4.22 now:** the Main_Weapon requires no Ability and is slow compared with other Weapons of its Weapon_Kind.
  **Proposed:** "THE Player SHALL start with the Main_Weapon equipped ...; the Main_Weapon SHALL be a ranged Weapon with a short range (its projectile lifetime times its speed is at most 48 pixels in the Reference_Game), SHALL require no Ability and SHALL be slow compared with the Game_Project's other Weapons of the same Weapon_Kind."
  Range is lifetime x speed of the projectile (R4.24), so no new engine mechanism is needed for the short range.
- **New criterion (range upgrade):** "WHERE a Game_Project defines an Item with the effect `range_upgrade`, WHEN the Player collects it, THE Engine SHALL set its Flag and from then on multiply the lifetime of every Main_Weapon projectile by the `range_factor` of the Item (2 to 4, default 2); the upgrade is permanent, kept by a Checkpoint respawn, a Continue and a save, and the HUD needs no icon." The Item effect list of the Items schema gets `range_upgrade`; the flag is one bit of the Flag_Bitfield.
- Effects: the Reference_Game and the fixtures name a short-range Main_Weapon; the `--arena` and weapon tests that rely on the long default range change their expectation.
## 4. Save and load (13A.4 to 13A.6)
The earlier removal (feature-removals.md items 8 and 9) is reversed for saves only; Save_Points (save rooms) stay removed. New requirement, number to be fixed when applied (Requirement 52, Saves):
1. THE iNES header SHALL set the battery bit and ask for 8 KB of PRG-RAM at $6000 to $7FFF. Only the Save_Record is stored there.
2. THE Engine SHALL keep one Save_Slot with two alternating Save_Records, each with a Sequence_Counter and a checksum; on load the newer valid record wins; a record with a wrong checksum is ignored; with neither valid the title offers only NEW GAME.
3. The Save_Record SHALL hold: the Flag_Bitfield, the Ability_Mask, the Item_Ammo, the maximum values, lives and the active Respawn_Location (Room, x, y). It SHALL NOT hold the Player's position inside a Room, Enemies, projectiles or Temporary_Weapon.
4. THE Engine SHALL write a Save_Record when a Checkpoint is recorded (an Area change) and when a Boss is defeated, never during an NMI, and in at most one frame of added time per write measured in the harness.
5. The title screen SHALL offer NEW GAME and CONTINUE, CONTINUE first when a valid record exists. CONTINUE does the Direct_Load of the saved Respawn_Location with full Health, no Area_Intro, as the Game Over CONTINUE does (R51.19 to R51.22). NEW GAME with a valid record asks for a confirmation before it erases the record.
6. The Game Over CONTINUE of R51.19 stays as it is (from RAM, no write).
7. A power loss during a write SHALL leave the older valid record usable (power-loss test with the harness cutting the write at every byte).
8. THE hardware checklist SHALL have an item for the flash cartridge: save, power off, power on, CONTINUE. (The flash cartridge's MMC3 is an FPGA core; the user tests it.)
Affected existing text: R1 criterion 5 (no battery bit and no PRG-RAM) and the ROM header tests; the Engine's RAM and the `$6000` window rule; R51.1 (title) and R51.5 (START).
## 5. Content catalog (13B)
No requirement text is proposed here. 13B is a design session with the user. Its output is `docs/spec-proposals/catalog-13b.md` (the final lists of Enemy Archetypes, Boss Archetypes, weapon types, item types, Abilities, flags and options, each with its fields and limits), then the requirement and design edits that the user approves, then new build tasks that 13B adds to `tasks.md` (not done here).

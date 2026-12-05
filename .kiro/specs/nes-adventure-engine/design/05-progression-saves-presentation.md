# Design Part 5: Progression, Saves, HUD, Audio, Text and Hooks

Part of the NES Adventure Engine design. The overview, key decisions, issues, decision record and coverage matrix are in [../design.md](../design.md). Terms are defined in [../requirements/00-introduction-and-glossary.md](../requirements/00-introduction-and-glossary.md). Requirement references use the form "R23.8".

---

## 5. Components (progression, saves, presentation, hooks and flows)

### 5.8 Progression, Items, drops and flags (R39 to R43)

- **Ability_Mask**: 16 bits in RAM. Saved in the Save_Record.
- **Flag_Bitfield**: 32 bytes of Collected_Flags plus 4 bytes of Defeated_Flags, in RAM and in each Save_Record (R44.11).
- **Flag_Index** and **Defeated_Flag index** are assigned by the Build_Tool in Room-index order (R6.14, R6.24) and written into the Room blob next to each Placed_Item, reward and Boss placement.
- **Placed_Item load** (R43.2): for each entry in the Room blob, if its Collected_Flag is clear, create it. Boss and Miniboss rewards use the same path with a "reward" marker (R43.5).
- **Drops and Items pool**: 6 entries × 6 bytes plus a spawn-order counter and a lifetime timer array, 44 bytes (ram-budget.md). Each entry stores `item`, `flags` (protected, flicker), `x`, `y`, `timer` (16-bit) and `spawn_order`.
- **Drop_Eviction** (R42.11 to R42.16) runs before OAM building each frame. It computes the free OAM entries in the drops and Items category and removes the evictable entry with the lowest `spawn_order` until the new Item fits. If it cannot fit, a Drop is discarded (R42.13) and a Protected_Item stays pending (R42.15).
- **Ability pickup** sets the bit, sets the Collected_Flag if one exists, enters FROZEN, shows the Message_Screen with the jingle, then runs the Auto_Save (R44.22).
- **Death** runs the DEATH mode of design 3.4 and then Direct_Loads the Respawn_Location. It leaves the flags, Abilities, maxima and explored bitmask in RAM unchanged (R44.17, R51.11, R14.18).

### 5.9 Save system (R44)

Layout of one **Save_Record** in a Save_Slot, for 256 Rooms and 16 Abilities:

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | Game identifier |
| 2 | 2 | Game_Config version |
| 4 | 1 | Record size |
| 5 | 2 | Sequence_Counter |
| 7 | 1 | Room index |
| 8 | 2 | Player X |
| 10 | 2 | Player Y |
| 12 | 1 | Maximum Health |
| 13 | 1 | Maximum Ammo |
| 14 | 2 | Maximum_Breath |
| 16 | 2 | Ability_Mask |
| 18 | 1 | Equipped Weapon index |
| 19 | 9 | Player name (8 characters plus a terminator, R44.1) |
| 28 | 32 | Explored-Room bitmask (sized from the Room count) |
| 60 | 36 | Flag_Bitfield |
| 96 | 2 | CRC-16 over bytes 0 to 95 |

Total 98 bytes. Two slots use 196 of 8192 bytes. The Build_Tool computes these sizes from the real counts (R44.9, R6.31).

**Write procedure** (R44.25 to R44.28), as one routine in the fixed bank:

1. Choose the slot that does **not** hold the newest Valid_Save_Record. Pick sequence = newest + 1 (wrapping, starting at 1 after New Game).
2. Write `$A001` to allow writes (`$80`). Write the record fields in order. Write the CRC bytes last.
3. Write `$A001` to read-only (`$C0`). Read the record back and recompute the CRC. On mismatch, retry once. On a second failure, show the save-error text and keep the previous record (R44.26).

A power loss at any byte leaves one of two cases. Either the new CRC does not match (the slot is invalid and the other slot is used), or it matches and the record is complete, because every data byte precedes the CRC. This is what the per-byte power-loss test checks (R49.7).

**Name.** The Save_Record holds the Player's name as 8 bytes plus a terminator (R44.1), inside the checksum. It is written at every save and restored by Continue.

**Recovery** at power on: read both slots, validate game id, version, size and CRC, choose the higher Sequence_Counter using serial-number arithmetic (R44.27). If neither is valid and a slot holds non-erased data, show the corrupt-save message and treat as New Game (R44.5).

**Saved_Flag_State** has no RAM copy. "Continue" re-reads the newest Valid_Save_Record from SRAM and restores the flags, Ability_Mask, maximums and explored bitmask from it. A death does not read SRAM (R44.17, R51.12).

### 5.10 HUD and Minimap (R45)

- Every HUD element is background tiles inside rows 0-3. There are no HUD sprites (R30.23).
- **Safe area (R45.24).** Televisions hide part of the picture (about 12 to 15 lines at the top of common CRTs, 8 to 11 at the bottom, 8 pixels at the sides). Essential elements go in tile rows 2 and 3 and columns 1 to 30; rows 0 and 1 and the outer columns hold decoration only. The Build_Tool warns about essential elements outside that area. The HUD_Band stays 32 pixels tall, so the Playfield and the second split do not change.
- The HUD file gives each element a position and tile region. The Build_Tool checks it against the 256×32 band (R45.7).
- **Dirty-flag redraw.** Each element has a dirty bit. The HUD builder emits at most the remaining PPU buffer capacity each frame. Order: Weapon_Meter flash, Health, Weapon_Meter, name, item icons, Boss bar, breath meter, Minimap.
- **Health bar** uses `segment_size` Health per segment. **Weapon_Meter** is up to three digits, the infinity tile, or seconds. **Boss bar** is drawn only while the Boss_Slot is active (Segmented: sum of part Health, R36.7).
- **Ammo flash** (R45.15) alternates the palette 3 color entry reserved for the Ammo digits between a normal and a highlight color.
- **Minimap.** Each Room has a position (R45.18). The ROM `minimap_grid` has at most 32×32 bytes giving the Room index at each cell. The Minimap window is the HUD file's width and height in cells and follows the current Room. On a Room change the Engine redraws the window (about 24 tiles) in one frame (R45.6).

- **Name and item icons (R45.21, R45.22).** The name is up to 8 font tiles. Each Ability icon has a fixed position and two graphics (normal and highlighted); an icon is drawn when the Ability bit is set and redrawn on a collect or on SELECT. The HUD uses palette 3 only, so the highlight is a different tile design. The font, the infinity tile, the icons and their highlights share the 128-tile HUD bank, which the Build_Tool checks.
- **HUD_Message_Line (R45.27).** The Playfield banks carry no font (design 3, the Message_Screen note), so a one-line message cannot be drawn in the Playfield. The font is in the 128-tile HUD bank, so the message goes into the HUD_Band, in a reserved element of the HUD file (default tile row 3, columns 2 to 29, up to 28 tiles). Showing a message queues one generic PPU entry of at most 28 bytes in the frame's HUD part, and clearing it queues another after the message time; a newer message replaces the text. Gameplay does not stop. The locked-Door message is the first user (R11.25).

### 5.11 Sprites and OAM (R30)

**Sprite_Budget defaults:** Player 8, Player projectiles and weapons 8, Bosses 12, Enemies 20, Enemy projectiles 8, drops and Items 4, effects 4 (sum 64). The Build_Tool and a `_Static_assert` both check the sum (R30.2, R30.3).

**OAM builder** (assembly core, C driver), once per frame:

1. Write the Player metasprite first at OAM index 0 (R30.7).
2. Write categories in priority order. Within a rotating category, the start entity is `frame_counter mod n_active`, and entities wrap around. The Player and (by default) the Bosses categories are exempt (R30.14, R30.15).
3. Skip any sprite row whose Y is above the Playfield top. Add 32 to every Playfield Y (R30.22).
4. Fill the remaining OAM entries with Y = `$EF` or higher (R30.9).
5. Clamp each category to its budget (R30.8).

`frame_counter` for rotation resets on Room load (R30.13). The order depends only on the counter and pool order (R30.12).

**Worst-case scanline analysis** (R30.18) runs in the Build_Tool. For each Room and each Camera position along the Scroll_Axis, it counts sprites per scanline from the Player's worst-case rows, all placements in the expanded view up to `Max_Active_Enemies`, and category maxima for Boss and projectiles.

### 5.12 Audio (R46)

- The FamiStudio Sound_Engine is linked into the fixed bank with C bindings enabled. The data banks hold the music and sound effect streams.
- NMI calls `famistudio_update()` once per frame after the PPU writes. The NMI maps the music bank at `$A000` and restores the previous bank (R46.10).
- Sound effects use FamiStudio's SFX channel steal: the sound effect mutes the music on its channel and the music resumes without a restart (R46.4). Priority 0-7 (R46.9) is implemented in a small wrapper that holds the current priority per channel and drops an equal or lower-priority request. The low-health loop uses the lowest priority and a pulse or noise channel (R46.6).
- A jingle (R46.5) pauses the music (`famistudio_music_pause`) for its duration.
- The Boss and Area music switch is a single `famistudio_music_play(index)` call in the same frame (R46.2, R46.3).
- The Build_Tool checks that each export uses only the enabled features (R46.12) and reports the Sound_Engine RAM and music size (R46.11).
- Per-song limit and DPCM (task 5, DR9): a song whose worst `famistudio_update` tick, with the game's effect streams busy, exceeds 3,700 cycles is refused, naming the song, track, pattern and row (measured in the harness; task 7.5 brings it to the Build_Tool). DPCM is a known limitation (section 11 item 15): the DMC's sample fetches delay the Scroll_Split writes, so a DPCM export is a Config_Error and drums use the noise channel.

### 5.13 Text (R47)

The character map (Game_Project file) maps each character to a Tile index. The Build_Tool converts every string to an array of tile bytes in a text bank, with a length byte. Messages are drawn by the PPU buffer one line per frame. A missing character is a Config_Error (R47.3).

### 5.14 Game_Hooks and custom Archetypes (R8, R28, R37)

- **Hook events:** `game_start`, `room_enter`, `room_exit`, `frame_update`, `enemy_defeated`, `item_collected`, `ability_acquired`, `player_damaged`, `player_death`.
- **Signature:** `uint8_t hook_name(const hook_args_t *args)` with the argument record documented per event. The return value is a documented per-event code (usually "continue default" or "skip default"). The Engine calls hooks through the generated `hook_dispatch(event, args)` switch, wrapped for the hook bank.
- **Archetype_Interface:** `void init(uint8_t ent)`, `void update(uint8_t ent)`, `void on_hit(uint8_t ent, uint8_t damage)`. State bytes are accessed through `ent_state(ent)` and similar macros in `engine_api.h`. The boss interface is the same with Boss_State accessors.
- **Archetypes_File** has an `enemy:` section and a `boss:` section. Each entry has `name`, `state_size`, `behavior_state_count`, `params` (up to 8 one-byte params), `default_movement_class`, `default_hit_reaction`, and function names. Example:

```yaml
enemy:
  - name: tumbleweed
    state_size: 3
    behavior_state_count: 4
    movement_class: grounded
    hit_reaction: none
    params:
      - {name: bounce_height, type: u8, min: 8, max: 64, default: 24}
    functions: {init: tumbleweed_init, update: tumbleweed_update, on_hit: tumbleweed_hit}
```

- **Bank rules:** custom code links into the hook bank at `$8000`. It may call fixed-bank API functions and same-bank functions only (R28.15). A link check reports any other call as an unresolved symbol.
- **Hook time limit:** the harness times the `frame_update` hook and reports an overrun by hook name (R8.9).

### 5.21 Run-time flows that cross components (R23, R32, R39, R42, R43, R44, R46, R47)

**Title, story, ready, lives, Game Over (R51).** `lives` is one RAM byte, set from the Starting_State at New Game and Continue and never saved. The title keeps a 2-byte idle counter that starts the Story_Scroll at the configured frames; the scroll runs the story text through the PPU queue one line at a time and returns to the title on any button. The Ready_Screen holds a frame timer and requests the ready jingle; Game Over holds a frame timer and requests the game over jingle. "New Game" with a Valid_Save_Record shows the erase confirmation first (R51.15). The name entry screen then shows a character grid, ERASE and START (R51.17); the Save_Slots are erased when START accepts the name. About 10 RAM bytes in total (ram-budget.md).

**Starting a game (R47.4, R44.2 to R44.5, R51.5).** At power on the Engine reads both Save_Slots. "Continue" is offered when one holds a Valid_Save_Record. "New Game" erases both slots, clears the Flag_Bitfield, seeds `Enemy_Random` and Direct_Loads the Starting_State Room with its Health, Ammo, breath, Abilities and weapon.

**Weapon equip (R23.9, R23.16, R23.17, R23.22).** The equipped slot is one byte: the Main_Weapon (or the active Temporary_Weapon) or a Special_Item index. Select advances to the next Special_Item whose Ability bit is set, then back to the Main_Weapon, and is ignored during a Swing. The icon highlight redraws on the same frame (R45.22). Crawling limits ranged fire to forward aim and blocks melee. Climbing blocks attacks.

**Respawn location (R44.6, R44.30, R14.18).** One RAM record holds `respawn_room`, `respawn_x` and `respawn_y`. Entering a Room with a Checkpoint overwrites it, a Save_Point interaction overwrites it, and an Auto_Save overwrites it with the Room entry position (R44.23). It is never written to SRAM by a Checkpoint. Death plays the death animation, takes one life, fades to black, shows the Ready_Screen (or Game Over at zero lives), sets Health to the maximum, Direct_Loads the respawn Room while the playfield is black and fades it in; no Area_Intro plays (R51.10, R51.16). Ammo and the flags are unchanged. A Boss or Miniboss whose Defeated_Flag is clear comes back at full Health when its Room loads (R32.4, R32.6, R51.10, R51.11).

**Save_Point interaction (R22.8, R44.1).** The Player presses up on a Save_Point. The state becomes FROZEN, the save routine of §5.9 runs, a confirmation string shows, and play resumes.

**Boss Room entry (R32.2, R32.4, R32.7, R46.3).** On Room load, a clear Defeated_Flag creates the Boss at full Health. The first entry shows the title card in the FROZEN state for the configured time. Exits seal, the Boss music starts within one frame and the Boss_Vulnerable_Flag is set on spawn. A set Defeated_Flag creates nothing and leaves the exits open (P31).

**Ability_Gate rendering (R39.5, R39.6).** A locked gate uses the dynamic Metatile twin and the override list of §5.3. Acquiring the Ability updates the list and re-streams the gate rectangle if it is on screen.

**Drops (R42).**

- The drop roll comes from `Enemy_Random` when an Enemy enters `dying` (R42.1).
- An Evictable_Drop's 16-bit timer counts down. In its last `Drop_Blink_Period` frames its OAM entries are skipped on alternate frames (R42.3, R42.4).
- Collection applies the effect and frees the entry at any remaining lifetime (R42.5).
- All Drops of a Room, protected ones included, are removed when the Room unloads. No flag changes (R42.9).
- Eviction and expiry run before the OAM build and never change a placement's armed bit (R42.16, R42.17).
- The Build_Tool warns when Protected_Items in the expanded view exceed the drops and Items budget (R42.19).

**Rewards (R43.3 to R43.8).** The Reward_Position comes from the definition, else from the Room's reward marker, else from the Boss position at defeat. The Build_Tool rejects a position outside the Room or on a solid Metatile (R43.12). On Room load a set Defeated_Flag with a clear Collected_Flag creates the reward. Only one instance can exist (R43.7, P30). Collection sets the Collected_Flag and applies the effect on the same frame, with no SRAM write (R43.8, R44.15).

**Weapons and detonation (R23.6, R26.23).** A timed-detonation projectile counts its fuse down in frames and then damages every Enemy and the Boss in a square of `2 × radius` Metatiles, each with its own armor test.

**Low-health warning and sound events (R46.1, R46.6).** Health below the configured percentage requests the looped warning sound at the lowest priority. The Engine maps each gameplay event (weapon fire, melee swing, Item pickup, damage, death, Ability, Boss defeat, insufficient Ammo) to a sound index from the audio table.

# Design Part 5: Progression, Checkpoints, HUD, Audio, Text and Hooks

Part of the NES Adventure Engine design. The overview, key decisions, issues, decision record and coverage matrix are in [../design.md](../design.md). Terms are defined in [../requirements/00-introduction-and-glossary.md](../requirements/00-introduction-and-glossary.md). Requirement references use the form "R23.8".

---

## 5. Components (progression, Checkpoints, presentation, hooks and flows)

### 5.8 Progression, Items, drops and flags (R39 to R43)

- **Ability_Mask**: 16 bits in RAM.
- **Flag_Bitfield**: 32 bytes of Collected_Flags plus 4 bytes of Defeated_Flags, in RAM.
- **Flag_Index** and **Defeated_Flag index** are assigned by the Build_Tool in Room-index order (R6.14, R6.24) and written into the Room blob next to each Placed_Item, reward and Boss placement.
- **Placed_Item load** (R43.2): for each entry in the Room blob, if its Collected_Flag is clear, create it. Boss rewards use the same path with a "reward" marker (R43.5).
- **Drops and Items pool**: 6 entries × 6 bytes plus a spawn-order counter and a lifetime timer array, 44 bytes (ram-budget.md). Each entry stores `item`, `flags` (protected, flicker), `x`, `y`, `timer` (16-bit) and `spawn_order`.
- **Drop_Eviction** (R42.11 to R42.16) runs before OAM building each frame. It computes the free OAM entries in the drops and Items category and removes the evictable entry with the lowest `spawn_order` until the new Item fits. If it cannot fit, a Drop is discarded (R42.13) and a Protected_Item stays pending (R42.15).
- **Ability pickup** sets the bit, sets the Collected_Flag if one exists, enters FROZEN, shows the Message_Popup over the visible Room with the jingle (R39.4). A key item (effect `key`, R39.15) works the same way, is never consumed and survives death, Checkpoint respawn, Continue and a save. The Main_Weapon upgrade (Item effect `upgrade_main_weapon`) is permanent and held as a flag or Ability bit (R52.4), so a save keeps it; an ammo upgrade (Temporary_Weapon) is not kept.
- **Death** runs the DEATH mode of design 3.4 and then Direct_Loads the Respawn_Location. It leaves the flags, Abilities and maxima in RAM unchanged (R44.17, R51.11, R14.18). The title CONTINUE restores them from the Save_Record (R52.6).

### 5.9 Save system (R52)
Saves return in Requirement 52 (R44.1 to R44.5 and the other R44 save criteria stay removed; R22.8 Save_Points stay removed).
- **Memory.** The iNES header sets the battery bit and declares 8 KB of PRG-RAM at $6000 to $7FFF (R1.5, R52.1). Only the Save_Slot lives there. The Save_Slot is two Save_Records side by side. The linker config gives the area its own segment, so no other code or data uses it.
- **Save_Record.** Sequence_Counter, Flag_Bitfield (36 bytes), Ability_Mask (including the key items), the equipped Main_Weapon (one byte), the Item_Ammo of every Special_Item, every maximum value, the Respawn_Location (Room, x, y) and a checksum (R52.2, R52.3, R52.4). It holds no lives, no Health, no Temporary_Weapon (an ammo upgrade), no position inside a Room, no Enemies and no projectiles. The Main_Weapon upgrade is restored from the saved Main_Weapon byte, and a load does not run `wpn_new_game` with the start Main_Weapon afterwards.
- **Read.** At the title the Engine checks both Save_Records: a record with a wrong checksum is ignored, and of two valid records the one with the larger Sequence_Counter (wrap-around allowed) is the newer. With no valid record the title offers NEW GAME only (R52.2, R51.2).
- **Write (R52.5).** Done at every recorded Checkpoint (R44.6, R44.30) and at a Boss defeat, from the main loop, never inside the NMI. The routine fills the older record (not the one just read as newer) with the counter plus one: payload first, checksum last, so a record is valid only when complete. It copies one slice per frame if needed, so a write adds at most one frame of time (measured in the harness).
- **Power loss (R52.8).** A cut during a write leaves the newer record invalid (wrong checksum or stale) and the older record intact, which the next read uses. The harness cuts the write after every byte of the record and checks that CONTINUE restores one of the two states.
- **Title menu (R51.2, R51.5, R52.6).** NEW GAME and CONTINUE. With a valid record CONTINUE is first and selected. NEW GAME with a valid record shows the erase confirmation with NO selected by default; only YES erases the Save_Slot. CONTINUE restores the flags, Abilities, Item_Ammo, maxima and Respawn_Location from the record, sets lives to the starting lives and Health to the maximum, leaves no Temporary_Weapon and Direct_Loads the Respawn_Location with no Area_Intro.
- **Game Over CONTINUE (R52.7)** stays in RAM and writes no record (§5.21).
### 5.10 HUD (R45)

The user may overhaul the HUD later. Every HUD position, size, Tile and colour comes from `hud.yaml`; no Engine code fixes a HUD element or its place.

- Every HUD element is background tiles inside rows 0-3. There are no HUD sprites (R30.23).
- **Layout (R45.1).** The weapon icon is one 2x2 Tile element (a Metatile, R45.29) with one graphic for each Main_Weapon, Temporary_Weapon and Special_Item; it shows the selected Special_Item, else the active Temporary_Weapon, else the Main_Weapon, and the Build_Tool names a weapon with no graphic. Next to it are the Weapon_Meter digits (two digits, blank for the Main_Weapon and for a Special_Item without Item_Ammo, R45.4), the label PLAYER with the Health bar, the label BOSS with the Boss bar (drawn only during a Boss encounter, R45.8) and the inventory icons. There is no lives counter (lives show on the Ready_Screen, R51.9), no row of Special_Item icons and no message line.
- **Safe area (R45.24).** Displays hide part of the picture (about 12 to 15 lines at the top of common displays, 8 to 11 at the bottom, 8 pixels at the sides). Essential elements go in tile rows 2 and 3 and columns 1 to 30; rows 0 and 1 and the outer columns hold decoration only. The Build_Tool warns about essential elements outside that area. The HUD_Band stays 32 pixels tall, so the Playfield and the second split do not change.
- The HUD file gives each element a position and tile region. The Build_Tool checks it against the 256×32 band (R45.7).
- **Dirty-flag redraw.** Each element has a dirty bit. The HUD builder emits at most the remaining PPU buffer capacity each frame. Order: Weapon_Meter flash, Health, Weapon_Meter, weapon icon, inventory icons, Boss bar.
- **Health bar** uses `segment_size` Health per segment, preceded by the label PLAYER (R45.3). **Weapon_Meter** is two digits: rounds, seconds or Item_Ammo (R45.4). **Boss bar** is drawn only while the Boss_Slot is active (Segmented: sum of part Health, R36.7).
- **Ammo flash** (R45.15) alternates the palette 3 color entry reserved for the Ammo digits between a normal and a highlight color.

- **Inventory icons (R45.22).** Each Ability that has an icon (a key item is an Ability with the `key` effect, R39.15) has a fixed 1x1 Tile position inside the inventory area and one graphic. An icon is drawn only while the Ability_Mask holds the bit and is redrawn on a collect. The HUD uses palette 3 only. The font, the weapon icon graphics and the inventory icons share the 128-Tile HUD bank. The Build_Tool emits a Config_Error naming the Ability and the element when two icons overlap or lie outside the inventory area, and a Config_Error naming the Tile count and the limit of 128 when the bank overflows.
- **No message line (R45.27).** The one-line HUD message is removed. The Build_Tool emits a Config_Error naming the file and the key when `hud.yaml` defines a message line element or `text.yaml` defines `hud_messages`. A blocked Door plays the blocked sound only (R11.25).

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

The character map (Game_Project file) maps each character to a Tile index. The Build_Tool converts every string to an array of tile bytes in a text bank, with a length byte. Messages are drawn by the PPU buffer one line per frame. A missing character is a Config_Error (R47.3). There is no `hud_messages` table (R45.27); an Ability acquisition message is a full-screen Message_Screen (R39.4).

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

### 5.21 Run-time flows that cross components (R10, R23, R32, R39, R42, R43, R44, R46, R47, R52)

**Title, story, ready, lives, Game Over (R51).** `lives` is one RAM byte, set from the Starting_State at New Game. The title keeps a 2-byte idle counter that starts the Story_Scroll at the configured frames; the scroll runs the story text through the PPU queue one line at a time and returns to the title on any button. The Ready_Screen holds a frame timer and requests the ready jingle; Game Over holds a frame timer, requests the game over jingle and then shows CONTINUE and END (one cursor byte, CONTINUE first). The title shows the game title and the menu NEW GAME and CONTINUE (R51.2); with no valid Save_Record it shows NEW GAME only, with "PRESS START". START confirms (Ready_Screen, then play). About 10 RAM bytes in total (ram-budget.md).

**Starting a game (R47.4, R51.5, R52.6).** At power on the Engine reads the Save_Slot (§5.9) and shows the title. NEW GAME (after the erase confirmation, NO by default, when a valid Save_Record exists) clears the Flag_Bitfield, seeds `Enemy_Random` and Direct_Loads the Starting_State Room with its Health, Ammo, Abilities and weapon. Title CONTINUE restores the state from the Save_Record, sets the starting lives and the maximum Health and Direct_Loads the saved Respawn_Location (no Area_Intro).

**Weapon equip (R23.9, R23.16, R23.17, R23.22).** The equipped slot is one byte: the Main_Weapon (or the active Temporary_Weapon) or a Special_Item index. Select advances to the next Special_Item whose Ability bit is set, then back to the Main_Weapon, and is ignored during a Swing. The icon highlight redraws on the same frame (R45.22). Climbing blocks attacks.

**Respawn location (R44.6, R44.30, R14.18).** One RAM record holds `respawn_room`, `respawn_x` and `respawn_y`. Entering a Room with a Checkpoint overwrites it and then writes a Save_Record (R52.5). When there is no Checkpoint, death returns the Player to the Room entry position. Death plays the death animation, takes one life, fades to black, shows the Ready_Screen (or Game Over at zero lives), sets Health to the maximum, Direct_Loads the respawn Room while the playfield is black and fades it in; no Area_Intro plays (R51.10, R51.16). Ammo and the flags are unchanged.

**Continue (R51.19 to R51.22).** CONTINUE sets `lives` to the starting lives, Health to the maximum, removes the Temporary_Weapon and then runs the death path from the Ready_Screen on: Direct_Load of the respawn record while the playfield is black, fade in, no Area_Intro. The Flag_Bitfield, the Ability_Mask, the Item_Ammo and the maximum values are not touched, so everything collected so far stays. END returns to the title, and only New Game resets that state from the Starting_State. This Game Over CONTINUE reads RAM only and writes no Save_Record (R52.7), so a reset or power off loses it; the title CONTINUE of §5.9 reads the Save_Record. No new RAM besides the cursor byte.

A Boss whose Defeated_Flag is clear comes back at full Health when its Room loads (R32.4, R32.6, R51.10, R51.11).

**Save_Point interaction (R22.8, R44.1).** (Removed: Save_Points stay removed. Saves are written at a Checkpoint and at a Boss defeat, §5.9.)
**Environments (R10.26).** An Area default (`areas.yaml`) or a Room override names a kind and the key item's Ability_ID. `drain`: while the Ability_Mask lacks the key item, a frame counter reduces Health by `amount` every `interval` frames with a flash and the damage sound, and pauses during a Message_Screen, a Room_Transition, the title and FROZEN; Health zero is a normal death (R51.10). `dark`: the Room loads the dimmed palette set named by `dark_palette` while the bit is clear and the normal set while it is held. The Build_Tool emits a Config_Error for an unknown Ability_ID, an unknown palette or a value out of range.

**Boss Room entry (R32.2, R32.4, R32.7, R46.3).** On Room load, a clear Defeated_Flag creates the Boss at full Health. The first entry shows the title card as a Message_Popup in the FROZEN state for the configured time. Exits seal, the Boss music starts within one frame and the Boss_Vulnerable_Flag is set on spawn. A set Defeated_Flag creates nothing and leaves the exits open (P31).

**Ability_Gate rendering (R39.5, R39.6).** A locked gate uses the dynamic Metatile twin and the override list of §5.3. Acquiring the Ability updates the list and re-streams the gate rectangle if it is on screen.

**Drops (R42).**

- The drop roll comes from `Enemy_Random` when an Enemy enters `dying` (R42.1).
- An Evictable_Drop's 16-bit timer counts down. In its last `Drop_Blink_Period` frames its OAM entries are skipped on alternate frames (R42.3, R42.4).
- Collection applies the effect and frees the entry at any remaining lifetime (R42.5).
- All Drops of a Room, protected ones included, are removed when the Room unloads. No flag changes (R42.9).
- Eviction and expiry run before the OAM build and never change a placement's armed bit (R42.16, R42.17).
- The Build_Tool warns when Protected_Items in the expanded view exceed the drops and Items budget (R42.19).

**Rewards (R43.3 to R43.8).** The Reward_Position comes from the definition, else from the Room's reward marker, else from the Boss position at defeat. The Build_Tool rejects a position outside the Room or on a solid Metatile (R43.12). On Room load a set Defeated_Flag with a clear Collected_Flag creates the reward. Only one instance can exist (R43.7, P30). Collection sets the Collected_Flag and applies the effect on the same frame, with no Save_Record write; the next Checkpoint or Boss defeat saves it (R43.8, R52.5).

**Weapons and detonation (R23.6, R26.23).** A timed-detonation projectile counts its fuse down in frames and then damages every Enemy and the Boss in a square of `2 × radius` Metatiles, each with its own armor test.

**Low-health warning and sound events (R46.1, R46.6).** Health below the configured percentage requests the looped warning sound at the lowest priority. The Engine maps each gameplay event (weapon fire, melee swing, Item pickup, damage, death, Ability, Boss defeat, insufficient Ammo) to a sound index from the audio table.

**Configured screens, optional saves, Boss exits (R55, R51, R52.11, R52.12, R32.3, R32.4, R32.11).** Decided in docs/spec-proposals/configured-game-flow.md.
- **Screens file.** `config/screens.yaml` (optional) has one entry per screen: `title` (picture, texts with Tile positions, `menu_at`, music), `story` (`idle_seconds`, `pages`), `ready` (picture, texts, `lives_at`, seconds), `game_over` (picture, texts), `area_intro` (a default picture and `name_at`, the Area name's position; an Area's `intro_picture` in areas.yaml replaces the picture, R55.11; the destination Room is written in the black frames after the intro, so a Fade_Transition with an intro picture is about 17 frames longer, measured in 15F.3), `ending` (`pages`) and `credits` (a default picture, `pages`). A page is an optional picture, texts at Tile positions and `seconds` (1 to 60). A missing screen or key keeps the behaviour without the file. The old keys `title_music` (audio.yaml), `title_idle_frames` and `ready_frames` (physics.yaml) keep working, the screens file wins when both are set, and the Build_Tool warns about the old place; `story_scroll_step` is removed. A plain `story` text of text.yaml is one page of that text on black.
- **Flow order** (fixed; each screen configured or left out): title; after the idle time, only with a story, the story pages and back to the title; NEW GAME or CONTINUE, the Ready_Screen (always, with the lives), play in the Starting_State Room (or the saved Respawn_Location); a death with lives left goes to the Ready_Screen; Game Over with CONTINUE or END (RAM only); the win condition goes to the ending pages, the Credits_Pages and the title. The controller is ignored on the ending and the credits, so every page is shown; on the story any button returns to the title.
- **Credits.** The Credits_Pages show the credit lines that the game lists in its screens file; the Build_Tool does not check licenses.
- **Optional saves.** `game.yaml` `saves` (default false). With false: no battery bit, no PRG-RAM, no save code, no title CONTINUE. Save_Points: `save` on a Checkpoint placement, `save_on_defeat` on a Boss, `save_on_collect` on an Item, `save_on_enter` on an Area. The template and dust_and_iron get `saves: true` with `save` on their Checkpoints and `save_on_defeat` on their Bosses, which is the old R52.5, and keep their bytes.
- **Boss exits.** `after_boss` on a Door or Doorway of a Boss Room: `open` (default), `sealed` (stays sealed, also on a later visit: a one-way level end), `appears_locked` (drawn with the locked Metatile named in the placement until the defeat), `appears_hidden` (not drawn and not usable until the defeat). The changes are drawn with the per-Room Metatile twins (D9) and `gate_redraw`, keyed on the Defeated_Flag; the reachability check treats the Defeated_Flag as the key of the `appears_*` exits. A level is an Area: a level change is a Door or Doorway into another Area, which shows the Area_Intro.
- **Content symbols** (design 1.3): `SAVES` from `saves: true`, `SCREENS` from a screens file, `BOSS_EXITS` from an `after_boss` value, set by the Build_Tool from the config, never by a build option.

### 5.22 Mana and spells (R56)
Decided in docs/spec-proposals/mage-game-engine-features.md (D1 to D4). The Mana is two RAM bytes (the Mana and its maximum, `wpn_mana` and `wpn_mana_max`) and two Save_Record bytes after the Item_Ammo maxima, because the maximum can be raised (built in task 28.6; it is not a slot of `wpn_ammo[]`). A Special_Item row with `pool: mana` and `cost` spends from the pool in the fire routine (`weapon.s`); with too little Mana the refusal of Requirement 23, criterion 13 applies (the Ammo_Warning, nothing fired, the Main_Weapon equipped). The Main_Weapon spends nothing. The optional regeneration is one counter byte (`regen_frames`, 0 = none). Mana pickups and a raised maximum are Items (the effects `mana` and `raise_max_mana`; `cost` above the highest reachable Mana is a Config_Error); the Desk refills Health and Mana (5.25). The HUD element `mana_bar` is drawn like the Health bar from a dirty flag. SELECT, the spell icons (`weapon_icon`, `weapon_icons`) and the skipping of spells whose Ability is not held already exist (R23.9, R23.16). The selection is not saved: CONTINUE equips the Main_Weapon. Content symbol `MANA` from a `mana` entry (design 1.3). Cost to measure: the HUD redraw against the 800-cycle row.

### 5.25 Study rooms and teleport (R59)
Decided in docs/spec-proposals/mage-game-engine-features.md (D12 to D16). A Study is an ordinary one-screen Room with a `desk` placement (about 275 bytes of ROM each, 16 at most; no shared layout is built). Each Study has a Saved flag in the Flag_Bitfield that the Build_Tool assigns; `studies` in the game file gives the order and the names. Using a Desk (Up) opens the Teleport_Menu in the Message_Popup band with a cursor (to confirm in task 28.9 that the popup supports Up and Down selection; otherwise a small menu routine in code bank 7). SAVE sets the Saved flag, refills Health and Mana, sets the Respawn_Location to the Desk and writes the Save_Record (5.9). TELEPORT lists the Studies whose flag is set and moves the Player by a Fade_Transition to that Desk with no Area_Intro (the Direct_Load path a Door uses). Content symbol `STUDIES` from a `desk` placement. A game with a Desk needs `saves: true` (a Config_Error otherwise).

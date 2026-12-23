# Proposal: the game ROM of task 14.1 (`nesbuild build <project> --game`)
Status: BUILT in task 14.1. The user asked the orchestrator to take its own recommendations (questions 1 to 6 of the task start, listed in `docs/maintainer-notes/task-14/14.1-plan.md`). No requirement, design or milestone text has changed. Each point below can be reversed. Point 4 proposes an edit of `.kiro/specs/nes-adventure-engine/ram-budget.md`, and point 6 an interpretation of R14.13: the user decides on both.
## 1. A new ROM kind, `--game`
The template had no game loop (its default build is the view-only ROM), and every playable ROM was a probe or demo kind. `--game` builds the real game: the `--flow-sound` code base (the world, combat, Boss and Items code, the game flow and the Save_Slot, the Sound_Engine with the converted tracks), plus the HUD, the OAM builder, the sound events, the Message_Screen, and `-D ENV`, `-D DRIFT`, `-D SLIDE` and `-D HOOKS` when the project uses them. There are no probes and no viewer. The output is `build/<project>-game/<id>-game.nes`. Every other option and every existing ROM keeps its bytes, except the ROMs named in point 10 and 11.
## 2. Two more code banks
The game ROM's code does not fit the banks of the other ROMs. Banks 8 and 9 are $8000 code banks in this ROM only (`rom.py GAME_CODE_BANKS`), and its tables start at bank 10.
- Bank 8 holds `game.c` (the loop), `hud_a.s`, `flow_title.c`, `message.c` and the message text.
- Bank 9 holds `oam_build.s`, `spawn.s`, `grapple.s` and `swing_draw`.
- The fixed bank gives 960 more bytes to the tables than in the `--flow` ROM.
- The `eproj_budget_ok` block of `proj.s` and `col_ov_props` of `collide.s` move from the full $E000 bank to the $C000 code area.

The moves are under `-D GAME` and change the headers' wrapped-call bank numbers (`hud.h`, `flow.h`, `enemy.h`, `message.h`, `combat.s gp_call`).
## 3. The Metatile palettes as a ROM table
`stream.s` reads the palette of each Metatile from `mt_pal`. The other ROMs keep a 128-byte or 256-byte RAM copy (`rload.c mt_pal_ram`). The game ROM reads a 256-byte fixed table that the Build_Tool writes (`mt_pal_table`). This frees 128 bytes of RAM, and the ITEMS ROMs' limit of 128 Metatiles with a palette does not apply.
## 4. The PPU ring in the stack page (approved after task 14.2: the ram-budget.md edit below is applied)
The game ROM puts the 128-byte PPU ring (`frame.s ppu_buf`) at $0100-$017F, the low half of the stack page, which the budget lists as "Unused part of the stack page (not counted as reserve)". The hardware stack keeps $0180-$01FF, which is 128 bytes against the 64 of design 3.2. The harness's stack watcher starts above the PAGE1 area (`lib.lua`), and every test still requires a peak of at most 48 bytes.
Proposed edit of ram-budget.md, in the stack page rows: "Unused part of the stack page (not counted as reserve) | 192" becomes "PPU update buffer of the game ROM (`--game`, $0100-$017F; the other ROMs keep it in RAM) | 128" and "Unused part of the stack page | 64". Applied after task 14.2 with the user's approval ("go with all recommendations").
## 5. Sprites during the flow's own fades
The flow's fades (New Game, respawn, CONTINUE) and the title do not set `tf_mode`, so the builder's Fade_Transition rule did not hide the Player there. The game loop (`game_sprites`) clears the OAM once on entering `FL_FADE` or `FL_TITLE` and resets the builder when play resumes. A Door's fade still uses the builder's rule.
## 6. `room_enter` on the pass after the arrival (approved after task 14.2: R14.13 states it)
The arrival frame of a Transition_Scroll into a Boss Room measured 27,352 cycles. It loads the Boss, the seal and the reward, and requests the title card and the music. With a registered `room_enter` hook on that frame it took 29,376 cycles and lagged. In the game ROM, `rules.c` marks the arrival (`tf_enter`), and `game.c` fires `room_enter` at the start of the next main-loop pass, before any game logic of the destination Room. R14.13 says "WHEN a Room_Transition completes, THE Engine SHALL fire the Room enter hook event". The hook still runs before anything happens in the destination Room, one frame later. The other ROMs keep the call on the arrival frame.
The alternative, keeping the call on the arrival frame, needs the arrival frame to get cheaper. That is part of the task 15 bullet that moves the entry wave to the start of the slide. Task 15 also carries the arrival frame against the 23,980-cycle main-loop line.
## 7. Smaller points
- **The HUD's maximum Health.** In the game ROM `ph_max_health` (hud_a.s) is an alias of `player_health_max` (item.c), so the bar follows Health upgrades and the Save_Slot.
- **`env_frame`.** It is called once at the end of each gameplay frame (`game_play`), not inside `flow_frame`, so it never runs on a fade, scroll or arrival frame. A fatal drain is seen by `flow_frame` on the next pass, as a combat death is.
- **The Engine sprite Tiles.** The Swing, ring and rope Tiles ($5B to $5E) are in every Area's sprite window, slots 27 to 30, written by the Build_Tool under `--game`. An Area's sprite window holds 188 Tiles instead of 192 in this ROM.
- **Hooks.** `--game` turns on the hooks when the project has `config/hooks.yaml`.
- **`game_start`.** It fired twice for a New Game from the title (`flow_title` and START). It is now fired at START and by `flow_start_game` only. `room_enter` also fires at the end of the flow's own fade.
- **Empty tables.** A game without a Boss or an Ability gets their tables with a count of 0. A game without flags or Special_Items compiles `save.c` without the loops over them, because cc65 `-W error` refused a constant compare.
## 8. The template is the game, and the demo projects keep their base
`games/template` now builds with `--game` and has items, one Ability (Canteen), one Patrol Enemy, the death Animation, a `tile_animation` (the torch), `max_health` 20, the sound events and the song measurement file. The generators of the tour-style demo projects (`make_template.py --tour`, `make_hud_demo.py`, `make_anim_demo.py`, `make_arena.py`, `make_random_tour.py`) copied the template. They now copy a frozen copy of it as of task 13B.6 (`build_tool/scripts/template_base/`), so `games/tour`, `games/hud_demo`, `games/anim_demo`, `games/arena` and `games/tour_r1` to `tour_r3` keep their bytes and pins.
## 9. The song measurement file
Every build of a project with a music track warned "not measured" (the build command took no measurement file). The build now reads `audio/song_limits.json` of the Game_Project when the file exists. The template has the file, and a harness test measures the template's tracks and compares them with it (`test_template_song_limits.py`), so it cannot go stale.
## 10. The template pins move on purpose
- `template`: 9396b5da to 10ccaadb.
- `template --playtest`: a493bbf3 to be4480e4.
- `template --world`: 4537c2dd to 97cbfc0c.

The death Animation, `max_health` 20 and the new content changed them.
## 11. `games/drift_demo` no longer copies Mars
Task 13B.6 copied the arena's audio, Mars and the excerpt of Mars, into `games/drift_demo`. The third-party rule allows Mars in `games/tour` and `games/arena` only, and `test_third_party_fixtures.py` failed. The two tracks are now the original CC0 test songs of `games/flow_sound`. The drift demo pin moves from 2216a787 to 35839159.
## Carried
- **To task 14.2:**
  - `ability_acquired` at the arena pickup (13.6 item 4).
  - The Ability message without an Ability_Gate (`item.c` builds `ability_message` only under `-D GATES`).
  - The belt or stream of the Reference_Game with its harness check.
- **To task 15:**
  - The game ROM's RAM reserve, 121 bytes in the template game ROM against the 205 of R9.26 for the Reference_Game.
  - The Boss Room arrival frame, 27,352 cycles against the 23,980-cycle main-loop line.
  - `gate_update` every frame, about 1,300 cycles in a gate ROM.

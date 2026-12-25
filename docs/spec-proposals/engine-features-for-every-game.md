# Every Engine feature for every game: audit and principle
Status: APPROVED by the user with the recommendations. Amended with the user: no option builds a game; `nesbuild build <project>` is the game build, the view-only ROM moves to `--viewer` (R2.10, R2.11 and design 1.3 reworded; task 15D.1). Applied: R2.10 and R2.11 (requirements/01), design.md 1.3, Definition of done item 12, the game build line of 15A.2, task 15D (gaps 4, 5, 7); gap 6 retired; gap 8 by the tasks that touch the files. Before approval: Only this file and two factual corrections in tasks.md (15B and 15C, see "Corrections") were written. No requirement, design or milestone text was edited. The audit was read-only (engine/src, engine/include, build_tool/nesbuild/rom.py and build.py, 2026-12).
## The user's goal
A feature belongs to the Engine and any game turns it on through its configuration or content. It must not be locked to one demo or test ROM by a build symbol. Seeing a feature in an old demo ROM and not in later ones is the problem to fix.
## How the build works today
- Every ROM is built by one `nesbuild build <project>` command with an option: `--game` is the game ROM; `--tour`, `--arena`, `--sound`, `--hud`, `--anim-tiles`, `--popup`, `--combat-probe`, `--boss-probe` and others are demo and test ROMs. Each option sets `-D` symbols (rom.py, about lines 317 to 418).
- `--game` implies the flow, combat, world, Boss, HUD, sprites, message and flow-sound code bases (build.py `build_project`, about lines 420 to 436) and sets `GAME`, `BOSS_SPRITES`, `HUD`, `SPRITES`, `MESSAGES`, `FLOW`, `FLOW_SOUND`, `COMBAT`, `WORLD`, `BOSS`, `SOUND_EVENTS`, `SOUND_JINGLES`.
- Some symbols already come from content, which is the model the user wants: `ITEMS`, `GATES` (an Ability_Gate in a Room), `CHECKPOINTS` (a Checkpoint), `SLIDE` (a `slide` Ability), `DRIFT` (a Metatile with `drift`), `ENV` (an Environment), `HOOKS` (`config/hooks.yaml`).
## Audit result
Most features seen in demo ROMs are already in the game ROM. Task 14.1 built the game ROM from the flow code base, and task 15 brought the explosion, the jingles, the second sound stream and the low-health loop into it. The `oam_build.s` file sets `ARENA = 1` itself under `GAME`, so the game ROM takes the arena's sprite drawing.
### In the game ROM already (no work)
| Feature | Turned on by | Where in the game ROM |
|---|---|---|
| Explosion of a detonating projectile | weapons.yaml (detonating kind) | game.c `game_blast_frame`, explode.c, explode_a.s |
| Grapple | weapons.yaml grapple weapon, Grapple_Point in a Room | combat_frame, grapple.s |
| Sound events, Item jingles, second stream, low-health loop | audio.yaml (events, `jingle`, `low_health`) | `SOUND_EVENTS`, `SOUND_JINGLES`, flow.c, item.c |
| FamiTracker tempo and volume track (Mars, Pomp) | always on in the game ROM (`FLOW_SOUND`) | audio.s; the build checks songs with these on (build.py line 345) |
| Area music, Boss music, title, ready, game over, win, death | audio.yaml | game.c `game_music` |
| Boss frame, Boss title card, Item frame, Ability message | bosses.yaml, items.yaml, text.yaml | game.c, item.c, message.c |
| Ability_Gates, Checkpoints, slide, drift, Environments, hazards | content (see above) | game.c, flow.c, hazard_a.s |
| HUD, Weapon_Meter, Tile_Animation, Game_Hooks | hud.yaml, areas.yaml, hooks.yaml | game.c |
| Message code for a Vertical_Scrolling Room | always on in the game ROM (`GAME`) | message.c |
### Gaps (proposed as work, in this order)
| # | Gap | Today | Proposal | Size |
|---|---|---|---|---|
| 1 | Message_Popup | `--popup` probe ROM only (`-D POPUP`, game.c on SELECT) | Already planned: 15A.2 and 15A.3 put it in the game ROM for the Ability message and the Boss card. Add to 15A.2: `-D POPUP` is removed as a build option; the game ROM links the popup whenever a message or a Boss card exists (content), and `--popup` stays only as the probe's test controls | medium (in 15A) |
| 2 | Sound_Engine features beyond FamiTracker tempo and the volume track (slides, vibrato, arpeggio, release notes, volume slides, duty-cycle, pitch) | not available to any game: a song that needs one is refused | Task 15C.1 (planned): the Build_Tool turns on exactly the features the game's songs need | medium (15C) |
| 3 | Third-party songs in games | the fixtures README forbids copying fixtures into a Game_Project; Mars is allowed in `games/tour` and the arena only | Task 15C.2 (planned): the shared library `assets/audio/` with the license check | small (15C) |
| 4 | Enemy random seed | the arena uses a seed stub (enemy.c line 194); the game ROM uses a fixed seed of 1 | check whether `random_seed` of physics.yaml reaches the game ROM's Enemy randomness; if not, wire it | small |
| 5 | Area_Intro jingle | the tour calls `sound_intro` (the song stops when it ends); the game ROM plays the song with `AUDIO_PLAY_MUSIC` | check by ear and in the harness whether they differ; if they do, the game ROM calls `sound_intro` | small |
| 6 | Arena room pickups (`pickups.txt`, letter Tiles) | arena only (pickup.c, pickup_a.s) | Retire as a stand-in: Placed_Items and Enemy drops in items.yaml do the same job in the game ROM. Keep it in the arena as test code; no port | none |
| 7 | Fast `call_bank` (about 90 against about 160 cycles) | arena only (mmc3.s line 67) | Speed, not a feature: measure in the game ROM (the OAM builder makes about 8 banked calls a frame) and take it if the bytes fit; it helps the cycle carry-overs of task 15 | small |
| 8 | Demo symbol names on game code | `FLOW_SOUND`, `ARENA` (inside oam_build.s), `BOSS_SPRITES` name game ROM code after old demos | Rename when a task touches the file (for example `ARENA` in oam_build.s becomes `POOLS`); no task of its own | none |
Not features (stay as test code): the tour and playtest test controls, the arena status line, the stand-in Tiles and the demo font in chr.s, the PLAYTEST hazard stand-in in collide.s, the `NOTEST` source of oam_build.s, the DEMO palette write, the viewer code. The arena's own shortcuts (unrolled shifts, cached budget checks, its HUD meter only) are variants of features the game ROM has in its general form.
Least sure (checked by name, not by running): the game ROM's Weapon_Meter flash timing against the arena's (hud_a.s `HUD_D_MDUE`); the enemy seed (gap 4); the Area_Intro stop (gap 5).
## Proposed principle (exact wording for approval)
**Requirement 2, new criteria** (requirements/01-engine-and-build.md):
> 10. THE Engine SHALL make every Engine feature available to every Game_Project: THE Build_Tool SHALL include a feature in the game build (`nesbuild build <project> --game`) WHEN the Game_Config or the content of the Game_Project uses it (a key, a Room placement, a song that needs it), and SHALL NOT require a build option or a ROM-specific build symbol to turn a feature on.
>
> 11. THE Build_Tool SHALL keep every other build option for harness and test ROMs only. WHEN a task adds a feature to a test ROM, THE task SHALL also make it available in the game build, enabled by configuration or content, before the task group is done, or SHALL name the later task that does so in tasks.md.
**Design** (design.md, a new short section "Feature gating", next to the Engine and build overview):
> Three kinds of build symbol. (1) Content symbols, set by the Build_Tool from the Game_Project (for example `ITEMS`, `GATES`, `CHECKPOINTS`, `SLIDE`, `DRIFT`, `ENV`, `HOOKS`, the Sound_Engine features of the songs): they keep a game that does not use a feature from paying its bytes, and they are the only way a feature is turned on. (2) The game build symbol `GAME`. (3) Test symbols (`ARENA`, `TOUR`, `PLAYTEST`, `DEMO`, `VIEWER`, `NOTEST` and the probe options): they select harness code, test controls and stand-ins only. A test symbol may also select a faster or smaller variant of a feature for a test ROM, but never the only implementation of it. A ROM-specific symbol on a feature is a defect, recorded in tasks.md with the task that removes it.
**Definition of done** (tasks.md, one new line):
> A feature added by the task is in the game build, turned on by configuration or content (R2.10, R2.11), or a named later task in tasks.md does that.
The pins: R2.10 and R2.11 do not ask that existing demo and test ROMs change. A test ROM keeps its bytes until a task deliberately changes the Engine code it shares, as now.
## Corrections made to tasks.md (factual, from this audit)
The text of 15B and 15C said the game ROM leaves FamiTracker tempo and the volume track off and refuses Pomp and Mars. That was wrong: `--game` implies `FLOW_SOUND`, which turns both on, and the build checks the songs with them on. The sentences were corrected; the tasks keep their scope (15C.1 still turns on the other features, 15C.2 still adds the library).
## Decisions for the user
1. Approve the wording of R2.10, R2.11, the design section and the Definition of done line (or change it).
2. Approve gaps 1 to 8 as listed: gap 1 as an addition to 15A.2; gaps 2 and 3 as planned in 15C; gaps 4, 5 and 7 as one small task (proposed 15D "Game build parity checks"); gap 6 retired; gap 8 done by the tasks that touch the files.

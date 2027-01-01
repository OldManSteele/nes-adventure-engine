# Requirements: NES Adventure Engine (Master Index)

The full requirements are split into the files below. Each requirement keeps its original number, so cross-references such as "Requirement 44, criterion 17" resolve to the file listed here. This file lists where each requirement is; it does not repeat the requirement text.

## Scope

A reusable NES Adventure Engine in C (cc65, MMC3), a host-side Build_Tool that converts a Game_Project (YAML Game_Config, Tiled maps, PNG graphics, FamiStudio audio) into ROM data tables, the Reference_Game "Dust & Iron" (a vertical slice) and the mage game of Milestone 5. Read the glossary first.

## Glossary and introduction

| File | Contents |
|---|---|
| [requirements/00-introduction-and-glossary.md](requirements/00-introduction-and-glossary.md) | Introduction and all defined terms (Engine, Game_Project, HUD_Band, Scroll_Split, and so on) |

## Requirements

| No. | Title | File |
|---|---|---|
| 1 | Engine and Game_Project Separation | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 2 | Game_Project Layout and Build | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 3 | Game_Config File Formats | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 4 | Validation and Error Reporting | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 5 | Deterministic Conversion to ROM Data | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 6 | Build-Time Limit Checks | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 7 | Engine Behavior Archetypes | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 8 | Game_Hooks for Custom C Code | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 9 | Technical Constraints, Metatiles, and Determinism | [requirements/01-engine-and-build.md](requirements/01-engine-and-build.md) |
| 10 | World Map and Room Structure | [requirements/02-world-and-rooms.md](requirements/02-world-and-rooms.md) |
| 11 | Doorways and Room Connections | [requirements/02-world-and-rooms.md](requirements/02-world-and-rooms.md) |
| 12 | Transition_Scroll | [requirements/02-world-and-rooms.md](requirements/02-world-and-rooms.md) |
| 13 | Fade_Transition | [requirements/02-world-and-rooms.md](requirements/02-world-and-rooms.md) |
| 14 | Room Transition Common Rules and Direct_Load | [requirements/02-world-and-rooms.md](requirements/02-world-and-rooms.md) |
| 15 | Player Physics Units, Ranges, and Configuration | [requirements/03-player.md](requirements/03-player.md) |
| 16 | Player Ground Movement and Jumping | [requirements/03-player.md](requirements/03-player.md) |
| 17 | Player Collision and Physics_Step | [requirements/03-player.md](requirements/03-player.md) |
| 18 | Player Ability Movement | [requirements/03-player.md](requirements/03-player.md) |
| 19 | Player Damage, Knockback, Hazards, and Bottomless Pits | [requirements/03-player.md](requirements/03-player.md) |
| 20 | Ladders | [requirements/03-player.md](requirements/03-player.md) |
| 21 | (Removed: swimming and water were dropped from the project.) | [requirements/03-player.md](requirements/03-player.md) |
| 22 | Player State Machine | [requirements/03-player.md](requirements/03-player.md) |
| 23 | Combat System | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 24 | Shared Enemy Parameters | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 25 | Built-In Enemy_Archetypes | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 26 | Enemy Hit Reactions | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 27 | Enemy Runtime State, Enemy Projectiles, and Randomness | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 28 | Game-Defined Custom Enemy_Archetypes | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 29 | Enemy Spawning and Despawning | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 30 | Sprite Budget and Sprite Flicker | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 31 | Enemy and Boss Lifecycle State Machine | [requirements/04-combat-and-enemies.md](requirements/04-combat-and-enemies.md) |
| 32 | Boss Encounters | [requirements/05-bosses.md](requirements/05-bosses.md) |
| 33 | Boss Framework | [requirements/05-bosses.md](requirements/05-bosses.md) |
| 34 | Phase_Runner and Duelist Boss_Archetypes | [requirements/05-bosses.md](requirements/05-bosses.md) |
| 35 | Arena_Hazard and Weak_Point Boss_Archetypes | [requirements/05-bosses.md](requirements/05-bosses.md) |
| 36 | Segmented and Summoner Boss_Archetypes | [requirements/05-bosses.md](requirements/05-bosses.md) |
| 37 | Game-Defined Custom Boss_Archetypes | [requirements/05-bosses.md](requirements/05-bosses.md) |
| 38 | (Removed: Minibosses were dropped from the project.) | [requirements/05-bosses.md](requirements/05-bosses.md) |
| 39 | Ability and Progression System | [requirements/06-progression-items-and-saves.md](requirements/06-progression-items-and-saves.md) |
| 40 | Health and Ammo Resources | [requirements/06-progression-items-and-saves.md](requirements/06-progression-items-and-saves.md) |
| 41 | Items and Item Classification | [requirements/06-progression-items-and-saves.md](requirements/06-progression-items-and-saves.md) |
| 42 | Enemy Drops, Drop Lifetime, and Drop_Eviction | [requirements/06-progression-items-and-saves.md](requirements/06-progression-items-and-saves.md) |
| 43 | Placed_Items, Rewards, and Flag Persistence | [requirements/06-progression-items-and-saves.md](requirements/06-progression-items-and-saves.md) |
| 44 | Checkpoints | [requirements/06-progression-items-and-saves.md](requirements/06-progression-items-and-saves.md) |
| 45 | HUD | [requirements/07-presentation-and-reference-game.md](requirements/07-presentation-and-reference-game.md) |
| 46 | Audio | [requirements/07-presentation-and-reference-game.md](requirements/07-presentation-and-reference-game.md) |
| 47 | Text and Starting State | [requirements/07-presentation-and-reference-game.md](requirements/07-presentation-and-reference-game.md) |
| 48 | Reference Game Project "Dust & Iron" (vertical slice only) | [requirements/07-presentation-and-reference-game.md](requirements/07-presentation-and-reference-game.md) |
| 49 | Emulator Test Harness and Real Hardware Testing | [requirements/08-verification-and-milestones.md](requirements/08-verification-and-milestones.md) |
| 50 | Delivery Milestones and Vertical Slice | [requirements/08-verification-and-milestones.md](requirements/08-verification-and-milestones.md) |
| 51 | Game Flow, Lives, and Respawn | [requirements/08-verification-and-milestones.md](requirements/08-verification-and-milestones.md) |
| 54 | Drifting Metatiles | [requirements/02-world-and-rooms.md](requirements/02-world-and-rooms.md) |
| 56 | Mana and spells | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 57 | Levitate | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 58 | Lights and unlit rooms | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 59 | Study rooms and teleport | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 60 | Freezing | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 61 | The Fireball Archetype | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 62 | Splash damage and the Player | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 63 | Weak walls | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 64 | Stun spells | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |
| 65 | Moving platforms | [requirements/09-mage-game-features.md](requirements/09-mage-game-features.md) |

## Related documents

| File | Contents |
|---|---|
| [ram-budget.md](ram-budget.md) | Rough RAM budget and allocation policy for the 2 KB limit (input to Requirement 9, criterion 26) |
| [design.md](design.md) | Design index: overview, key decisions, issues found (section 11), decision record (section 12), requirement coverage matrix (section 13), and the map of the design parts |
| [design/](design/) | Six design parts: architecture and build, runtime and video, player and world, combat and bosses, progression and presentation, verification |
| [milestones.md](milestones.md) | Delivery milestones of Requirement 50 |
| [tasks.md](tasks.md) | Implementation plan ordered by milestone, with requirement and design references per task |

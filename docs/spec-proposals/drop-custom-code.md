# Drop game-written custom code
Status: decided by the user (2026-12). Applied in tasks.md: tasks 16.4 and 17.7 deleted; 16.5, 17.8, 20.1, 25.1 and 25.2 trimmed; the removal itself is part of task 15G (15G.1 the spec, 15G.2 the code and the tests); design 1.3 no longer lists `HOOKS`.
## What is dropped
- The Game_Hooks (R8, built in task 13.6): `config/hooks.yaml`, `hooks/*.c`, the `--hooks` build option, the `HOOKS` symbol, the generated hook table, about 20 call sites (physics.s, combat.s, flow.c, item.c, boss.c, game.c), and the projects `games/game_hooks` and `games/hook_demo` with their tests.
- The Custom_Enemy_Archetypes and Custom_Boss_Archetypes (R28, R37, the custom criteria of R7 and R31, R8.7, the Archetypes_File), not built yet: tasks 16.4 and 17.7.
## Why
The user's goal is a game made of config files only (R2.10). Game-written C cannot be checked by the Build_Tool (cycle budget, bank rules such as `HOOK_BANK = 0`, determinism), and the custom Archetypes were one of the largest pieces of Milestone 3. The ROM saving is small: a ROM without `hooks.yaml` already compiles the call sites empty.
## What it costs
A behavior that the config cannot express (a unique Boss pattern, a puzzle rule, a special win condition) becomes an Engine feature with a config key, built by a task.
## Effect on ROMs
The template, dust_and_iron and every ROM without `hooks.yaml` should keep their bytes (15G.2 proves it with the pins). The `--hooks` ROMs and the two hook projects are removed.

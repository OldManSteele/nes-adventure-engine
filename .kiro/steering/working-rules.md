---
inclusion: always
---

# Working rules for this repository

## Git
- Never run a git command without the user's approval of that exact command, in the moment, every time. This includes read-only commands such as git status, git diff, git log and git check-ignore.
- Show the exact command and wait for a yes. A yes to one command does not approve the next one. If the user says "run the git commands" for a commit, that approves the status, add, commit and push for that commit only.
- Stage files by name, never `git add -A` or `git add .`. Run git commands one after another, never in parallel.
- Every sub-agent prompt must say: do not run any git command at all, not even read-only ones.
- Commit and push once per task, after the user approves.

## Tests
- Never run a single command that may take more than 5 minutes without the user's permission.
- Sub-agents never run `scripts/ci.sh` or the full suite. They run only new and directly affected tests, selected with pytest -k or test ids, with `pytest -q --timeout=N` (pytest-timeout is pinned as a dev dependency; never set a default timeout, because the long tests run for up to about 21 minutes), and they list the long tests the user's full run must cover.
- Known long tests: the two 50-sequence tests in test_horizontal_room.py and test_vertical_room.py (about 18 to 21 minutes each), the two soaks in test_soak.py (about 17 to 21 minutes each). The full suite takes about 1.5 hours.
- The user runs the full suite manually at the end of each major task. Give the user the command; it writes a log under build/ci-logs/ (for example `cd /Users/jeff.steele/nes-adventure-engine && mkdir -p build/ci-logs && { date; caffeinate -i env PYTEST_ARGS='-rfEs --durations=40 --junitxml=build/ci-logs/junit-<name>.xml' sh scripts/ci.sh; echo "EXIT CODE: $?"; date; } > build/ci-logs/ci-<name>.log 2>&1`). Do not change repository files while the user's run is in progress.
- No test may be skipped, disabled, loosened or parked as xfail to make a run pass; follow the Definition of done in .kiro/specs/nes-adventure-engine/tasks.md.

## Spec documents
- Sub-agents do not edit requirements, design.md, design/*.md or milestones.md unless the user has approved the exact change; they put proposals in the task's notes or report them as decisions for the user.
- Sub-agents do not change task checkboxes in tasks.md; the orchestrator does that.

## Hardware
- The user's hardware: NTSC NES front-loader (NES-001) and an Everdrive N8 Pro flash cartridge (its MMC3 is an FPGA mapper core, not a real MMC3 chip).
- The demo ROM for hardware tests is built with `.venv/bin/python -m nesbuild build-demo --out build/demo` and run in the Mesen GUI with `tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/demo/demo.nes`. The checklist is test_harness/hardware/checklist.md.

## Where we left off (update or remove this section when task 5 closes)
- Tasks 1 to 4 are complete and committed. Everything up to the hand-off is committed and pushed to main.
- Task 5 (Checkpoint: spike gate) is in progress. The non-hardware work is done: test and demo variables are in their own segments; DR5, DR6 and DR9 are recorded; DPCM is known limitation 15; the per-song worst-tick limit is 3,700 cycles. Notes: docs/task-guides/task-05/notes-dr5-dr6.md and notes-real-song.md.
- Waiting for the user's NES run: rebuild the demo (SHA-256 should start with cfdda2f5), then work through the checklist on the NES-001 and Everdrive N8 Pro. The Mesen pre-check of H1 to H9 passed (user, 2026-12-03). After the hardware run: fill in the results file (draft: docs/task-guides/task-05/draft-results.md), apply the wording of draft-design-wording.md to DR1, DR2, DR7 and DR9 and design section 11 item 1 (each edit needs the user's approval), turn draft-README.md into README.md, then the user runs the full suite to close task 5.
- Full suite after the harness fix (log build/ci-logs/ci-task5b.log, 2026-12-03): 1181 passed, 0 failed, exit code 0, 50 minutes, spike ROM hash 9bc2a1a7... unchanged. The earlier run (ci-task5.log) had one failure, a software stack peak of 256 read at the end of a run between the two writes of sp; fixed in test_harness/lua/lib.lua (settle_pending) with new tests in test_limits.py.
- Spec changes approved by the user on 2026-12-03: (1) sprite pipeline: glossary terms, R3.9 to R3.15, R5.11 to R5.14, R30.24 to R30.26, Duelist wording, design 6.1, 6.5 and new 6.6, tasks 6.3, 7.3, new 7.8 (the old 7.8 group check is now 7.9), 13.3, 24.1; (2) physics: instant start, stop and air control by default (R15.6, Reference_Game R48.31), Enemy gravity override (R24.5, R24.21, R24.22), Boss and Miniboss override (R33.17), Hopper jump velocity (R25.36), Player hitbox moved into the Player's Sprite_Definition (R3.9, R3.15, R15, R48.43); (3) projectiles.yaml with its own definition, hitbox collision, area damage square and its own gravity in 1/16 units (R23.24 to R23.26), Item pickup by hitbox overlap (R41.7). Open: the 64/192 Tile split of the sprite CHR is a proposal (design 6.6); the optional muzzle offset for Enemy shots was not added.
- Game flow spec approved and committed on 2026-12-03 (eec6acc; proposal in docs/spec-proposals/game-flow.md): new Requirement 51 (title screen with New Game and Continue, 15 s idle then Story_Scroll, Ready_Screen, 3 lives with extra life Items, Game Over back to the title, "Erase saved game?" prompt). A death no longer reverts the world: flags, Abilities and the minimap stay, Health is full, Ammo is unchanged, and the Player returns to the last Checkpoint (R40.2, R32.6, R44.17, R44.21 replaced). A Miniboss seals the Room when it first appears on screen (R38.6). A Boss Room holds only its Boss (R32.9). New task 12.4 (the old 12.4 group check is now 12.5). Two Save_Slots stay as the crash-safe pair; the 3-save idea was dropped. Spec commits: 4e078ea (sprites, physics, projectiles) and eec6acc (game flow).
- Room transition spec changes committed on 2026-12-03 (21d4db9): a Horizontal_Scrolling Room has only left and right Doorways and a Vertical_Scrolling Room only up and down Doorways; they connect only through a Non_Scrolling Room, which may also sit between Rooms of the same kind (a save Room) (R11.6, R11.7, R48.45). Every Area change is a Fade_Transition with an Area_Intro: fade out, Area name and intro jingle for 3 s (configurable), fade in with the new Area music, the entry as a Checkpoint (R11.8, R13.6 to R13.9, R48.46). Respawn, New Game and Continue fade out, show the Ready screen, then fade in, with no Area intro (R51.5, R51.10, R51.16). After any transition the Player is standing with zero velocity, or still climbing if the entry has a ladder (R14.23). Scroll speed unchanged (default 4 px per frame, 64 frames sideways, 52 vertically).
- Assumptions to confirm: the outgoing Area music plays on during the fade-out and stops when the screen is black; one shared Area intro jingle with an optional override per Area (R13.6, R46.1).
- REVISIT LATER (user wants these discussed again): shared resource pools such as mana (the user likes the idea), defensive items such as shields and reflect, lingering fire, projectiles that pass through enemies, proximity mines, beam weapons, and stun weapons (forbidden by R23.7). Weapon and HUD proposal is in docs/spec-proposals/hud-and-weapons.md, waiting for the user's approval; it now includes projectile motions (straight, arc, homing), spread, melee plus projectile hybrids, the full-screen blast and the grapple (Grapple_Point) special items.
- Open spec items: add the game flow RAM rows (about 10 bytes) to ram-budget.md when task 12.4 is built; the optional muzzle offset for Enemy shots was not added; Boss and Miniboss intros are still to be discussed; tasks.md fails the Kiro template check (no Task Dependency Graph section) and the user chose to leave it; check GitHub Actions for the push of eec6acc.
- Done: GitHub Actions is green (Linux FamiStudio conversion tests pass); the CC0 license of the SketchyLogic pack is confirmed and recorded in its SOURCE.md.
- Also open: decide whether to add multiple music banks to task 7.4 now or wait for real songs.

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
- The user handles their own screen testing. Do not write requirements, tasks or checklist items that depend on a particular number of screens.
- The user's hardware: NTSC NES front-loader (NES-001) and a flash cartridge (its MMC3 is an FPGA mapper core, not a real MMC3 chip).
- The demo ROM for hardware tests is built with `.venv/bin/python -m nesbuild build-demo --out build/demo` and run in the Mesen GUI with `tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/demo/demo.nes`. The checklist is test_harness/hardware/checklist.md.
- Playable ROMs for Mesen: the 8.7 hub demo `.venv/bin/python -m nesbuild build games/template --playtest` (build/template-playtest/template-playtest.nes); the tour `.venv/bin/python -m nesbuild build games/tour --tour` (build/tour-tour/tour-tour.nes); the random tours `games/tour_r1` to `tour_r3` the same way (build/tour_rN-tour/tour_rN-tour.nes). Open with `tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen --doNotSaveSettings <rom>`.
- Never open the Mesen GUI (the window) yourself. Run ROMs headless only, through the test harness (`harness.run_rom` with a Lua script; screenshots with `emu.takeScreenshot()`), and give the user the Mesen command to run.

## Working with the user
- Whenever a task produces or changes a playable ROM, the final report must give the exact command to build it and run it in Mesen (one copy-paste line, with `cd /Users/jeff.steele/nes-adventure-engine &&`), plus the controls in one line. Every task guide for such a ROM carries the same command. Every sub-agent prompt that builds a playable ROM must ask for the command in its report.
- Do not raise these as open items or reminders: checking GitHub Actions (the user checks and reports problems), the git approval rule (it is expected, not an action), the user's full-suite runs (the user knows when to run them), cartridge or hardware runs and re-running the demo on hardware (the user's own decision and testing), and the fact that the user is still play-testing vertical transitions.
- The user wants no open items left at the end of a task: every item is done, decided, deferred to a named later task (with a bullet in that task in tasks.md), or the user's own testing.
- Keep every generated ROM isolated: a new demo gets its own Game_Project and build option, and the existing ROMs stay byte-identical unless a deliberate Engine change forces a new pin (say so).
- Orchestrator notes: large sub-agent prompts stalled (task 9.4 three times); split big tasks into parts and ask for short reads. To re-dispatch a spec task, set it to not_started and then in_progress (wait for the result) before invoking the sub-agent. Sub-agents ran `git --version` three times despite the rule; write "nothing starting with git" in every prompt.
- Task documentation follows the format of the previous tasks. Before writing or dispatching any doc for a task, read the matching files of the last finished task (for example task 10.4) and copy their structure, headings, tables, file names and locations: the plain guide in docs/task-guides/task-N/, the technical notes in docs/engineering-notes/task-N/ (a "Verify item to test" table first, then Built, then "Long tests for the user's full run"), the plan in docs/maintainer-notes/task-N/, the decisions in docs/spec-proposals/. Update the task README of the group. Every worker prompt names the previous files to copy the format from.

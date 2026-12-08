# Task 1 technical notes: repository, toolchain and CI skeleton
Plain guide: [../../task-guides/task-01/README.md](../../task-guides/task-01/README.md)

This guide explains task 1 of the NES Adventure Engine spec. You do not need to know anything about the NES, C or build tools. Each of the three parts has its own guide. This page gives the overview and the terms they share.

## What this task is for

The project will make a game that runs on the Nintendo Entertainment System (NES). Before any game code exists, we need three things. A tidy folder structure. A build that turns source code into a game file and gives the same file every time. A robot that checks this automatically on every change. Task 1 builds that base. It comes first because every later task depends on it: if the build is flaky or the memory layout is wrong, everything built on top breaks in confusing ways. Task 1 also builds a tiny "spike" ROM (a throw-away test game) to prove the hardest hardware trick works early.

## Glossary

Each part guide repeats the terms it needs. These are the ones used by more than one part.

| Term | Plain meaning |
|---|---|
| **NES** | The 1980s Nintendo console we are making a game for. |
| **ROM** | The game as a single file, like a cartridge's contents. The console only reads it. |
| **Spike ROM** | A small throw-away ROM built only to test an idea early. |
| **Emulator** | A program that pretends to be a NES. We use **Mesen**. |
| **Headless** | Running without a window, so scripts and robots can use it. |
| **cc65** | A free set of tools that turns C code into NES machine code. It includes `cc65` (compiler), `ca65` (assembler) and `ld65` (linker). |
| **Build tool (`nesbuild`)** | Our own Python command-line program that builds the ROM and checks the tools. |
| **Virtualenv (venv)** | A private folder of Python packages for this project, so it does not touch the rest of your computer. |
| **Pinned version** | An exact tool version we require, so everyone builds with the same tools. |
| **Deterministic / reproducible build** | Building the same source twice gives byte-for-byte the same file. We check this with a hash (a short fingerprint of a file). |
| **CI (continuous integration)** | A robot that runs the build and tests on every change and reports pass or fail. We use GitHub Actions. |

## The parts

| Part | Guide | One line |
|---|---|---|
| 1.1 | [Repository layout and pinned tools](1.1-repository-layout.md) | Folders, exact tool versions, `nesbuild versions` and `setup-tools`. |
| 1.2 | [The ld65 config for MMC3](1.2-ld65-mmc3-config.md) | How the ROM is laid out in swappable banks, and the spike ROM that proves bank switching is safe. |
| 1.3 | [CI job and double-build check](1.3-ci-determinism-check.md) | A robot that builds the ROM twice and compares fingerprints. |

## How the parts fit together

1. 1.1 gives the folders and says which tool versions are allowed. `nesbuild` refuses to build if the installed tools differ.
2. 1.2 supplies the content that gets built: the linker config, the header and the spike program, all under `engine/`. `nesbuild build-spike` turns them into `spike.nes`.
3. 1.3 builds that ROM twice and compares hashes, and runs everything from one script, `scripts/ci.sh`, both on your laptop and on GitHub Actions.

## How to run everything

From the repository root:

```sh
python3 -m venv .venv
.venv/bin/pip install -e "build_tool[dev]"
.venv/bin/nesbuild setup-tools    # downloads and checks Mesen
.venv/bin/nesbuild versions       # shows pinned vs installed versions
sh scripts/ci.sh                  # runs everything CI runs, plus the emulator tests locally
```

You also need cc65 2.19 installed (macOS: `brew install cc65`; Ubuntu: `sudo apt-get install cc65`).

A passing `scripts/ci.sh` ends with pytest reporting all tests passed, then `deterministic: sha256 <64 hex characters>`, and exits with code 0. Details are in the part guides.

## Open items and not verified

1. **Emulator tests do not run on Linux CI.** Headless Mesen 2.1.1 prints nothing on the Ubuntu runner. The cause is unknown. Requirement R49.10 needs them in CI. See [1.3](1.3-ci-determinism-check.md).
2. **The timestamp check from the 1.3 Verify line has not been done on the real CI job.** See [1.3](1.3-ci-determinism-check.md).
3. Parent task 1 is still marked in progress in `tasks.md` because of these two items.

## What was not verified when these guides were written

The text was written from the files in the repository (`tasks.md`, `scripts/ci.sh`, `.github/workflows/ci.yml`, `tools.toml`, `engine/cfg/mmc3_spike.cfg`, `engine/src/header.s`, `build_tool/`, the tests). I read them but did not re-run the build or the tests while writing. Test counts and the stress-test numbers (41,000 switches, 0 and 32 errors) are copied from `tasks.md` and the earlier guide.

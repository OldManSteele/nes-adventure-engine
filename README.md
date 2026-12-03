# NES Adventure Engine

A reusable adventure engine for the NES (C, cc65, MMC3) with a host-side Build_Tool.
The specification lives in `.kiro/specs/nes-adventure-engine/` (requirements, design, tasks).

## Layout

| Directory | Contents |
|---|---|
| `engine/` | Engine sources, headers, linker config, Schemas, documentation |
| `build_tool/` | Python Build_Tool (`nesbuild`) and its host tests |
| `test_harness/` | Mesen Lua scripts, input recordings, harness tests, hardware checklist |
| `games/` | Game_Projects: `template/` and `dust_and_iron/` |

## Setup

```sh
python3 -m venv .venv
.venv/bin/pip install -e build_tool[dev]
.venv/bin/nesbuild setup-tools  # downloads the pinned Mesen build, the FamiStudio application and the .NET 8 runtime into tools/ and checks their checksums
.venv/bin/nesbuild versions     # prints pinned and installed tool versions
.venv/bin/pytest build_tool test_harness/tests   # host tests and emulator tests
sh scripts/ci.sh                # everything CI runs
.venv/bin/nesbuild build-demo   # the demo ROM for the hardware test: build/demo/demo.nes (task 4.5, test_harness/hardware/checklist.md)
```

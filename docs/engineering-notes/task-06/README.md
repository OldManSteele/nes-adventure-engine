# Task 6 technical notes: the Build_Tool foundation
Plain guide: [../../task-guides/task-06/README.md](../../task-guides/task-06/README.md)

## What this task is for

Task 6 builds the first half of the Build_Tool: the Python program that reads a game's config files and Tiled maps and reports every mistake in them with the file, the line and the field. It makes no ROM content yet. Tasks 7 and later add the stages that turn the data into a ROM (R1.5, R2.3, R2.6, R2.7, R3.1 to R3.4, R4.1 to R4.5).

## Glossary

| Term | Plain meaning |
|---|---|
| **Build_Tool** | The Python package `nesbuild` (in `build_tool/`). One command builds the game. |
| **Stage** | One step of the build. The runner stops at the first failing stage and names it. |
| **Config_Error** | A message that names the file, the line, the field path, the expected value and the value found. |
| **Schema** | The rules for one kind of config file (game, enemies, areas and so on). |
| **Tiled map** | A Room drawn in the Tiled editor and saved as JSON. |
| **Round trip** | Read a file, write it back, read again. Nothing may change. |
| **Coverage** | The share of code lines the tests ran. |

## The parts

| Sub-task | Result | Guide |
|---|---|---|
| 6.1 | The `nesbuild` package, the single build command, the stage runner. Output goes to `build/<project>/`; the Engine directory is never changed. | [6.1-build-command.md](6.1-build-command.md) |
| 6.2 | YAML, JSON and Tiled loaders that report syntax and shape errors with file and line. All errors of a stage are collected before exit, and no ROM is written after any error. | [6.2-yaml-and-tiled-loaders.md](6.2-yaml-and-tiled-loaders.md) |
| 6.3 | Schemas for every file type the slice needs, reference resolution, duplicate detection (both files named) and Archetype parameter defaults. | [6.3-schemas-and-validation.md](6.3-schemas-and-validation.md) |
| 6.4 | Hypothesis round-trip tests for YAML (P1) and Tiled (P2), 200 examples each, plus the exact-text error tests. | [6.4-roundtrip-tests.md](6.4-roundtrip-tests.md) |
| 6.5 | Group check: coverage of the loaders and validator measured at 96 percent overall, each module from 94 to 99 percent. | [6.5-group-check.md](6.5-group-check.md) |

## Coverage at the group check

| Module | Coverage |
|---|---|
| `yamlload.py` | 94% |
| `jsonload.py` | 97% |
| `tiledload.py` | 96% |
| `schema.py` | 95% |
| `validate.py` | 99% |
| `diagnostics.py` | 96% |

These come from a partial run of 456 Build_Tool tests. The group check closes when the full run below exits with code 0 and its coverage lines show 90 percent or more for these modules.

## How the parts fit together

Not written yet.

## How to run everything

```sh
cd /Users/jeff.steele/nes-adventure-engine && mkdir -p build/ci-logs && { date; caffeinate -i env PYTEST_ARGS='-rfEs --durations=40 --junitxml=build/ci-logs/junit-task6.xml' sh scripts/ci.sh; echo "EXIT CODE: $?"; date; } > build/ci-logs/ci-task6.log 2>&1
```
It takes about 1.5 hours. Do not change repository files while it runs. To run only the Build_Tool tests for a quick check:
```sh
.venv/bin/python -m pytest build_tool/tests -q --timeout=600 -p no:cacheprovider
```

## Open items and not verified

* Task 7.2 adds the checks for R4.6 (Metatile index outside the Metatile_Table) and R4.7 (Room size outside the Room_Type range), with their tests.
* Task 16 adds the remaining validation (reachability, gates, Limit_Report checks, remaining rules).

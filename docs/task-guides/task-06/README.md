# Task 6: The Build_Tool foundation
## Overview
- Builds the first half of the Build_Tool, the program that turns a game folder into a game file.
- Reads a game's config files and Tiled maps.
- Reports every mistake with the file, the line, the field, what was expected and what was found.
- Checks names, references, duplicates and defaults against Schemas.
- Makes no game file content yet. Later tasks add the steps that do.
## Description
A game author writes config files and draws Rooms in the Tiled editor. Task 6 teaches the Build_Tool to read those files and to say clearly what is wrong with them. Tasks 7 and later add the steps that turn the data into a game file.

The parts build on each other:
1. [6.1 The build command and the stage runner](6.1-build-command.md). One command builds a game. The build is a list of named steps that stop at the first failure. The Engine code is never changed.
2. [6.2 Readers for game files and Tiled maps](6.2-yaml-and-tiled-loaders.md). The YAML and Tiled readers report syntax and shape errors with file and line. All errors of a step are collected, and no game file is written after any error.
3. [6.3 Schemas, references, duplicates and defaults](6.3-schemas-and-validation.md). A Schema for every config file kind checks fields, names and duplicates, and fills in the default settings of each Archetype.
4. [6.4 Round-trip tests](6.4-roundtrip-tests.md). Tests with many invented inputs prove that writing a file and reading it again loses nothing, and the exact error texts are tested.
5. [6.5 Group check](6.5-group-check.md). The full test run, with coverage of the readers and checkers measured above the bar for every module.

6.1 provides the build command and the steps. 6.2 fills the load step with readers. 6.3 adds the checks that need the meaning of the data. 6.4 and 6.5 test all of it. The result is that a mistake in any config file or map produces one precise message, and a build with a mistake produces no game file.

The group check closes when the full test run ends with a success result and the coverage of the six reader and checker modules meets the bar. The user runs the full suite, which takes about an hour and a half.

Some things are not done yet. Task 7.2 adds the checks for Metatile numbers outside the Metatile table and for Room sizes outside the range of their Room type, with tests. Task 16 adds the remaining checks: reachability, gates, Limit_Report checks and the other rules.

Terms used in these guides are in [glossary.md](glossary.md) and [../glossary.md](../glossary.md).

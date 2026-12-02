# FamiStudio sound engine (vendored, unmodified)

This directory holds the ca65 sound engine of FamiStudio, copied byte for byte from the FamiStudio source tree.
Nothing in it may be edited. `tools.toml` pins the checksums below, and `nesbuild versions`, `nesbuild build-spike` and the
test `build_tool/tests/test_famistudio_pin.py` fail when a file differs.

| Item | Value |
|---|---|
| Project | https://github.com/BleuBleu/FamiStudio |
| Version | 4.5.4 (release https://github.com/BleuBleu/FamiStudio/releases/tag/4.5.4, published 2026-11-12, not a pre-release) |
| Source tag | `4.5.4`, commit `07b8c22c6c84e568ee405301737056fd53998ca5` |
| Source folder | `SoundEngine/` of the tag (not the application zip) |
| License | MIT, copyright (c) 2019 BleuBleu. The `LICENSE` file here is the repository's root `LICENSE` at the tag. |

| File | Source URL | SHA-256 |
|---|---|---|
| `LICENSE` | https://raw.githubusercontent.com/BleuBleu/FamiStudio/4.5.4/LICENSE | `5e3b4767eb00d525a783f678d7a8cf3c71a7fc33de218bbcfd84abf76a2b8106` |
| `famistudio_ca65.s` | https://raw.githubusercontent.com/BleuBleu/FamiStudio/4.5.4/SoundEngine/famistudio_ca65.s | `e126a8f32b6c879d6ce29b39bcedf2b23c5e03419aec80357f3497739dbd71fe` |
| `NoteTables/famistudio_note_table_lsb.bin` | https://raw.githubusercontent.com/BleuBleu/FamiStudio/4.5.4/SoundEngine/NoteTables/famistudio_note_table_lsb.bin | `b917b0ebbe96945bbf6237bf2c59c9d1cf35f64e4e8183bece0f45d32486ee41` |
| `NoteTables/famistudio_note_table_msb.bin` | https://raw.githubusercontent.com/BleuBleu/FamiStudio/4.5.4/SoundEngine/NoteTables/famistudio_note_table_msb.bin | `b52e4924c607af3369e3de8da5ea9001dc013e67b515d3b3b09dab17601169fb` |

Notes:

- The two note tables are the NTSC tables that `famistudio_ca65.s` pulls in with `.incbin "NoteTables/..."`. The PAL tables and the expansion
  audio tables are not vendored, because the Engine builds the NTSC configuration without expansion audio (see
  `engine/src/audio.s`). A PAL build would vendor them and extend the pin.
- The header comment of `famistudio_ca65.s` at the tag still says "4.5.0". The file is the one that the 4.5.4 tag contains.
- The header of `famistudio_ca65.s` carries its own short copying notice (the engine is a heavily modified FamiTone2). The
  repository `LICENSE` (MIT) is the license that FamiStudio publishes for the source tree.
- The Engine includes the file through `engine/src/audio.s`, which sets the configuration (`FAMISTUDIO_CFG_*`, `FAMISTUDIO_USE_*`) before the include.
  Build flags: `ca65 -I engine/third_party/famistudio --bin-include-dir engine/third_party/famistudio`.
- `.gitattributes` at the repository root marks `engine/third_party/**` as `-text`, so no checkout converts line endings and the checksums hold on every platform.
- The FamiStudio application (needed by task 3.2 only) is pinned separately in `tools.toml`, `[famistudio.app.*]`, and downloaded by `nesbuild setup-tools`.

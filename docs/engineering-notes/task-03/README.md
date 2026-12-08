# Task 3 technical notes: the audio spike
Plain guide: [../../task-guides/task-03/README.md](../../task-guides/task-03/README.md)

## What this task is for

Task 3 is the third part of Milestone 1 (the technical spike, R50.2). It proves that the ROM can play FamiStudio music and sound effects from the NMI without breaking the picture work of task 2, and that music written in FamiStudio can be built into the ROM the same way every time.

## Glossary

| Term | Plain meaning |
|---|---|
| **APU** | The NES sound chip, written through registers `$4000`-`$4017`. |
| **Sound_Engine** | The FamiStudio 4.5.4 sound engine (vendored, unchanged) plus our glue in `engine/src/audio.s`. |
| **Tick** | One run of `famistudio_update`, once per NMI. |
| **Music bank** | Bank 5, mapped at `$A000` while the engine runs. |
| **Text export** | The `.txt` file that FamiStudio saves; the input of the Build_Tool for music. |
| **Command line** | FamiStudio run without a window: it converts a text export into engine data. Needs the .NET 8 runtime. |
| **Feature flag** | A `FAMISTUDIO_USE_...` define in `audio.s`. A song that needs one that is off crashes, so the build checks it. |
| **`cli`** | The instruction that clears the CPU's I flag, so IRQs are taken again. The NMI executes it after its PPU work, before the sound update (DR9). |

## The parts

| Sub-task | Guide |
|---|---|
| 3.1 | [the FamiStudio sound engine in the NMI](3.1-famistudio-sound-engine.md) |
| 3.2 | [how music gets from FamiStudio into the ROM](3.2-audio-conversion-method.md) |

## How the parts fit together

1. [3.1 The FamiStudio sound engine in the NMI](3.1-famistudio-sound-engine.md): pins FamiStudio 4.5.4, vendors its ca65 engine with checksums, links it into the fixed bank, runs it last in the NMI with the music bank mapped and restored, plays a hand-written song and effect, and measures cost and memory.
2. [3.2 The audio conversion method](3.2-audio-conversion-method.md): decides how text exports become engine data (DR3: the FamiStudio command line, called by the Build_Tool), pins the .NET runtime it needs, checks a song's features against `audio.s`, measures the cost with a converted song, and lets the split IRQ interrupt the sound update (DR9).

```
spike_sample.txt --(dotnet FamiStudio.dll ... famistudio-asm-export / -sfx-export)--> music.s, sfx.s
      --(feature check against audio.s)--> bank 5 --(NMI: map bank 5, famistudio_update, restore)--> APU
```

## How to run everything

```sh
.venv/bin/python -m nesbuild setup-tools
.venv/bin/python -m pytest -q build_tool/tests/test_famistudio_pin.py build_tool/tests/test_audio_convert.py
.venv/bin/python -m pytest -q test_harness/tests/test_audio.py test_harness/tests/test_audio_converted_song.py   # about 3 minutes
```

## Open items and not verified

* **DR9 changed in task 3.2.** The converted song's loop tick costs 3,437 cycles (3,629 with two effects), and with IRQs masked for the whole NMI it left 53 cycles before the split IRQ. The NMI now does its PPU work with IRQs masked, then `cli`, then the sound update, which the split IRQ may interrupt. The update's budget is the frame (the worst NMI leaves 23,958 of 29,780 cycles). Confirm on hardware at checkpoint 5. See the 3.2 guide.
* **Linux:** the conversion and the emulator tests have not run on Linux.
* **Real hardware:** not verified (checkpoint 5).
* **The effect priority rule (R46.9) and the jingle pause (R46.5)** are not built (3.1).
* **The default spike build plays the hand-written song;** the converted song is built by the tests.

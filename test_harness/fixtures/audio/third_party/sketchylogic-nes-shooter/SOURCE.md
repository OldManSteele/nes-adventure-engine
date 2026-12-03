# NES Shooter Music (5 tracks, 3 jingles)
Third-party test fixtures. Not shipped. The `.ftm` originals are unchanged; the `.txt` files are modified works derived from them (below).
| Field | Value |
|---|---|
| Title | NES Shooter Music (5 tracks, 3 jingles) |
| Author | SketchyLogic |
| Source | https://opengameart.org/content/nes-shooter-music-5-tracks-3-jingles |
| License | CC0 1.0 (public domain dedication) |
| License evidence | OpenGameArt's collection credits file. Confirmed as CC0 by the user on the page above, 2026-12-03. |
| Format | FamiTracker 0.4.6 modules (`.ftm`, version `$0440`) |
| Modifications | The originals: none. Four derived files (2A03-only copies of Mars and Mercury), see "Derived files" |
## Files
| File | Kind |
|---|---|
| `Mars.ftm` | track |
| `Mercury.ftm` | track |
The pack has 5 tracks and 3 jingles. Only Mercury and Mars are kept here, as the sources of the 2A03-only derived copies used by the tests. The others are VRC6-only and can be downloaded again from the source URL above.

`FTM.zip` (the download of the pack) is kept next to these files by the user if wanted; zip files under `test_harness/fixtures/` are git-ignored.
## Derived files (modified works)
All eight tracks of the pack use the VRC6 expansion chip, which an MMC3 board cannot play (R49.18). For the task 5 measurements, two
tracks were reduced to the 2A03 channels. The CC0 dedication allows modification. These files are modified works by the project, derived
from the CC0 originals on 2026-12-03, and are test input only.
| File | Derived from | How |
|---|---|---|
| `mercury-2a03.txt` | `Mercury.ftm` | FamiStudio text export, VRC6 channels and VRC6 instruments removed by `build_tool/nesbuild/strip_expansion.py` (`Expansions` attribute removed) |
| `mercury-2a03-nodpcm.txt` | `Mercury.ftm` | as `mercury-2a03.txt`, and also the DPCM channel, the DPCM samples and the DPCM-only instrument, by `strip_expansion.py --no-dpcm` |
| `mars-2a03.txt` | `Mars.ftm` | VRC6 channels and VRC6 instruments removed by `strip_expansion.py` |
| `mars-2a03-nodpcm.txt` | `Mars.ftm` | VRC6 and DPCM removed by `strip_expansion.py --no-dpcm` |
To reproduce (from the repository root, with the pinned FamiStudio 4.5.4 and .NET runtime of `python -m nesbuild setup-tools`):
```sh
export DOTNET_ROOT=$PWD/tools/dotnet/darwin-arm64
FS="tools/dotnet/darwin-arm64/dotnet tools/famistudio/darwin-arm64/FamiStudio.app/Contents/MacOS/FamiStudio.dll"
P=test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter
$FS $P/Mercury.ftm famistudio-txt-export /tmp/Mercury.txt
.venv/bin/python -m nesbuild.strip_expansion /tmp/Mercury.txt $P/mercury-2a03.txt
.venv/bin/python -m nesbuild.strip_expansion /tmp/Mercury.txt $P/mercury-2a03-nodpcm.txt --no-dpcm
# the same for Mars.ftm -> mars-2a03.txt and mars-2a03-nodpcm.txt
```
Everything on the 2A03 channels (Square1, Square2, Triangle, Noise and, in the files without `-nodpcm`, DPCM) is unchanged: the script
copies those lines byte for byte. `test_harness/tests/test_audio_real_song.py` checks that the stored files are exactly what the script
makes from the originals, and the SHA-256 of `Mercury.ftm` and `Mars.ftm`.

"""Helper of the ROM build tests (task 7.9): a complete Game_Project that builds a ROM, made from the `valid_game` fixture.
The fixture's own Rooms are too small for a real Room (the Room sizes are checked by the pipeline stage), so the Rooms, the Doorway and
Door connections, the Area graphics PNG and the Area palette come from the generator of test_determinism.py (`FIXED`)."""
from __future__ import annotations

from pathlib import Path

from test_determinism import FIXED, write_project

ROM_NAME = "sample_game"            # the `id` of the fixture's game.yaml: the ROM is build/<project>/sample_game.nes


def write_rom_project(root: Path, **spec) -> Path:
    """Write the project under `root` (the directory is `root`) and return it."""
    return write_project(Path(root), {**FIXED, **spec}, 0, scramble=False)

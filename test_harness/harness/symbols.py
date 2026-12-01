"""Symbol lookup from the ld65 label file (-Ln). The Build_Tool writes this file with the ROM (R49.4)."""

from __future__ import annotations

import re
from pathlib import Path


def load_symbols(label_file: Path) -> dict[str, int]:
    """Return {name: address}. C symbols carry a leading underscore; both spellings are provided."""
    symbols: dict[str, int] = {}
    for line in Path(label_file).read_text().splitlines():
        m = re.match(r"al ([0-9A-Fa-f]+) \.(\S+)", line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        name = m.group(2)
        symbols[name] = addr
        if name.startswith("_") and name[1:] not in symbols:
            symbols[name[1:]] = addr
    return symbols

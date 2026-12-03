"""Derive a 2A03-only FamiStudio text export from one that uses expansion audio chips (task 5, real-song measurement).

    python -m nesbuild.strip_expansion IN.txt OUT.txt [--chip VRC6 ...] [--no-dpcm]

Input is a FamiStudio text export (famistudio-txt-export of the pinned FamiStudio 4.5.4). The output is the same text with
  * every Channel block of the named chips removed (with its patterns and notes),
  * every Instrument of the named chips removed (an `Expansion="<chip>"` attribute on the line, with its envelope lines),
  * the Project line's `Expansions="..."` attribute removed (FamiStudio writes no attribute for a project without chips; with
    several chips only the named ones are removed from the list),
  * with --no-dpcm: the DPCM channel, all DPCMSample and DPCMMapping lines, and the instruments that only hold DPCM mappings.
Everything else (the 2A03 channels, their patterns, notes, instruments, envelopes, arpeggios, the song settings) is copied
byte for byte, line by line. The script is deterministic: no dates, no random values, output depends only on the input and options.
Default chip: every chip named by the Project line. The file is read and written as UTF-8 with "\\n" line ends.
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

# channel type names that FamiStudio uses for each chip (FamiStudio's ChannelType names), as name prefixes
CHIP_CHANNEL_PREFIX = {"VRC6": "VRC6", "VRC7": "VRC7", "FDS": "FDS", "MMC5": "MMC5", "N163": "N163", "S5B": "S5B", "EPSM": "EPSM"}
_INDENT = re.compile(r"^(\t*)")
_ATTR = re.compile(r'([^"=\s]+)\s*=\s*"((?:""|[^"])*)"')


def _kind(line: str) -> str:
    return line.strip().split(" ", 1)[0] if line.strip() else ""


def _attrs(line: str) -> dict[str, str]:
    return {k: v for k, v in _ATTR.findall(line)}


def _depth(line: str) -> int:
    return len(_INDENT.match(line).group(1))


def project_chips(text: str) -> list[str]:
    first = text.split("\n", 1)[0]
    value = _attrs(first).get("Expansions", "")
    return [c.strip() for c in value.split(",") if c.strip() and c.strip().lower() != "none"]


def strip_expansion(text: str, chips: list[str] | None = None, dpcm: bool = True) -> str:
    """Return `text` without the channels and instruments of `chips` (default: all chips of the project) and, when `dpcm` is
    false, without DPCM. Unknown chip names are an error."""
    in_project = project_chips(text)
    chips = list(in_project if chips is None else chips)
    for c in chips:
        if c not in CHIP_CHANNEL_PREFIX:
            raise ValueError(f"unknown expansion chip {c!r}; known: {', '.join(CHIP_CHANNEL_PREFIX)}")
    prefixes = tuple(CHIP_CHANNEL_PREFIX[c] for c in chips)
    lines = text.split("\n")
    # a block is a line plus the lines below it that are indented deeper (FamiStudio's text format nests with tabs)
    out: list[str] = []
    skip_depth: int | None = None            # while set, drop lines deeper than this depth
    i = 0
    while i < len(lines):
        line = lines[i]
        if skip_depth is not None:
            if line.strip() and _depth(line) > skip_depth:
                i += 1
                continue
            skip_depth = None
        kind = _kind(line)
        a = _attrs(line) if kind else {}
        drop = False
        if kind == "Project":
            parts = [c.strip() for c in a.get("Expansions", "").split(",") if c.strip() and c.strip().lower() != "none"]
            left = [c for c in parts if c not in chips]
            line = re.sub(r'\s+Expansions\s*=\s*"[^"]*"', "", line)
            if left:
                line += f' Expansions="{",".join(left)}"'
        elif kind == "Channel":
            t = a.get("Type", "")
            drop = (prefixes and t.startswith(prefixes)) or (not dpcm and t == "DPCM")
        elif kind == "Instrument":
            if a.get("Expansion", "") in chips:
                drop = True
            elif not dpcm:
                block = [lines[i]]
                j = i + 1
                while j < len(lines) and lines[j].strip() and _depth(lines[j]) > _depth(line):
                    block.append(lines[j])
                    j += 1
                if len(block) > 1 and all(_kind(b) == "DPCMMapping" for b in block[1:]):
                    drop = True
        elif kind in ("DPCMSample", "DPCMMapping") and not dpcm:
            drop = True
        if drop:
            skip_depth = _depth(line)
        else:
            out.append(line)
        i += 1
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m nesbuild.strip_expansion", description=__doc__.split("\n\n")[0])
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--chip", action="append", choices=sorted(CHIP_CHANNEL_PREFIX), help="chip to remove (repeatable; default: all in the project)")
    ap.add_argument("--no-dpcm", action="store_true", help="also remove the DPCM channel, samples and DPCM-only instruments")
    args = ap.parse_args(argv)
    text = args.input.read_text(encoding="utf-8")
    result = strip_expansion(text, args.chip, dpcm=not args.no_dpcm)
    args.output.write_text(result, encoding="utf-8", newline="\n")
    print(f"{args.output}: {len(text.splitlines())} -> {len(result.splitlines())} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())

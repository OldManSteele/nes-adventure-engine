"""Task 8.1 (DR6): the start-up code does not call `initlib`, so nothing may rely on cc65 constructors.

`initlib` runs the constructor table (`condes.o`, about 37 bytes of RAM and 61 bytes of the $C000 bank). With the call gone, a module that declares a
constructor (assembler `.constructor`, C `#pragma constructor`) would be linked in and silently never run. These checks make that a failing test:
no Engine source declares one, and the linked spike ROM has no constructor table (ld65 puts it in the segment ONCE) and no `condes.o`."""
import re

import pytest
from nesbuild.memmap import parse_segments
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT

SRC = REPO_ROOT / "engine" / "src"
DECLARATION = re.compile(r"^\s*(\.constructor\b|\.destructor\b|\.interruptor\b|#\s*pragma\s+(constructor|destructor)\b)", re.M)


@pytest.fixture(scope="module")
def spike(tmp_path_factory):
    return build_spike(tmp_path_factory.mktemp("noctor"))


def test_crt0_does_not_call_initlib():
    code = [line.split(";")[0] for line in (SRC / "crt0.s").read_text().splitlines()]
    assert not any("initlib" in line for line in code)


def test_no_engine_source_declares_a_constructor_destructor_or_interruptor():
    found = [f"{p.name}: {m.group(0).strip()}" for p in sorted(SRC.glob("*")) if p.suffix in (".s", ".c", ".inc", ".h")
             for m in DECLARATION.finditer(p.read_text())]
    assert found == []


def test_the_linked_spike_rom_has_no_constructor_table_and_no_condes_module(spike):
    text = spike.map_file.read_text()
    assert "condes.o" not in text
    assert "ONCE" not in parse_segments(text)

"""Tasks 1.2 and 1.3: the spike ROM has the MMC3 layout and builds deterministically."""

import hashlib
import re
from pathlib import Path

import pytest

from nesbuild import cli
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT

PRG_BANK = 0x2000
HEADER = 16


@pytest.fixture(scope="module")
def spike(tmp_path_factory):
    out = tmp_path_factory.mktemp("spike")
    return build_spike(out)


def _labels(path: Path) -> dict[str, int]:
    result = {}
    for line in path.read_text().splitlines():
        m = re.match(r"al ([0-9A-Fa-f]+) \.(\S+)", line)
        if m:
            value = int(m.group(1), 16)
            result[m.group(2)] = value
            result[m.group(2).lstrip("_")] = value   # C symbols carry a leading underscore
    return result


def _file_offset(bank: int, addr: int) -> int:
    window = 0x8000 if bank in (0, 2, 4) else 0xA000 if bank in (1, 3, 5) else 0xC000 if bank == 6 else 0xE000
    return HEADER + bank * PRG_BANK + (addr - window)


def test_ines_header(spike):
    h = spike.rom.read_bytes()[:16]
    assert h[:4] == b"NES\x1a"
    assert h[4] == 4          # 64 KB PRG in 16 KB units
    assert h[5] == 1          # 8 KB CHR
    assert (h[6] >> 4) | (h[7] & 0xF0) == 4   # mapper 4
    assert not h[6] & 0x02    # no battery (saves removed: no battery, no PRG-RAM; was battery set)
    assert h[8] == 0          # no PRG-RAM (saves removed; was 1, 8 KB)


def test_rom_size(spike):
    assert spike.rom.stat().st_size == 16 + 8 * PRG_BANK + 0x2000


def test_vectors_in_last_fixed_bank(spike):
    rom = spike.rom.read_bytes()
    off = HEADER + 8 * PRG_BANK - 6
    nmi, reset, irq = (int.from_bytes(rom[off + i:off + i + 2], "little") for i in (0, 2, 4))
    for v in (nmi, reset, irq):
        assert 0xE000 <= v < 0xFFFA, hex(v)


def test_code_lands_in_the_expected_banks(spike):
    rom = spike.rom.read_bytes()
    labels = _labels(spike.label_file)
    assert 0x8000 <= labels["bank0_add"] < 0xA000
    assert 0x8000 <= labels["bank2_mix"] < 0xA000
    assert 0xC000 <= labels["main"] < 0xE000
    # Each bank starts with its signature byte, then the code.
    assert labels["bank0_add"] == 0x8001 and labels["bank2_mix"] == 0x8001
    assert rom[_file_offset(0, 0x8000)] == 0xB0
    assert rom[_file_offset(2, 0x8000)] == 0xB2
    b0 = rom[_file_offset(0, 0x8001):_file_offset(0, 0x8001) + 8]
    b2 = rom[_file_offset(2, 0x8001):_file_offset(2, 0x8001) + 8]
    assert b0 != b2 and b0 != b"\xff" * 8 and b2 != b"\xff" * 8


def test_data_window_content(spike):
    rom = spike.rom.read_bytes()
    off = _file_offset(3, 0xA000)
    assert rom[off] == 0xA3                                   # bank signature
    assert rom[off + 1:off + 5] == bytes([0xA3, 0xB3, 0xC3, 0xD3])


def test_unused_bank_is_filled_and_signatures_are_unique(spike):
    rom = spike.rom.read_bytes()
    start = HEADER + 4 * PRG_BANK
    assert set(rom[start:start + PRG_BANK]) == {0xFF}          # bank 4 is empty
    sigs = {b: rom[HEADER + b * PRG_BANK] for b in (0, 1, 2, 3, 5)}
    assert sigs == {0: 0xB0, 1: 0xA1, 2: 0xB2, 3: 0xA3, 5: 0xA5}


def test_fixed_bank_code_is_not_in_a_switchable_window(spike):
    labels = _labels(spike.label_file)
    for name in ("mmc3_set_r6", "mmc3_set_r7", "call_bank"):
        sym = labels.get(name) or labels.get("_" + name)
        if sym is not None:
            assert sym >= 0xE000, (name, hex(sym))


def test_zero_page_and_ram_use_is_within_budget(spike):
    text = spike.map_file.read_text()
    zp = re.search(r"^ZEROPAGE\s+([0-9A-F]+)\s+([0-9A-F]+)", text, re.M)
    assert int(zp.group(2), 16) < 0x100
    bss = re.search(r"^BSS\s+([0-9A-F]+)\s+([0-9A-F]+)", text, re.M)
    assert int(bss.group(2), 16) < 0x0780      # below the software stack


def test_build_twice_gives_identical_rom(tmp_path):
    a = build_spike(tmp_path / "a")
    b = build_spike(tmp_path / "b")
    assert hashlib.sha256(a.rom.read_bytes()).hexdigest() == hashlib.sha256(b.rom.read_bytes()).hexdigest()
    assert a.map_file.read_text().replace(str(tmp_path / "a"), "") == b.map_file.read_text().replace(str(tmp_path / "b"), "")


def test_build_leaves_engine_directory_unmodified(tmp_path):
    def digest():
        h = hashlib.sha256()
        for p in sorted((REPO_ROOT / "engine").rglob("*")):
            if p.is_file():
                h.update(str(p.relative_to(REPO_ROOT)).encode())
                h.update(p.read_bytes())
        return h.hexdigest()
    before = digest()
    build_spike(tmp_path / "x")
    assert digest() == before


def test_cli_build_spike(tmp_path):
    assert cli.main(["build-spike", "--out", str(tmp_path / "cli")]) == 0
    assert (tmp_path / "cli" / "spike.nes").is_file()


def test_failed_stage_reports_stage_and_exit_code(tmp_path, monkeypatch, capsys):
    import nesbuild.spike as spike_mod
    monkeypatch.setattr(spike_mod, "C_SOURCES", ["does_not_exist"])
    monkeypatch.setattr(cli, "build_spike", spike_mod.build_spike)
    assert cli.main(["build-spike", "--out", str(tmp_path / "bad")]) == 1
    err = capsys.readouterr().err
    assert "compile does_not_exist.c" in err


def test_determinism_check_passes_on_clean_build(tmp_path):
    from nesbuild.spike import check_determinism
    same, a, b = check_determinism(tmp_path)
    assert same and a == b


def test_determinism_check_catches_an_injected_timestamp(tmp_path):
    """Task 1.3 verify: a build that embeds the time must be reported as non-deterministic."""
    from nesbuild.spike import build_spike, check_determinism

    calls = {"n": 0}

    def varying(out_dir):
        out = build_spike(out_dir)
        calls["n"] += 1
        data = bytearray(out.rom.read_bytes())
        data[-1] = calls["n"]
        out.rom.write_bytes(bytes(data))
        return out
    same, a, b = check_determinism(tmp_path, build=varying)
    assert not same and a != b


def test_cli_check_determinism(tmp_path):
    assert cli.main(["check-determinism", "--out", str(tmp_path)]) == 0


def test_relative_output_directory_works(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["build-spike", "--out", "rel/out"]) == 0
    assert (tmp_path / "rel" / "out" / "spike.nes").is_file()


def _engine_with(tmp_path, monkeypatch, file, old, new):
    import shutil
    import nesbuild.spike as spike_mod
    engine_copy = tmp_path / "engine"
    shutil.copytree(REPO_ROOT / "engine", engine_copy)
    path = engine_copy / "src" / file
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))
    monkeypatch.setattr(spike_mod, "ENGINE", engine_copy)


def test_a_linker_warning_fails_the_build(tmp_path, monkeypatch):
    """ld65 has no warnings-as-errors option; an address size mismatch (zero page symbol imported as absolute) must fail."""
    from nesbuild.spike import BuildError
    _engine_with(tmp_path, monkeypatch, "audio.s", ".importzp _nmi_errors", ".import _nmi_errors")
    with pytest.raises(BuildError, match="ld65 printed a warning") as e:
        build_spike(tmp_path / "out")
    assert e.value.stage == "link" and "_nmi_errors" in e.value.reason


def test_an_assembler_warning_fails_the_build(tmp_path, monkeypatch):
    from nesbuild.spike import BuildError
    _engine_with(tmp_path, monkeypatch, "chr.s", ".segment", ".warning \"deliberate\"\n.segment")
    with pytest.raises(BuildError, match="ca65 printed a warning"):
        build_spike(tmp_path / "out")


def test_music_bank_holds_the_signature_then_the_music_data(spike):
    rom = spike.rom.read_bytes()
    labels = _labels(spike.label_file)
    assert rom[_file_offset(5, 0xA000)] == 0xA5
    assert labels["music_data"] == 0xA001 and 0xA000 <= labels["sounds"] < 0xC000
    assert rom[_file_offset(5, 0xA001)] == 1                  # one song
    assert 0xE000 <= labels["audio_nmi"] and 0xE000 <= labels["famistudio_update"]     # the engine is in the fixed bank

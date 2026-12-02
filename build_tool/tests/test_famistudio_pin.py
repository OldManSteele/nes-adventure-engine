"""Task 3.1: FamiStudio 4.5.4 is pinned and its vendored sound engine is verified against the pinned checksums (R46.8)."""

import hashlib
import io
import re
import shutil
import zipfile

import pytest

from nesbuild import cli, tools
from nesbuild.tools import REPO_ROOT, check_tools, load_pins

VENDOR = REPO_ROOT / "engine" / "third_party" / "famistudio"
TAG = "4.5.4"


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_pin_names_the_release_and_the_source_tag():
    fami = load_pins()["famistudio"]
    assert fami["version"] == TAG and fami["tag"] == TAG
    assert fami["license"] == "MIT"
    for entry in fami["files"]:
        assert f"/FamiStudio/{TAG}/" in entry["url"], entry["url"]
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])


def test_pin_lists_the_engine_the_note_tables_and_the_license():
    paths = {f["path"] for f in load_pins()["famistudio"]["files"]}
    assert paths == {"LICENSE", "famistudio_ca65.s", "NoteTables/famistudio_note_table_lsb.bin",
                     "NoteTables/famistudio_note_table_msb.bin"}


def test_every_vendored_file_matches_its_pinned_checksum():
    fami = load_pins()["famistudio"]
    for entry in fami["files"]:
        assert _sha(VENDOR / entry["path"]) == entry["sha256"], entry["path"]
    assert tools.verify_famistudio() == []


def test_the_vendored_license_is_the_unchanged_mit_text():
    text = (VENDOR / "LICENSE").read_text()
    assert text.startswith("MIT License") and "Copyright (c) 2019 BleuBleu" in text


def test_versions_report_famistudio_as_pinned_and_verified():
    status = {s.name: s for s in check_tools()}["famistudio"]
    assert status.pinned == TAG and status.installed == TAG and status.ok
    assert "unpinned" not in tools.format_report(check_tools())


def test_versions_command_prints_the_pin(capsys):
    assert cli.main(["versions"]) == 0
    out = capsys.readouterr().out
    line = [ln for ln in out.splitlines() if ln.startswith("famistudio")][0]
    assert TAG in line and "unpinned" not in line


@pytest.fixture
def vendor_copy(tmp_path):
    root = tmp_path / "vendor"
    shutil.copytree(VENDOR, root)
    return root


def test_a_changed_vendored_file_fails_the_check(vendor_copy):
    f = vendor_copy / "famistudio_ca65.s"
    f.write_bytes(f.read_bytes() + b"; changed\n")
    problems = tools.verify_famistudio(root=vendor_copy)
    assert problems == ["famistudio_ca65.s: sha256 does not match the pin"]


def test_a_missing_vendored_file_fails_the_check(vendor_copy):
    (vendor_copy / "NoteTables" / "famistudio_note_table_msb.bin").unlink()
    assert tools.verify_famistudio(root=vendor_copy) == ["NoteTables/famistudio_note_table_msb.bin: file is missing"]


def test_a_changed_license_fails_the_check(vendor_copy):
    (vendor_copy / "LICENSE").write_text("MIT License\n")
    assert tools.verify_famistudio(root=vendor_copy) == ["LICENSE: sha256 does not match the pin"]


def test_a_changed_vendored_file_fails_the_tool_check_and_the_build(monkeypatch, tmp_path, vendor_copy):
    (vendor_copy / "famistudio_ca65.s").write_bytes(b"; not the engine\n")
    monkeypatch.setattr(tools, "FAMISTUDIO_VENDOR", vendor_copy)
    status = {s.name: s for s in check_tools()}["famistudio"]
    assert not status.ok and status.installed == "modified"
    from nesbuild.spike import BuildError, build_spike
    with pytest.raises(BuildError, match="tool version mismatch"):
        build_spike(tmp_path / "out")


def test_versions_command_fails_when_a_vendored_file_changed(monkeypatch, vendor_copy, capsys):
    (vendor_copy / "LICENSE").write_text("x")
    monkeypatch.setattr(tools, "FAMISTUDIO_VENDOR", vendor_copy)
    assert cli.main(["versions"]) == 1
    assert "MISMATCH" in capsys.readouterr().out


def test_readme_records_sources_tag_and_every_checksum():
    text = (VENDOR / "README.md").read_text()
    assert TAG in text and "07b8c22c6c84e568ee405301737056fd53998ca5" in text
    for entry in load_pins()["famistudio"]["files"]:
        assert entry["url"] in text, entry["url"]
        assert entry["sha256"] in text, entry["path"]
    assert "MIT" in text


def test_app_zips_are_pinned_by_the_published_digests():
    app = load_pins()["famistudio"]["app"]
    assert app["darwin-arm64"]["download"].endswith("/4.5.4/FamiStudio454-MacOS.zip")
    assert app["darwin-arm64"]["download_sha256"] == "b4e61459115592b926a3b21cdef1e978d2c928e68dcdc33943144de2d451bfee"
    assert app["linux-x64"]["download"].endswith("/4.5.4/FamiStudio454-LinuxAMD64.zip")
    assert app["linux-x64"]["download_sha256"] == "35da2c4e1b4955db855008fc36c99595c07281bfff3231b6024ab1ec45ab8660"


def _pins_with_app(tmp_path, payload: bytes, digest: str):
    pins = load_pins()
    key = tools.platform_key()
    pins["famistudio"]["app"] = {key: {"download": "https://example.invalid/FamiStudioTest.zip", "download_sha256": digest}}
    return pins, key


def _zip_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("FamiStudio/readme.txt", "hello")
    return buf.getvalue()


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_setup_downloads_verifies_and_unpacks_the_app(tmp_path, monkeypatch):
    payload = _zip_bytes()
    pins, key = _pins_with_app(tmp_path, payload, hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=0: _Resp(payload))
    target = tools.setup_famistudio_app(pins, root=tmp_path)
    assert target == tmp_path / "tools" / "famistudio" / key
    assert (target / "FamiStudio" / "readme.txt").read_text() == "hello"
    assert (tmp_path / "tools" / "downloads" / "FamiStudioTest.zip").read_bytes() == payload


def test_setup_rejects_a_download_with_the_wrong_checksum(tmp_path, monkeypatch):
    payload = _zip_bytes()
    pins, _ = _pins_with_app(tmp_path, payload, "0" * 64)
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=0: _Resp(payload))
    with pytest.raises(RuntimeError, match="checksum mismatch for FamiStudioTest.zip"):
        tools.setup_famistudio_app(pins, root=tmp_path)
    assert not (tmp_path / "tools" / "famistudio").exists()


def test_setup_skips_a_platform_without_a_pinned_app(tmp_path):
    pins = load_pins()
    pins["famistudio"]["app"] = {}
    assert tools.setup_famistudio_app(pins, root=tmp_path) is None


def test_the_build_does_not_depend_on_the_app(monkeypatch):
    pins = load_pins()
    pins["famistudio"]["app"] = {}
    assert all(s.ok for s in check_tools(pins))

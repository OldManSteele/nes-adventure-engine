"""Every third-party audio pack has a SOURCE.md that names a license and a row in third_party/README.md."""
import re
from nesbuild.tools import REPO_ROOT

THIRD_PARTY = REPO_ROOT / "test_harness" / "fixtures" / "audio" / "third_party"


def _packs():
    return sorted(p for p in THIRD_PARTY.iterdir() if p.is_dir())


def test_there_is_at_least_one_pack():
    assert _packs()


def test_every_pack_has_a_source_file_naming_a_license_and_a_readme_row():
    readme = (THIRD_PARTY / "README.md").read_text()
    for pack in _packs():
        source = pack / "SOURCE.md"
        assert source.is_file(), f"{pack.name}: no SOURCE.md"
        text = source.read_text()
        assert re.search(r"license", text, re.I) and re.search(r"CC0|CC-BY|CC BY|public domain|MIT", text, re.I), \
            f"{pack.name}: SOURCE.md names no license"
        assert not re.search(r"\bNC\b|\bND\b|-NC|-ND", text.split("License", 1)[-1].splitlines()[0]), f"{pack.name}: NC/ND license"
        assert re.search(rf"^\|\s*`{re.escape(pack.name)}`\s*\|", readme, re.M), f"{pack.name}: no row in third_party/README.md"
        for f in pack.glob("*.ftm"):
            assert f.name in text, f"{pack.name}: {f.name} not listed in SOURCE.md"


def test_every_derived_file_is_listed_as_a_modified_work_with_its_script():
    """A derived file (anything but the original .ftm modules and SOURCE.md) is a modified work: SOURCE.md lists it with the
    script that made it, and the pack's README row does not say 'none' under Modifications."""
    readme = (THIRD_PARTY / "README.md").read_text()
    for pack in _packs():
        text = (pack / "SOURCE.md").read_text()
        derived = [f for f in pack.iterdir() if f.is_file() and f.suffix != ".ftm" and f.name != "SOURCE.md" and not f.name.startswith(".")]
        for f in derived:
            row = next((ln for ln in text.splitlines() if f"`{f.name}`" in ln), None)
            assert row is not None, f"{pack.name}: derived file {f.name} not listed in SOURCE.md"
            assert "strip_expansion" in row or "derived" in row.lower(), f"{pack.name}: {f.name}: SOURCE.md does not say how it was made"
        if derived:
            line = next(ln for ln in readme.splitlines() if f"`{pack.name}`" in ln)
            assert not line.rstrip().rstrip("|").rstrip().endswith("none"), f"{pack.name}: README row still says no modifications"

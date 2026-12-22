"""Task 14.2 part C2a finding, a MEASUREMENT (it records figures and does not assert that the lag is gone or present): lag frames of the slice game ROM in Room `stream` while the Camera scrolls and
rapid_fire is fired (route: RIGHT held from x 400, B pressed 2 frames in 8; Health topped up). The same route is run in the Room as it is and in a copy without its three Enemies. The figures
(lag frames, passes over 29,780, worst frame, main loop alone, per-routine cycles of the worst passes, `load_def` calls of the OAM builder per pass) are printed with `pytest -s`; the full set
(every weapon, the template game, the sprite rename experiment) is test_harness/lag_dust_scroll.py. Only sanity is asserted: the route ran to the end and the Room without Enemies has no lag frame.
Long tests: none (about 2 minutes: two builds, two runs)."""
from __future__ import annotations
import sys
from pathlib import Path
import pytest
import yaml
HARNESS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS_DIR))
import lag_dust_scroll as tool          # noqa: E402
pytestmark = pytest.mark.emulator
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
def test_measure_lag_of_rapid_fire_while_scrolling_in_stream_with_and_without_enemies(tmp_path, capsys):
    wy = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())
    rapid = sorted(w["name"] for w in wy["temporary_weapons"]).index("rapid_fire")
    figures = {}
    for ne in (False, True):
        built = tool.build("dust_and_iron", PROJECT, tmp_path, "ne" if ne else "en", "stream", 400, 144, ne)
        ranges, labels = tool.make_labels(built, "dust_and_iron")
        routs = tool.routines(built, "dust_and_iron", ranges, labels)
        tool.LOADDEF = next((a, int(seg[4:])) for lo, hi, mod, seg in ranges if mod == "oam_build.o" and seg.startswith("BANK") for a, n in labels[mod] if n == "load_def" and lo <= a < hi)
        info = tool.run(built, "dust_and_iron", "rapid", 300, 1, 8, rapid, -1, routs)
        with capsys.disabled():
            tool.report(f"stream {'NO enemies' if ne else 'enemies'} rapid_fire", info, ranges, labels, routs)
        figures[ne] = info
    for info in figures.values():
        assert int(info["n"]) + int(info["lag"]) >= 295, (info["n"], info["lag"])      # a lag frame takes two NMIs: 300 frames = passes + lag frames
    assert figures[True]["lag"] == "0" and figures[True]["over"] == "0", figures[True]["lag"]

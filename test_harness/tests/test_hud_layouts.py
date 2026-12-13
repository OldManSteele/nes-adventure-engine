"""Task 13.1 parts G and G2: the older layout 1 of the HUD passes the same per-part tests as the default layout 2. The tests of parts C1 to F (test_hud_boot.py, test_hud_name_health.py, test_hud_meter.py, test_hud_flash_icons.py,
test_hud_message.py) build and read one Game_Project, chosen by the environment variable HUD_LAYOUT (harness/hud_model.py: 2 = games/hud_demo, the default; 1 = the project that make_hud_demo.py --layout 1 writes to a temporary directory; the models take
the element positions from that project's hud.yaml). A run of the five files alone covers layout 2. This file runs them with HUD_LAYOUT=1 in a child pytest, so layout 1 stays covered.
test_hud_session.py has both layouts as parameters of its own. Needs cc65 and Mesen like the other harness tests. Long tests: none (about 1 minute)."""
import os
import subprocess
import sys
from pathlib import Path
import pytest
HARNESS_DIR = Path(__file__).resolve().parents[1]
MODULES = ("test_hud_boot.py", "test_hud_name_health.py", "test_hud_meter.py", "test_hud_flash_icons.py", "test_hud_message.py")
emulator = pytest.mark.emulator
@emulator
@pytest.mark.parametrize("layout", ["1"], ids=["layout1"])
def test_the_per_part_hud_tests_pass_on_the_layout(layout):
    env = {**os.environ, "HUD_LAYOUT": layout}
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "--timeout=280", "-p", "no:cacheprovider", *[str(HARNESS_DIR / "tests" / m) for m in MODULES]],
                          cwd=HARNESS_DIR, env=env, capture_output=True, text=True, timeout=290)
    tail = "\n".join(proc.stdout.splitlines()[-25:])
    assert proc.returncode == 0, tail
    assert " passed" in tail and " failed" not in tail and " error" not in tail, tail
    print(f"layout {layout}:", proc.stdout.splitlines()[-1])

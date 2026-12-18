"""Task 13A.6: the hardware checklist has the save item H10 and the results template has its row (R49.21).

Host test only: it reads two Markdown files. It needs no ROM and no emulator.
"""
import re
from pathlib import Path

HARDWARE = Path(__file__).resolve().parents[1] / "hardware"
REPO_ROOT = Path(__file__).resolve().parents[2]
# The words are built from pieces so that this file does not contain them.
FORBIDDEN = re.compile("|".join(["ever" + "drive", "tele" + "vision", r"\b" + "t" + r"vs?\b", "c" + "rt", "flash " + "cart"]), re.I)

def _h10_section():
    text = (HARDWARE / "checklist.md").read_text()
    m = re.search(r"^### H10\b(.*)$", text, re.M)
    assert m, "checklist.md has no '### H10' heading"
    return m.group(1), text[m.end():].split("\n### ")[0].split("\n## ")[0]

def test_checklist_has_the_save_item_with_look_at_and_failure():
    heading, section = _h10_section()
    low = heading.lower()
    for word in ("save", "power off", "power on", "continue"):
        assert word in low, f"H10 heading does not name '{word}': {heading!r}"
    assert "**Look at:**" in section and "**Failure:**" in section
    for word in ("CONTINUE", "NEW GAME", "ERASE SAVED GAME", "LIVES 3", "Respawn", "checkpoint_world --flow", "SHA-256"):
        assert word.lower() in section.lower(), f"H10 does not mention '{word}'"

def test_save_item_names_no_product_brand_and_no_display_device():
    _, section = _h10_section()
    assert not FORBIDDEN.search(section), FORBIDDEN.search(section).group(0)
    template = (HARDWARE / "results-template.md").read_text()
    row = re.search(r"^\| H10\b.*$", template, re.M).group(0)
    assert not FORBIDDEN.search(row)
    block = template.split("## Save item ROM (H10)")[1].split("\n## ")[0]
    assert not FORBIDDEN.search(block)

def test_results_template_has_the_h10_row_and_the_save_rom_fields():
    template = (HARDWARE / "results-template.md").read_text()
    assert re.search(r"^\| H10 \| .*\| \| \|$", template, re.M), "no empty H10 result row"
    block = template.split("## Save item ROM (H10)")[1].split("\n## ")[0]
    assert "ROM build identifier" in block and "Runs" in block

def test_requirement_r49_21_names_no_product_brand_and_no_display_device():
    text = (REPO_ROOT / ".kiro/specs/nes-adventure-engine/requirements/08-verification-and-milestones.md").read_text()
    line = next(l for l in text.splitlines() if l.startswith("21. THE Hardware_Test_Checklist SHALL include a save item"))
    assert not FORBIDDEN.search(line)

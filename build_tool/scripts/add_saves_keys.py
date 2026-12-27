"""Turn on `saves` and every Save_Point in a Game_Project, as it behaved before task 15F.4 (R52.5: a Save_Record at each Checkpoint, Boss defeat and Area entry).
Task 15F.4 made saves optional (`saves`, default false). A project that has to keep its ROM bytes and its save tests gets, by this tool:
  config/game.yaml     saves: true
  config/areas.yaml    save_on_enter: true on every Area (after its `music` line)
  config/bosses.yaml   save_on_defeat: true on every Boss (after its `- name:` line)
  maps/*.json          the property save = true (a Tiled boolean) on every Checkpoint object
It changes nothing that is already set and can be run twice. Used once on every project of games/ and on build_tool/scripts/template_base; kept for a new project that needs it.
    .venv/bin/python build_tool/scripts/add_saves_keys.py DIR [DIR ...]"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
import yaml
def add_game(c: Path) -> None:
    p = c / "game.yaml"
    if not p.exists():
        return
    text = p.read_text()
    if not re.search(r"^saves:", text, re.M):
        p.write_text(text.rstrip("\n") + "\nsaves: true\n")
def _insert_after_key(lines: list[str], item_start: re.Pattern, key_line: re.Pattern, new: str, have: re.Pattern, where: str) -> list[str]:
    """For each list item (a line that matches item_start up to the next one), put `new` after the line that matches key_line unless an item line matches `have`."""
    out, i = [], 0
    starts = [n for n, ln in enumerate(lines) if item_start.match(ln)]
    ends = starts[1:] + [len(lines)]
    spans = dict(zip(starts, ends))
    n = 0
    while n < len(lines):
        if n in spans:
            block = lines[n: spans[n]]
            if not any(have.match(b) for b in block):
                for k, b in enumerate(block):
                    if key_line.match(b):
                        block = block[: k + 1] + [new] + block[k + 1:]
                        break
                else:
                    raise SystemExit(f"{where}: no line for {key_line.pattern} in the item at line {n + 1}")
            out += block
            n = spans[n]
        else:
            out.append(lines[n])
            n += 1
    return out
def add_areas(c: Path) -> None:
    p = c / "areas.yaml"
    if not p.exists():
        return
    lines = p.read_text().split("\n")
    top = [n for n, ln in enumerate(lines) if re.match(r"^\w", ln)]
    a = next(n for n in top if lines[n].startswith("areas:"))
    b = next((n for n in top if n > a), len(lines))
    body = _insert_after_key(lines[a + 1: b], re.compile(r"^  - "), re.compile(r"^    music:"), "    save_on_enter: true", re.compile(r"^    save_on_enter:"), str(p))
    p.write_text("\n".join(lines[: a + 1] + body + lines[b:]))
    data = yaml.safe_load(p.read_text())
    assert all(x.get("save_on_enter") is True for x in data["areas"]), p
def add_bosses(c: Path) -> None:
    p = c / "bosses.yaml"
    if not p.exists():
        return
    lines = p.read_text().split("\n")
    top = [n for n, ln in enumerate(lines) if re.match(r"^\w", ln)]
    a = next(n for n in top if lines[n].startswith("bosses:"))
    b = next((n for n in top if n > a), len(lines))
    body = _insert_after_key(lines[a + 1: b], re.compile(r"^  - "), re.compile(r"^  - name:"), "    save_on_defeat: true", re.compile(r"^    save_on_defeat:"), str(p))
    p.write_text("\n".join(lines[: a + 1] + body + lines[b:]))
    data = yaml.safe_load(p.read_text())
    assert all(x.get("save_on_defeat") is True for x in data["bosses"]), p
def add_checkpoints(m: Path) -> None:
    for f in sorted(m.glob("*.json")):
        text = f.read_text()
        doc = json.loads(text)
        changed = False
        for layer in doc.get("layers", ()):
            for o in layer.get("objects", ()) if layer.get("type") == "objectgroup" else ():
                if (o.get("class") or o.get("type")) == "Checkpoint" and not any(q.get("name") == "save" for q in o.get("properties", ())):
                    o["properties"] = [*o.get("properties", ()), {"name": "save", "type": "bool", "value": True}]
                    changed = True
        if changed:
            f.write_text(json.dumps(doc, indent=1) + ("\n" if text.endswith("\n") else ""))
def main() -> None:
    for d in map(Path, sys.argv[1:]):
        add_game(d / "config")
        add_areas(d / "config")
        add_bosses(d / "config")
        add_checkpoints(d / "maps")
if __name__ == "__main__":
    main()

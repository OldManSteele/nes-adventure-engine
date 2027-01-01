"""The levitate Ability for the Build_Tool (task 28.8; R57; design 5.23; decisions D6 to D8 of docs/spec-proposals/mage-game-engine-features.md).
An Ability whose effect is `levitate` (optional param `frames`, 1 to 255, default 120 = 2 seconds; task 31.2) gives the Player a hover: a new jump press in the air, with every extra jump spent, that stays held holds the vertical speed
at 0 while the Levitate_Charge lasts (`frames` is the size of the charge; the engine side is task 31.3). A project with such an Ability builds with -D LEVITATE (build.levitate_in_use) and its config_generated.h gets
LEVITATE_ABILITY and LEVITATE_FRAMES. A project without one builds no hover code and keeps its bytes.
Checks (each a Config_Error): at most one Ability has the `levitate` effect (the Engine has one set of hover constants); `frames` is in 1 to 255 (the Schema)."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping
from .diagnostics import ErrorList
from .sprites import _files
EFFECT = "levitate"
DEFAULT_FRAMES = 120                    # task 31.2 (D4): 2 seconds at 60 Hz
@dataclass(frozen=True)
class Levitate:
    name: str
    id: int
    frames: int
    file: str
    line: int
def levitate_abilities(models: Mapping[str, Any]) -> list[Levitate]:
    out = []
    for file, data in _files(models, "abilities"):
        for a in data.get("abilities", ()):
            if a.get("effect") == EFFECT:
                out.append(Levitate(a.get("name"), a.get("id"), (a.get("params") or {}).get("frames", DEFAULT_FRAMES), f"config/{file}", getattr(a, "line", 1)))
    return out
def levitate_ability(models: Mapping[str, Any]) -> Levitate | None:
    """The levitate Ability of the project (the first one in file order), or None."""
    found = levitate_abilities(models)
    return found[0] if found else None
def check_levitate_abilities(models: Mapping[str, Any], errors: ErrorList) -> Levitate | None:
    """The one-Ability rule. Returns the levitate Ability when the rules hold, else None."""
    found = levitate_abilities(models)
    if not found:
        return None
    for extra in found[1:]:
        errors.add_text(extra.file, extra.line, f"abilities[{extra.name}].effect", f"at most one Ability with the effect {EFFECT} ({found[0].name} has it)", f'"{EFFECT}"')
    return found[0] if len(found) == 1 else None
def levitate_constants(models: Mapping[str, Any]) -> list:
    """The config_generated.h constants of the levitate Ability (none without one)."""
    from .codegen import Const
    s = levitate_ability(models)
    if s is None or not isinstance(s.id, int) or not isinstance(s.frames, int):
        return []
    out = [Const("LEVITATE_ABILITY", s.id, f"Ability_ID of the levitate Ability {s.name} (task 28.8)"),
           Const("LEVITATE_FRAMES", s.frames, "the size of the Levitate_Charge in Physics_Steps (R57.1, R57.3; default 120)")]
    from .hud import levitate_bar
    bar = levitate_bar(models)
    if isinstance(bar, dict) and isinstance(bar.get("width"), int):
        out.append(Const("LEVITATE_BAR_PX", bar["width"] * 8, "the pixels of the full Levitate bar, width * 8 (task 31.4: hud_fill_a.s makes its fill table)"))     # only a project with a levitate_bar
    return out
def report_lines(models: Mapping[str, Any], full_jump_px: float | None = None) -> list[str]:
    """The Physics_Report line of the hover (R57.6): the duration in frames and seconds (NTSC, 60 frames a second)."""
    s = levitate_ability(models)
    if s is None or not isinstance(s.frames, int):
        return []
    return [f"  Levitate of {s.name}: hovers for up to {s.frames} frames ({s.frames / 60:.2f} seconds) after the extra jumps, the vertical speed held at 0"]

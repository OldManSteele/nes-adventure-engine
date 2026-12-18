"""Task 13A.3 part C: the Build_Tool side of the lasso rope (engine/src/oam_build.s draws it; test_harness/tests/test_arena_rope.py tests the drawing).
`sprite_budget.rope` in physics.yaml is the most rope Tiles drawn in one frame: 0 to 8 (8 Sprites per scanline), default 8. It is not a Sprite_Budget category: the
rope Tiles are taken from the effects allowance, so it is not in the total of R30.2, and the Tiles over the allowance flicker as every other effect does (the
explosion's 8 Sprites already go over the default effects allowance of 4 in the same way). The value is byte 8 of the generated sprite_budget table and the
constant SPRITE_BUDGET_ROPE. A value outside 0 to 8 is a Config_Error naming config/physics.yaml and sprite_budget.rope. Long tests: none."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from nesbuild.build import BuildContext, stage_load
from nesbuild.codegen import HEADER_NAME, SPRITE_BUDGET_FILE, SPRITE_BUDGET_NAMES, generate
from nesbuild.diagnostics import ConfigErrors

FIXTURE = Path(__file__).parent / "fixtures" / "schema" / "valid_game"


def _project(tmp_path: Path, rope: int | None) -> Path:
    proj = tmp_path / "g"
    shutil.copytree(FIXTURE, proj)
    if rope is not None:
        p = proj / "config" / "physics.yaml"
        p.write_text(p.read_text().replace("sprite_budget:\n", f"sprite_budget:\n  rope: {rope}\n", 1))
    return proj


def _load(proj: Path) -> BuildContext:
    ctx = BuildContext(project=proj.resolve(), out_dir=Path("."))
    stage_load(ctx)
    return ctx


def _table(ctx: BuildContext) -> list[int]:
    row = re.search(r"(?m)^    \.byte (.*)$", generate(ctx.models, ctx.rooms)[SPRITE_BUDGET_FILE]).group(1)
    return [int(x) for x in row.split(", ")]


def _defines(ctx: BuildContext) -> dict[str, int]:
    text = generate(ctx.models, ctx.rooms)[HEADER_NAME]
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"(?m)^#define (\w+)\s+(\d+)\b", text)}


def test_the_default_rope_cap_is_8_and_is_byte_8_of_the_budget_table(tmp_path):
    ctx = _load(_project(tmp_path, None))
    table, d = _table(ctx), _defines(ctx)
    assert len(table) == 9 and table[8] == 8 and d["SPRITE_BUDGET_ROPE"] == 8


@pytest.mark.parametrize("rope", [0, 3, 8])
def test_a_rope_cap_from_0_to_8_is_accepted_and_written_to_the_table(tmp_path, rope):
    ctx = _load(_project(tmp_path, rope))
    assert _table(ctx)[8] == rope and _defines(ctx)["SPRITE_BUDGET_ROPE"] == rope


def test_the_rope_cap_is_not_a_category_and_is_not_in_the_total(tmp_path):
    base = _defines(_load(_project(tmp_path / "a", None)))
    low = _defines(_load(_project(tmp_path / "b", 0)))
    assert base["SPRITE_BUDGET_TOTAL"] == low["SPRITE_BUDGET_TOTAL"] == sum(base[n] for n in SPRITE_BUDGET_NAMES)
    assert "SPRITE_BUDGET_ROPE" not in SPRITE_BUDGET_NAMES


@pytest.mark.parametrize("rope", [9, -1])
def test_a_rope_cap_outside_0_to_8_is_a_config_error_naming_the_field(tmp_path, rope):
    with pytest.raises(ConfigErrors) as e:
        _load(_project(tmp_path, rope))
    text = str(e.value)
    assert "config/physics.yaml" in text and "sprite_budget.rope" in text

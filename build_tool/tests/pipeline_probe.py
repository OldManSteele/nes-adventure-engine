"""Helper of test_determinism.py (task 7.7, P5): runs every Build_Tool stage that produces bytes today on one Game_Project and
returns (or writes) every output file. It can be called in a test or run as a script in another process:
    python pipeline_probe.py <project> <output directory>
These are the outputs: the Metatile_Table, the Room blobs, the Area palette table, the Area CHR, the room directory, the map file
(with the flag lines), the symbol file, the three generated C files, the Physics_Report and (task 7.9) the ROM of the whole build command
(`rom.nes`) and its symbol file (`rom.lbl`; the ld65 map names the host's object paths, so it is left out)."""
from __future__ import annotations

import io
import sys
import tempfile
from pathlib import Path

from nesbuild.banks import Plan, format_map, format_symbols, pack, tables_from_pipeline
from nesbuild.build import BuildContext, build_project, stage_load
from nesbuild.codegen import generate
from nesbuild.diagnostics import ErrorList
from nesbuild.flags import assign_flags, minibosses_with_reward
from nesbuild.palettes import area_tileset_chr, areas_from_models
from nesbuild.rooms import build_rooms
from nesbuild.schema import load_schemas
from nesbuild.validate import config_stem


def pipeline_outputs(project: Path) -> dict[str, bytes]:
    project = Path(project).resolve()
    ctx = BuildContext(project=project, out_dir=project.parent / "unused-out")
    stage_load(ctx)
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    errors = ErrorList()
    data = build_rooms(ctx.models, stems, ctx.rooms, errors)
    assert data is not None, [e.format() for e in errors.items]
    flags = assign_flags(ctx.rooms, sorted(data.room_index, key=data.room_index.get), errors, minibosses_with_reward(ctx.config))
    areas = areas_from_models(ctx.models)
    area_chr = []
    for a in ctx.models["areas.yaml"]["areas"]:
        path = project / a["tileset"]
        area_chr.append(area_tileset_chr(path, project, errors) if path.is_file() else None)
    result = pack(tables_from_pipeline(data, areas, area_chr), Plan(), errors)
    assert result is not None and flags is not None and not errors.errors, [e.format() for e in errors.items]
    symbols = format_symbols(result, errors)
    assert symbols is not None
    out = {"metatile_table.bin": data.metatile_table, "area_table.bin": b"".join(t.data for t in tables_from_pipeline(data, areas) if t.name == "area_table"),
           "room_dir.bin": result.room_dir, "game.map": format_map(result, flags).encode(), "game.lbl": symbols.encode(),
           "physics_report.txt": "\n".join(ctx.report_lines).encode()}
    out.update({f"room.{n}.bin": blob for n, blob in data.blobs.items()})
    out.update({f"area{i}_chr.bin": c for i, c in enumerate(area_chr) if c})
    out.update({name: text.encode() for name, text in generate(ctx.models, ctx.rooms, plan=Plan()).items()})
    with tempfile.TemporaryDirectory() as build_root:           # the whole build command, as a user runs it
        assert build_project(project, Path(build_root), out=io.StringIO(), err=io.StringIO()) == 0
        built = Path(build_root) / project.name
        (rom,) = built.glob("*.nes")
        out["rom.nes"] = rom.read_bytes()
        out["rom.lbl"] = (built / f"{rom.stem}.lbl").read_bytes()
    return out


def main(argv: list[str]) -> int:
    project, out = Path(argv[1]), Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for name, data in pipeline_outputs(project).items():
        (out / name).write_bytes(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

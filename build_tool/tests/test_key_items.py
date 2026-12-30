"""Task 13A.10: key items (the Ability effect `key`) and the Environments of areas.yaml in the Build_Tool (build_tool/nesbuild/environment.py; R10.26, R39.15; decisions in
docs/spec-proposals/key-items-13a10.md). Covers the Schema of `key` and of `environments` and `dark_palettes` at each boundary, the Config_Errors (each names the file and the field), the Room
property `environment` (an Environment name or `none`, the Area default otherwise), the generated env_generated.h, the Ability table row of a key item, the -D ENV switch (only the --flow ROM of a
project with an Environment) and the key_world ROM (two equal builds, its pin, the env symbols in code bank 7, RAM). No emulator: test_harness/tests/test_environment.py and test_key_gate.py run the ROMs.
Long tests: none."""
from __future__ import annotations
import io
import json
import shutil
from pathlib import Path
import pytest
from nesbuild.abilities import decode_ability_table, emit_ability_table
from nesbuild.build import build_project
from nesbuild.environment import NONE, room_environments
from nesbuild.tools import REPO_ROOT
from build_helpers import RAM_LIMIT, segment_sizes, sha, symbols
DEMO = REPO_ROOT / "games" / "key_world"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the key_world --flow ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
KEY_WORLD_SHA256_PREFIX = "73167219"        # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: 14201427; task 30 (the 48-pixel HUD_Band, 12-row Rooms) and the flow_rows move to data bank 1 (2026-12): the Engine change forces a new pin; before: 33e701c8; task 15 part B1 (stream.s group_rows: the page B ring slots of a Vertical_Scrolling Room pair from 13): was b3d7c427; task 13A.14 (save_probe case 0xF0: one boss_frame for the --flow ROMs, flow.c bound 0xE0): was a8344eed; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 4f388ea6; task 13A.11 (the HUD message line removed from the Engine and the hud table): was 340f91fb, now 4f388ea6; task 13A.10: the first pin of the ROM
DESERT = "{name: desert, kind: drain, key: Canteen, amount: 2, interval: 60}"
MINE = "{name: mine, kind: dark, key: Lantern, dark_palette: dim_cave}"
def run(project: Path, root: Path, **kw) -> tuple[int, str]:
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, **kw)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "key_world"
    shutil.copytree(DEMO, proj)
    return proj
def edit(proj: Path, file: str, old: str, new: str) -> None:
    p = proj / file
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new))
def set_room_env(proj: Path, room: str, value: str | None) -> None:
    p = proj / "maps" / f"{room}.json"
    m = json.loads(p.read_text())
    m["properties"] = [q for q in m["properties"] if q["name"] != "environment"] + ([{"name": "environment", "type": "string", "value": value}] if value is not None else [])
    p.write_text(json.dumps(m, indent=1))
def errors_of(err: str) -> list[str]:
    return [l for l in err.splitlines() if l.startswith(("config/", "maps/"))]
# ------------------------------------------------------------------------------------------------ the Schema
@pytest.mark.parametrize("env, ok", [
    ("{name: desert, kind: drain, key: Canteen, amount: 1, interval: 1}", True),
    ("{name: desert, kind: drain, key: Canteen, amount: 255, interval: 255}", True),
    ("{name: desert, kind: drain, key: Canteen, amount: 0, interval: 60}", "config/areas.yaml:39: environments[desert].amount: expected an integer from 1 to 255, found 0"),
    ("{name: desert, kind: drain, key: Canteen, amount: 256, interval: 60}", "config/areas.yaml:39: environments[desert].amount: expected an integer from 1 to 255, found 256"),
    ("{name: desert, kind: drain, key: Canteen, amount: 2, interval: 0}", "config/areas.yaml:39: environments[desert].interval: expected an integer from 1 to 255, found 0"),
    ("{name: desert, kind: drain, key: Canteen, amount: 2, interval: 256}", "config/areas.yaml:39: environments[desert].interval: expected an integer from 1 to 255, found 256"),
    ("{name: desert, kind: drain, key: Canteen, interval: 60}", "config/areas.yaml:39: environments[desert].amount: expected an integer from 1 to 255, found missing"),
    ("{name: desert, kind: drain, key: Canteen, amount: 2}", "config/areas.yaml:39: environments[desert].interval: expected an integer from 1 to 255, found missing"),
    ("{name: desert, kind: cold, key: Canteen, amount: 2, interval: 60}", 'config/areas.yaml:39: environments[desert].kind: expected one of drain, dark, unlit, found "cold"'),
    ("{name: desert, kind: drain, key: Water, amount: 2, interval: 60}", 'config/areas.yaml:39: environments[desert].key: expected the name of an Ability defined in abilities.yaml, found "Water"'),
    ("{name: desert, kind: drain, key: Canteen, amount: 2, interval: 60, dark_palette: dim_cave}",
     "config/areas.yaml:39: environments[desert].dark_palette: expected no field 'dark_palette' (it applies only when kind is dark), found \"dim_cave\""),
    ("{name: desert, kind: drain, amount: 2, interval: 60}", "config/areas.yaml:39: environments[desert].key: expected a non-empty string, found missing"),
])
def test_a_drain_environment_is_checked_at_each_boundary(project, tmp_path, env, ok):
    edit(project, "config/areas.yaml", DESERT, env)
    code, err = run(project, tmp_path / "out", flow=True)
    if ok is True:
        assert code == 0, err
    else:
        assert code != 0 and ok in errors_of(err), err
@pytest.mark.parametrize("env, ok", [
    ("{name: mine, kind: dark, key: Lantern, dark_palette: dim_mine}", 'config/areas.yaml:40: environments[mine].dark_palette: expected the name of a Dark_Palette defined in areas.yaml, found "dim_mine"'),
    ("{name: mine, kind: dark, key: Lantern}", "config/areas.yaml:40: environments[mine].dark_palette: expected a non-empty string, found missing"),
    ("{name: mine, kind: dark, key: Lantern, dark_palette: dim_cave, amount: 1}", "config/areas.yaml:40: environments[mine].amount: expected no field 'amount' (it applies only when kind is drain), found 1"),
])
def test_a_dark_environment_is_checked(project, tmp_path, env, ok):
    edit(project, "config/areas.yaml", MINE, env)
    code, err = run(project, tmp_path / "out", flow=True)
    assert code != 0 and ok in errors_of(err), err
@pytest.mark.parametrize("value, ok", [(0, True), (63, True), (64, False), (-1, False)])
def test_a_dark_palette_colour_is_a_nes_colour(project, tmp_path, value, ok):
    edit(project, "config/areas.yaml", "      - [12, 11, 1]\n      - [12, 1, 1]", f"      - [{value}, 11, 1]\n      - [12, 1, 1]")
    code, err = run(project, tmp_path / "out", flow=True)
    if ok:
        assert code == 0, err
    else:
        assert code != 0 and f"config/areas.yaml:45: dark_palettes[dim_cave].background_palettes[0][0]: expected an integer from 0 to 63, found {value}" in errors_of(err), err
def test_a_dark_palette_set_needs_three_background_and_four_sprite_palettes(project, tmp_path):
    edit(project, "config/areas.yaml", "      - [16, 12, 1]\n", "")
    code, err = run(project, tmp_path / "out", flow=True)
    assert code != 0 and any(l.startswith("config/areas.yaml") and "dark_palettes[dim_cave].background_palettes" in l and "3" in l for l in errors_of(err)), err
# ------------------------------------------------------------------------------------------------ the Config_Errors of environment.py
def test_an_environment_key_that_is_not_a_key_item_is_a_config_error(project, tmp_path):
    edit(project, "config/areas.yaml", "key: Canteen", "key: Dynamite")
    code, err = run(project, tmp_path / "out", flow=True)
    assert code != 0 and 'config/areas.yaml:39: environments[desert].key: expected an Ability with the effect key (a key item, R39.15), found Ability "Dynamite" has the effect weapon_unlock' in errors_of(err), err
def test_an_area_environment_must_be_defined(project, tmp_path):
    edit(project, "config/areas.yaml", "environment: mine", "environment: swamp")
    code, err = run(project, tmp_path / "out", flow=True)
    assert code != 0 and 'config/areas.yaml:34: areas[Cave].environment: expected the name of an Environment defined in areas.yaml, found "swamp"' in errors_of(err), err
def test_a_room_environment_must_be_none_or_defined(project, tmp_path):
    set_room_env(project, "start", "swamp")
    code, err = run(project, tmp_path / "out", flow=True)
    assert code != 0 and any(l.startswith("maps/start.json:") and l.endswith('properties.environment: expected "none" or an Environment of areas.yaml (desert, mine), found "swamp"') for l in errors_of(err)), err
def test_an_environment_named_none_is_a_config_error(project, tmp_path):
    edit(project, "config/areas.yaml", "{name: desert,", "{name: none,")
    set_room_env(project, "start", None)
    code, err = run(project, tmp_path / "out", flow=True)
    assert code != 0 and 'config/areas.yaml:39: environments[none].name: expected a name other than "none" (it is the Room property that removes the Environment), found "none"' in errors_of(err), err
def test_the_key_effect_has_no_parameters(project, tmp_path):
    edit(project, "config/abilities.yaml", "{name: Canteen, id: 10, effect: key, message: msg.canteen}", "{name: Canteen, id: 10, effect: key, params: {count: 1}, message: msg.canteen}")
    code, err = run(project, tmp_path / "out", flow=True)
    assert code != 0 and any(l.startswith("config/abilities.yaml") and "abilities[Canteen].params" in l and "count" in l for l in errors_of(err)), err
@pytest.mark.parametrize("ident, ok", [(0, True), (15, True), (16, False)])
def test_a_key_item_id_is_a_bit_of_the_ability_mask(project, tmp_path, ident, ok):
    edit(project, "config/abilities.yaml", "{name: Red_Key, id: 12,", f"{{name: Red_Key, id: {ident},")
    code, err = run(project, tmp_path / "out", flow=True)
    if ok:
        assert code == 0, err
    else:
        assert code != 0 and any("abilities[Red_Key].id" in l and "15" in l for l in errors_of(err)), err
# ------------------------------------------------------------------------------------------------ what is generated
class R:
    def __init__(self, env=None):
        self.environment = env
def test_a_room_takes_its_property_else_its_area_default():
    models = {"areas.yaml": {"areas": [{"name": "A", "rooms": ["a", "b"]}, {"name": "B", "environment": "mine", "rooms": ["c", "d", "e"]}],
                             "environments": [{"name": "desert", "kind": "drain", "key": "K", "amount": 1, "interval": 2}, {"name": "mine", "kind": "dark", "key": "L", "dark_palette": "p"}]}}
    rooms = {"a": R("desert"), "b": R(), "c": R(), "d": R("none"), "e": R("desert")}
    assert room_environments(models, rooms) == [0, NONE, 1, NONE, 0]
def test_the_key_world_build_writes_the_environment_tables(tmp_path):
    code, err = run(DEMO, tmp_path, flow=True)
    assert code == 0, err
    header = (tmp_path / "key_world-flow" / "generated" / "env_generated.h").read_text()
    assert "#define ENV_COUNT 2" in header and "#define ENV_DARK_COUNT 1" in header and "#define ENV_ROOMS 4" in header
    assert "env_room[ENV_ROOMS] = { 0, 255, 1, 255 };" in header          # start: desert (map property); hub: none; climb: mine (the Cave default); grapple: `none` overrides the default
    assert "env_kind[ENV_COUNT] = { 0, 1 };" in header and "env_key[ENV_COUNT] = { 10, 11 };" in header
    assert "env_amount[ENV_COUNT] = { 2, 0 };" in header and "env_interval[ENV_COUNT] = { 60, 0 };" in header and "env_dark[ENV_COUNT] = { 255, 0 };" in header
    assert "env_dark_pal[28] = { 15, 12, 11, 1, 15, 12, 1, 1, 15, 16, 12, 1, 15, 22, 39, 48, 15, 12, 11, 1, 15, 12, 11, 1, 15, 12, 11, 1 };" in header
def test_a_key_item_is_effect_3_of_the_ability_table():
    models = {"abilities.yaml": {"abilities": [{"name": "Canteen", "id": 10, "effect": "key", "message": "m"}, {"name": "Lasso", "id": 4, "effect": "weapon_unlock", "message": "m"}]},
              "text.yaml": {"strings": {"m": "M"}}}
    assert decode_ability_table(emit_ability_table(models)) == [(4, 0, 0), (10, 3, 0)]
def test_only_the_flow_rom_of_a_project_with_an_environment_links_env_c(tmp_path):
    code, err = run(DEMO, tmp_path / "a", flow=True)
    assert code == 0, err
    assert "_env_frame" in symbols(tmp_path / "a" / "key_world-flow" / "key_world-flow.lbl")
    code, err = run(REPO_ROOT / "games" / "checkpoint_world", tmp_path / "b", flow=True)
    assert code == 0, err
    assert "_env_frame" not in symbols(tmp_path / "b" / "checkpoint_world-flow" / "checkpoint_world-flow.lbl")
    assert not (tmp_path / "b" / "checkpoint_world-flow" / "generated" / "env_generated.h").exists()
    code, err = run(DEMO, tmp_path / "c", combat_world=True, boss=True)          # the gate ROM of test_key_gate.py: no flow, so no env.c
    assert code == 0, err
    assert "_env_frame" not in symbols(tmp_path / "c" / "key_world-boss" / "key_world-boss.lbl")
def test_the_key_world_rom_is_reproducible_pinned_and_fits(tmp_path):
    for d in ("a", "b"):
        code, err = run(DEMO, tmp_path / d, flow=True)
        assert code == 0, err
    rom_a, rom_b = (tmp_path / d / "key_world-flow" / "key_world-flow.nes" for d in ("a", "b"))
    assert rom_a.read_bytes() == rom_b.read_bytes()
    assert sha(rom_a).startswith(KEY_WORLD_SHA256_PREFIX), sha(rom_a)[:8]
    sizes = segment_sizes(tmp_path / "a" / "key_world-flow" / "key_world-flow.map")
    assert sizes["BANK7"] <= 0x2000 and sizes["BANK6"] <= 0x2000
    assert sizes["DATA"] + sizes["BSS"] + sizes.get("TESTBSS", 0) <= RAM_LIMIT                 # 1,148 of 1,152: the state of env.c is in zero page
    assert sizes["ZEROPAGE"] + sizes.get("TESTZP", 0) <= 0xFE
@pytest.mark.parametrize("count, ok", [(16, True), (17, False)])
def test_at_most_16_environments(project, tmp_path, count, ok):
    extra = "".join(f"  - {{name: e{i}, kind: drain, key: Canteen, amount: 1, interval: 1}}\n" for i in range(count - 2))
    edit(project, "config/areas.yaml", f"  - {MINE}\n", f"  - {MINE}\n{extra}")
    code, err = run(project, tmp_path / "out", flow=True)
    if ok:
        assert code == 0, err
    else:
        assert code != 0 and any(l.startswith("config/areas.yaml:") and l.endswith("environments: expected at most 16 Environments, found 17 Environments") for l in errors_of(err)), err
@pytest.mark.parametrize("count, ok", [(8, True), (9, False)])
def test_at_most_8_dark_palette_sets(project, tmp_path, count, ok):
    one = "  - name: d{i}\n    backdrop: 15\n    background_palettes: [[1, 2, 3], [1, 2, 3], [1, 2, 3]]\n    sprite_palettes: [[1, 2, 3], [1, 2, 3], [1, 2, 3], [1, 2, 3]]\n"
    (project / "config" / "areas.yaml").write_text((project / "config" / "areas.yaml").read_text() + "".join(one.format(i=i) for i in range(count - 1)))
    code, err = run(project, tmp_path / "out", flow=True)
    if ok:
        assert code == 0, err
    else:
        assert code != 0 and any(l.startswith("config/areas.yaml:") and l.endswith("dark_palettes: expected at most 8 dark palette sets, found 9 dark palette sets") for l in errors_of(err)), err

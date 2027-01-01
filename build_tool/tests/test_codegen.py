"""Task 7.6: config_generated.h, the Archetype dispatch switch and the Hook_Table (R1.1, R1.2, R5.1, R5.2, R5.7, R8.4, R8.8, R31.20; design 5.6, 6.4).
The generated C is compiled with the pinned cc65 and warnings as errors, as the spike is (`-W error`). Like test_spike_build.py these tests need
cc65 on the PATH and are not skipped: CI installs it."""
import re
import subprocess
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from nesbuild.banks import Plan
from nesbuild.build import BuildContext, stage_load
from nesbuild.codegen import (DISPATCH_NAME, HEADER_NAME, HOOK_ARGS, HOOK_EVENTS, HOOK_HEADER_NAME, HOOK_NAME, format_hook_header, hook_mask, Archetype, Hook, builtin_enemy_archetypes,
                              check_hook_functions, config_constants, SPRITE_BUDGET_FILE, SPRITE_BUDGET_NAMES, INCLUDE_NAME, custom_enemy_archetype, defines_function, format_archetype_dispatch,
                              format_hook_table, generate, parse_hooks, write_generated)
from nesbuild.tools import REPO_ROOT
from nesbuild.diagnostics import ErrorList, LDict, LList
from nesbuild.schema import load_schemas

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "games" / "template"
FIXTURE = Path(__file__).parent / "fixtures" / "schema" / "valid_game"


def load(project: Path) -> BuildContext:
    ctx = BuildContext(project=project.resolve(), out_dir=Path("."))
    stage_load(ctx)
    return ctx


@pytest.fixture(scope="module")
def fixture_game() -> BuildContext:
    return load(FIXTURE)


def defines(header: str) -> dict[str, int]:
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"(?m)^#define (\w+)\s+(-?\d+)", header)}


# ---------------------------------------------------------------------------------------------- config_generated.h
def test_header_holds_the_constants_of_design_6_4(fixture_game):
    d = defines(generate(fixture_game.models, fixture_game.rooms)[HEADER_NAME])
    for name in ("ROOM_COUNT", "AREA_COUNT", "MAX_ACTIVE_ENEMIES", "ENEMY_ENTRY_STATE_SIZE", "BOSS_STATE_SIZE", "MAX_PLACEMENTS",
                 "SPRITE_BUDGET_TOTAL", "PRG_BANK_COUNT", "BANK_FIXED_FIRST", "PHYS_GRAVITY", "PHYS_WALKING_SPEED"):
        assert name in d, name
    assert d["ROOM_COUNT"] == 2 and d["MAX_ACTIVE_ENEMIES"] == 5
    assert d["PHYS_WALKING_SPEED"] == 512 and d["PHYS_GRAVITY"] == 64          # 2.0 and 0.25 in Fixed_Point_8_8
    assert d["PHYS_RELEASE_GRAVITY"] == 128                                    # gravity 0.25 times the default multiplier 2.0
    assert d["SPRITE_BUDGET_TOTAL"] == 64
    assert d["ENEMY_ENTRY_SIZE"] == d["ENEMY_ENTRY_SHARED_SIZE"] + d["ENEMY_ENTRY_STATE_SIZE"]
    assert d["BANK_FIXED_FIRST"] == Plan().fixed_bank and d["BANK_FIXED_LAST"] == Plan().fixed_bank + 1


def test_pending_inputs_name_their_task(fixture_game):
    text = generate(fixture_game.models, fixture_game.rooms)[HEADER_NAME]
    assert re.search(r"ENEMY_ENTRY_STATE_SIZE .*default until task 10\.2", text)
    assert re.search(r"BOSS_STATE_SIZE .*default until task 11\.1", text)


def bare_game(tmp_path: Path) -> Path:
    """A Game_Project with the five directories and no file in them (games/template is a complete game since task 7.9, part B)."""
    for d in ("config", "maps", "graphics", "audio", "hooks"):
        (tmp_path / "bare" / d).mkdir(parents=True)
    return tmp_path / "bare"


def test_a_game_without_physics_has_no_physics_constants_and_says_why(tmp_path):
    ctx = load(bare_game(tmp_path))
    text = generate(ctx.models, ctx.rooms)[HEADER_NAME]
    assert "PHYS_GRAVITY" not in text and "gives no walking_speed, terminal_fall_velocity" in text
    assert defines(text)["MAX_ACTIVE_ENEMIES"] == 4            # the default of the Schema


def test_max_placements_is_the_enemy_count_of_the_largest_room(fixture_game):
    rooms = fixture_game.rooms
    expected = max(sum(p.kind == "Enemy" for p in r.placements) for r in rooms.values())
    consts, _ = config_constants(fixture_game.models, rooms)
    got = {c.name: c.value for c in consts}
    assert got["MAX_PLACEMENTS"] == expected
    assert got["SPAWN_FLAG_BYTES"] == max(1, -(-expected // 8))


def test_generated_files_are_deterministic_lf_and_free_of_host_text(fixture_game, tmp_path):
    a = generate(fixture_game.models, fixture_game.rooms, [Hook("room_enter", "on_enter")])
    b = generate(load(FIXTURE).models, load(FIXTURE).rooms, [Hook("room_enter", "on_enter")])
    assert a == b
    write_generated(tmp_path, a)
    for name, text in a.items():
        raw = (tmp_path / name).read_bytes()
        assert raw == text.encode() and b"\r" not in raw and raw.endswith(b"\n")
        assert str(ROOT) not in text and not re.search(r"20\d\d-\d\d-\d\d", text)


# ---------------------------------------------------------------------------------------------- archetype_dispatch.c
def test_built_in_archetypes_come_from_the_schema_in_order():
    names = [a.name for a in builtin_enemy_archetypes() if not a.reserved]
    assert names == list(load_schemas().table("enemy_archetypes", "enemies")) and len(names) == 8      # R65 (2026-12): Platform, the 8th
    assert [a.name for a in builtin_enemy_archetypes() if a.reserved] == ["Charger", "Chaser"]
    assert [i for i, a in enumerate(builtin_enemy_archetypes()) if a.reserved] == [4, 7] and builtin_enemy_archetypes()[5].name == "Dropper"
    assert builtin_enemy_archetypes()[2].update == "sine_flyer_update"


def test_each_role_has_one_switch_with_one_case_per_archetype():
    custom = custom_enemy_archetype("rattler", "rattler_init", "rattler_update", "rattler_on_hit")
    arch = [*builtin_enemy_archetypes(), custom]
    text = format_archetype_dispatch(arch)
    for role in ("init", "update", "on_hit"):
        body = text.split(f"void arch_enemy_{role}(uint8_t idx)")[1].split("\n}\n")[0]
        assert body.count("switch (") == 1 and body.count("case ") == 9
        assert f"case ARCH_RATTLER: rattler_{role}(idx); break;" in body
    header = generate({}, {}, custom_archetypes=[custom])[HEADER_NAME]
    assert defines(header)["ARCH_RATTLER"] == 10 and defines(header)["ARCH_ENEMY_COUNT"] == 11 and defines(header)["ARCH_ENEMY_CUSTOM_COUNT"] == 1


@settings(max_examples=30, deadline=None)
@given(st.lists(st.from_regex(r"[a-z][a-z0-9_]{0,10}", fullmatch=True), unique=True, max_size=8))
def test_custom_archetypes_get_the_next_indices_in_declaration_order(names):
    names = [n for n in names if n.upper() not in {c.name.upper() for c in builtin_enemy_archetypes()}]
    custom = [custom_enemy_archetype(n, f"{n}_i", f"{n}_u", f"{n}_h") for n in names]
    header = generate({}, {}, custom_archetypes=custom)[HEADER_NAME]
    d = defines(header)
    assert [d[a.const] for a in custom] == list(range(10, 10 + len(custom)))      # after the 10 built-in ids (Platform, R65, is the 10th)


# ---------------------------------------------------------------------------------------------- hooks.yaml and hook_table.c
def hooks_data(*entries) -> LDict:
    items = LList(entries)
    items.item_lines = [3 + i * 2 for i in range(len(entries))]
    data = LDict(hooks=items)
    return data


def test_hooks_file_is_read_in_order_with_lines():
    errors = ErrorList()
    hooks = parse_hooks(hooks_data({"event": "player_death", "function": "died"}, {"event": "room_enter", "function": "entered"}), errors)
    assert not errors.items and hooks == [Hook("player_death", "died", 3), Hook("room_enter", "entered", 5)]


def test_hooks_file_errors_name_file_line_and_field():
    errors = ErrorList()
    parse_hooks(hooks_data({"event": "jump", "function": "f"}, {"event": "room_enter", "function": "1bad"},
                           {"event": "room_exit", "function": "a"}, {"event": "room_exit", "function": "b"}), errors)
    text = "\n".join(e.format() for e in errors.items)
    assert "config/hooks.yaml:3: hooks[0].event: expected one of game_start" in text
    assert "config/hooks.yaml:5: hooks[1].function: expected a C function name" in text
    assert 'config/hooks.yaml:9: hooks[3].event: expected each hook event once, found "room_exit" again (first on line 7)' in text


SOURCE = """
/* void commented_out(void) { } */
static void helper(void) {}
void   entered(void)
{
    helper();
}
unsigned char died(unsigned char who) { return who; }
void only_declared(void);
"""


def test_the_definition_pattern_of_r8_8():
    assert defines_function(SOURCE, "entered") and defines_function(SOURCE, "died") and defines_function(SOURCE, "helper")
    assert not defines_function(SOURCE, "only_declared") and not defines_function(SOURCE, "commented_out")
    assert not defines_function(SOURCE, "ente")


def test_an_undefined_hook_function_is_a_config_error_naming_file_event_and_function():
    errors = ErrorList()
    check_hook_functions([Hook("room_enter", "entered", 3), Hook("player_death", "gone", 5)], {"hooks/main.c": SOURCE}, errors)
    assert [e.format() for e in errors.items] == [
        'config/hooks.yaml:5: hooks.player_death.function: expected a function that the hook sources define, found "gone" (not defined)']


def test_hook_table_has_one_switch_calls_each_function_with_the_arguments_of_its_event_and_default_does_nothing():
    text = format_hook_table([Hook("player_death", "died"), Hook("player_damaged", "hurt"), Hook("room_enter", "entered")])
    assert text.count("switch (event)") == 1 and "hook_registered" not in text
    assert "void __fastcall__ hook_call(uint8_t event, uint8_t a0, uint8_t a1, uint8_t a2)" in text
    assert "case HOOK_EVENT_ROOM_ENTER: entered(a0); break;" in text
    assert "case HOOK_EVENT_PLAYER_DAMAGED: hurt(a0, a1); break;" in text
    assert "case HOOK_EVENT_PLAYER_DEATH: died(); break;" in text and "default: break;" in text
    assert "void __fastcall__ entered(uint8_t a0);" in text and "void __fastcall__ hurt(uint8_t a0, uint8_t a1);" in text and "void __fastcall__ died(void);" in text
    assert text.index("HOOK_EVENT_ROOM_ENTER") < text.index("HOOK_EVENT_PLAYER_DAMAGED") < text.index("HOOK_EVENT_PLAYER_DEATH")      # sorted by event number, not by file order
def test_the_number_of_arguments_of_each_event_is_the_one_of_hooks_h():
    assert HOOK_ARGS == {"room_enter": 1, "room_exit": 1, "enemy_defeated": 2, "item_collected": 2, "ability_acquired": 1, "player_damaged": 2}
    text = "".join(line for line in (REPO_ROOT / "engine" / "include" / "hooks.h").read_text().splitlines(True) if "void " in line and "(" in line and line.startswith(" *"))
    for event in HOOK_EVENTS:
        m = re.search(rf"void {event}\(([^)]*)\)", text)
        assert m, event
        assert (0 if m.group(1) == "void" else m.group(1).count("uint8_t")) == HOOK_ARGS.get(event, 0), event
def test_hooks_h_numbers_are_the_hook_event_numbers_of_config_generated_h():
    text = (REPO_ROOT / "engine" / "include" / "hooks.h").read_text()
    for number, event in enumerate(HOOK_EVENTS):
        assert re.search(rf"#define HK_{event.upper()}\s+{number}\b", text), event
    assert "#define HK_ROOM_ENTER" not in (REPO_ROOT / "engine" / "include" / "rules.h").read_text()      # an alias through the include of hooks.h, not a second number
def test_a_project_with_no_hooks_has_a_table_that_does_nothing_and_an_empty_mask():
    text = format_hook_table([])
    assert "case HOOK_EVENT" not in text and "default: break;" in text and "hook_call(uint8_t event" in text
    assert "#define HOOK_MASK 0x0000u" in format_hook_header([], 0) and "const uint16_t hook_mask = 0x0000;" in text
def test_the_registered_mask_has_one_bit_per_registered_event_number():
    assert hook_mask([]) == 0
    assert hook_mask([Hook("room_enter", "a"), Hook("player_death", "b")]) == (1 << 1) | (1 << 8)
    assert hook_mask([Hook(e, "f") for e in HOOK_EVENTS]) == 0x01FF
    header = format_hook_header([Hook("room_exit", "a")], 4)
    assert "#define HOOK_MASK 0x0004u" in header and "#pragma wrapped-call(push, call_bank, 4)" in header and "#define HOOK_BANK 4" in header
def test_generate_writes_the_hook_header_only_for_a_hooks_build(fixture_game):
    assert HOOK_HEADER_NAME not in generate(fixture_game.models, fixture_game.rooms, [Hook("room_enter", "f")])
    files = generate(fixture_game.models, fixture_game.rooms, [Hook("room_enter", "f")], hook_bank=0)
    assert "#define HOOK_MASK 0x0002u" in files[HOOK_HEADER_NAME] and "f(a0)" in files[HOOK_NAME] and "const uint16_t hook_mask = 0x0002;" in files[HOOK_NAME]
# ---------------------------------------------------------------------------------------------- no function pointers (R31.18)
FUNCTION_POINTER = [r"\(\s*\*", r"\)\s*\(", r"\btypedef\b", r"\bstruct\b"]
INITIALIZER = re.compile(r"\w+\s*\[[^\]]*\]\s*=\s*\{([^}]*)\}")
INTEGER = re.compile(r"\s*(0[xX][0-9a-fA-F]+|\d+)[uU]?\s*")


def generated_with_everything(game):
    custom = [custom_enemy_archetype("rattler", "rattler_init", "rattler_update", "rattler_on_hit")]
    hooks = [Hook(e, f"hook_{e}") for e in HOOK_EVENTS]
    return generate(game.models, game.rooms, hooks, custom)


def function_pointer_problems(name: str, text: str) -> list[str]:
    """R31.18: no function-pointer table. An initialized array may hold integer literals only (a data table such as
    hazard_generated.h's hz_rooms of task 18.2); an initializer that names anything else (a function) is a problem,
    and so is an initializer the scan cannot read."""
    code = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    problems = [f"{name} matches {p}" for p in FUNCTION_POINTER if re.search(p, code)]
    for m in INITIALIZER.finditer(code):
        if not all(INTEGER.fullmatch(v) for v in m.group(1).split(",")):
            problems.append(f"{name} has an initialized array that is not integer literals: {m.group(0)[:60]}")
    if code.count("= {") + code.count("={") != len(INITIALIZER.findall(code)):
        problems.append(f"{name} has an initializer the scan cannot read")
    return problems


def test_no_function_pointer_table_is_generated(fixture_game):
    for name, text in generated_with_everything(fixture_game).items():
        assert not function_pointer_problems(name, text)


def test_the_function_pointer_scan_rejects_a_table_of_functions():
    """The scan above must fail on a table of function names, on a pointer type and on a struct initializer."""
    assert function_pointer_problems("f.c", "const fn_t arch_init[2] = { rattler_init, rattler_init };")
    assert function_pointer_problems("f.c", "void (*arch_init[2])(uint8_t) = { 0, 0 };")
    assert function_pointer_problems("f.c", "static const thing t = { 1, 2 };")
    assert not function_pointer_problems("f.c", "const unsigned char hz_rooms[3] = { 0, 0x01, 1u };")


# ---------------------------------------------------------------------------------------------- compile with warnings as errors
def stubs(archetypes: list[Archetype], hooks: list[Hook]) -> str:
    fns = {f for a in archetypes for f in (a.init, a.update, a.on_hit)}
    out = ["#include <stdint.h>", '#include "config_generated.h"', "uint8_t enemy_arch[MAX_ACTIVE_ENEMIES];", "uint8_t hits;"]
    out += [f"void {f}(uint8_t idx) {{ hits += idx; }}" for f in sorted(fns)]
    out += [f"void __fastcall__ {h.function}({', '.join(f'uint8_t a{i}' for i in range(HOOK_ARGS.get(h.event, 0))) or 'void'}) {{ hits += 1{''.join(f' + a{i}' for i in range(HOOK_ARGS.get(h.event, 0)))}; }}" for h in sorted(hooks, key=lambda h: h.function)]
    out += ["void arch_enemy_init(uint8_t idx);", "void arch_enemy_update(uint8_t idx);", "void arch_enemy_on_hit(uint8_t idx);",
            "void __fastcall__ hook_call(uint8_t event, uint8_t a0, uint8_t a1, uint8_t a2);",
            "int main(void) {", "    uint8_t i;", "    for (i = 0; i < MAX_ACTIVE_ENEMIES; ++i) { enemy_arch[i] = ARCH_ENEMY_COUNT - 1;",
            "        arch_enemy_init(i); arch_enemy_update(i); arch_enemy_on_hit(i); }",
            "    for (i = 0; i < HOOK_EVENT_COUNT; ++i) { hook_call(i, 1, 2, 3); }", "    return hits;", "}", ""]
    return "\n".join(out)


def run(cmd: list[str], cwd: Path) -> None:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, f"{' '.join(cmd)}\n{result.stdout}{result.stderr}"
    assert "Warning" not in result.stdout + result.stderr


def test_generated_c_compiles_with_warnings_as_errors(fixture_game, tmp_path):
    files = generated_with_everything(fixture_game)
    write_generated(tmp_path, files)
    for name in (DISPATCH_NAME, HOOK_NAME):
        run(["cc65", "-t", "nes", "-O", "-W", "error", "-I", str(tmp_path), "-o", str(tmp_path / (name[:-2] + ".s")), str(tmp_path / name)], tmp_path)


def test_a_game_with_no_hooks_and_no_physics_also_compiles(tmp_path):
    ctx = load(bare_game(tmp_path))
    write_generated(tmp_path, generate(ctx.models, ctx.rooms))
    for name in (DISPATCH_NAME, HOOK_NAME):
        run(["cc65", "-t", "nes", "-O", "-W", "error", "-I", str(tmp_path), "-o", str(tmp_path / (name[:-2] + ".s")), str(tmp_path / name)], tmp_path)


def test_generated_c_links_against_test_stubs(fixture_game, tmp_path):
    custom = [custom_enemy_archetype("rattler", "rattler_init", "rattler_update", "rattler_on_hit")]
    hooks = [Hook(e, f"hook_{e}") for e in HOOK_EVENTS]
    write_generated(tmp_path, generate(fixture_game.models, fixture_game.rooms, hooks, custom))
    (tmp_path / "stubs.c").write_text(stubs([a for a in builtin_enemy_archetypes() if not a.reserved] + custom, hooks))
    run(["cc65", "-t", "nes", "-O", "-W", "error", "-I", str(tmp_path), "-o", str(tmp_path / "stubs.s"), str(tmp_path / "stubs.c")], tmp_path)
    run(["cl65", "-t", "nes", "-O", "-I", str(tmp_path), "-o", str(tmp_path / "t.nes"), str(tmp_path / DISPATCH_NAME), str(tmp_path / HOOK_NAME),
         str(tmp_path / "stubs.c")], tmp_path)
    assert (tmp_path / "t.nes").stat().st_size > 16


def test_the_hud_palette_constants_come_from_hud_yaml_or_the_default():
    """R45.28: HUD_PALETTE_1 to _3 are the `palette` of hud.yaml; without the field (or the file) they are the Engine's default (red, green, white)."""
    def pal(models):
        return [(k.name, k.value) for k in config_constants(models, {})[0] if k.name.startswith("HUD_PALETTE_")]
    assert pal({"hud.yaml": {"palette": [22, 15, 48]}}) == [("HUD_PALETTE_1", 22), ("HUD_PALETTE_2", 15), ("HUD_PALETTE_3", 48)]
    assert pal({"hud.yaml": {"graphics": "graphics/hud.png"}}) == pal({}) == [("HUD_PALETTE_1", 0x16), ("HUD_PALETTE_2", 0x2A), ("HUD_PALETTE_3", 0x30)]

def test_start_main_weapon_is_the_weapon_table_row_of_the_starting_state(tmp_path):
    """Task 10.7 part B2: the Main_Weapons are the first rows of weapon_table in sorted name order; the constant is in the header and in config_generated.inc."""
    models = {"starting_state.yaml": {"main_weapon": "pistol"},
              "weapons.yaml": {"main_weapons": [{"name": "zapper"}, {"name": "pistol"}, {"name": "axe"}]}}
    files = generate(models, {})
    assert defines(files[HEADER_NAME])["START_MAIN_WEAPON"] == 1       # axe, pistol, zapper
    assert [l for l in files["config_generated.inc"].splitlines()[1:] if l.startswith("START_")] == ["START_MAIN_WEAPON = 1"]
    models["starting_state.yaml"]["main_weapon"] = "nothing"
    files = generate(models, {})
    assert "START_MAIN_WEAPON" not in files[HEADER_NAME] and [l for l in files["config_generated.inc"].splitlines()[1:] if l.startswith("START_")] == []

# ---------------------------------------------------------------------------------------------- Sprite_Budget constants, table and assert (task 13.3 part B)
def test_the_sprite_budget_constants_are_in_the_header_and_the_include_file(fixture_game):
    files = generate(fixture_game.models, fixture_game.rooms)
    d = defines(files[HEADER_NAME])
    inc = dict(re.findall(r"(?m)^(\w+) = (\d+)$", files[INCLUDE_NAME]))
    for name in (*SPRITE_BUDGET_NAMES, "SPRITE_BUDGET_TOTAL", "CFG_BOSS_ROTATION_EXEMPTION"):
        assert name in d and inc[name] == str(d[name]), name
    assert d["CFG_BOSS_ROTATION_EXEMPTION"] == 1                  # the approved default (R30.15)
    assert sum(d[n] for n in SPRITE_BUDGET_NAMES) == d["SPRITE_BUDGET_TOTAL"]
def test_the_budget_table_has_the_seven_categories_in_r30_6_order_and_the_exemption(fixture_game):
    files = generate(fixture_game.models, fixture_game.rooms)
    d = defines(files[HEADER_NAME])
    assert SPRITE_BUDGET_NAMES == tuple(f"SPRITE_BUDGET_{n}" for n in ("PLAYER", "PLAYER_PROJECTILES", "BOSSES", "ENEMIES", "ENEMY_PROJECTILES", "DROPS_ITEMS", "EFFECTS"))
    text = files[SPRITE_BUDGET_FILE]
    assert ".export _sprite_budget_table" in text
    row = re.search(r"(?m)^    \.byte (.*)$", text).group(1)
    assert [int(x) for x in row.split(", ")] == [*(d[n] for n in SPRITE_BUDGET_NAMES), d["CFG_BOSS_ROTATION_EXEMPTION"], d["SPRITE_BUDGET_ROPE"]]
def test_the_budget_table_follows_physics_yaml(tmp_path):
    import shutil
    proj = tmp_path / "g"
    shutil.copytree(FIXTURE, proj)
    p = proj / "config" / "physics.yaml"
    p.write_text(p.read_text().replace("  enemies: 20\n", "  enemies: 20\n  effects: 2\n") + "boss_rotation_exemption: false\n")
    ctx = load(proj)
    row = re.search(r"(?m)^    \.byte (.*)$", generate(ctx.models, ctx.rooms)[SPRITE_BUDGET_FILE]).group(1)
    assert row.split(", ")[6] == "2" and row.split(", ")[7] == "0"
def test_the_sum_assert_is_in_phys_cfg_c_and_stops_a_total_over_64(tmp_path, fixture_game):
    engine = ROOT / "engine"
    text = generate(fixture_game.models, fixture_game.rooms)[HEADER_NAME]
    assert "typedef" not in text
    cc = lambda: subprocess.run(["cc65", "-t", "nes", "-O", "-W", "error", "-I", str(engine / "include"), "-I", str(tmp_path), "-o", str(tmp_path / "phys_cfg.s"),
                                 str(engine / "src" / "phys_cfg.c")], capture_output=True, text=True, timeout=120)
    (tmp_path / "config_generated.h").write_text(text)
    assert cc().returncode == 0
    assert re.search(r"SPRITE_BUDGET_TOTAL\s+64", text)
    (tmp_path / "config_generated.h").write_text(re.sub(r"(SPRITE_BUDGET_TOTAL\s+)64", r"\g<1>65", text))
    bad = cc()
    assert bad.returncode != 0 and "sprite_budget_total_at_most_64" in bad.stdout + bad.stderr

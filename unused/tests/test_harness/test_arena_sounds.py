"""Engine fix list item 11: the sound effects of the arena ROM. games/arena/config/audio.yaml lists seven effects (shot, hurt, lasso_hit, lasso_miss, swing, death, no_ammo: effect index 0 to 6; task 13.4 part D1), made from
the FamiStudio text files of games/arena/audio by build_tool/scripts/make_arena.py. One emulator run (test_harness/lua/arena_sounds.lua) records every call of famistudio_sfx_play while the
Player fires rapid_fire, takes one real hit in the cellar, grapples to a point, presses B with no point near and swings the Main_Weapon (the thin melee blade); the build output checks that the five effects are different from each other.
Needs cc65, FamiStudio and Mesen like the other harness tests."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
AUDIO = yaml.safe_load((ARENA / "config" / "audio.yaml").read_text())
NAMES = [s["name"] for s in AUDIO["sounds"]]
SPECIALS = [s["name"] for s in yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())["special_items"]]
GRAPPLING = 9
TEMPS = sorted(w["name"] for w in yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())["temporary_weapons"])
LUA = f"local LASSO_SEL = {SPECIALS.index('lasso') + 1}\nlocal GRAPPLING = {GRAPPLING}\nlocal RAPID_ROW = {TEMPS.index('rapid_fire')}\n" + (HARNESS_DIR / "lua" / "arena_sounds.lua").read_text()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_sounds")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result, out
def test_the_events_map_to_four_different_sounds_in_a_fixed_order():
    assert NAMES == ["shot", "hurt", "lasso_hit", "lasso_miss", "swing", "death", "no_ammo"]
    assert AUDIO["events"] == {"weapon_fire": "shot", "melee_swing": "swing", "damage": "hurt", "death": "death", "insufficient_ammo": "no_ammo", "grapple": "lasso_hit", "grapple_miss": "lasso_miss"}
    assert len({(ARENA / s["file"]).read_text() for s in AUDIO["sounds"]}) == 7                  # seven different files
@emulator
def test_each_event_requests_its_own_effect_once(built):
    run, out = built
    calls = [tuple(int(v) for v in c.split("@")) for c in run.info["sfx"].split(";") if c]
    m = {k[2:]: int(v) for k, v in run.info.items() if k.startswith("m_")}
    effects = lambda a, b: [e for e, _ in calls[a:b]]                                           # noqa: E731
    assert effects(m["start"], m["shot"]) == [NAMES.index("shot")]                              # one press of B: one shot, nothing else
    assert effects(m["before_hit"], m["hit"]) == [NAMES.index("lasso_hit")]                      # the pull to the ledge: the hit sound, not the miss sound
    assert effects(m["before_miss"], m["miss"]) == [NAMES.index("lasso_miss")]                   # no point near: the miss sound
    assert effects(m["before_hurt"], m["hurt"]) == [NAMES.index("hurt")]                         # one real hit in the cellar (contact damage): the hurt sound, once
    assert effects(m["shot"], m["before_hurt"]) == []                                            # the walk to the cellar makes no sound
    assert effects(m["hurt"], m["before_hit"]) == []                                             # the way back to the yard and on to the lasso Room: no sound
    assert effects(m["hit"], m["before_swing"]) == [NAMES.index("lasso_miss")]                   # the miss step (above), nothing else between the pull and the swing
    assert effects(m["before_swing"], m["swing"]) == [NAMES.index("swing")]                      # a melee Swing: the swing sound, not the shot sound
@emulator
def test_the_seven_effects_are_converted_to_seven_different_streams(built):
    _, out = built
    import re
    data, cur = {}, None
    for line in (out / "audio" / "sfx.s").read_text().splitlines():
        m = re.match(r"^@sfx_ntsc_(\w+):", line)
        if m:
            cur = m.group(1)
            data[cur] = []
        elif cur and line.strip().startswith(".byte"):
            data[cur].append(line.strip())
    assert list(data) == NAMES                                                                   # the effect index is the place in audio.yaml
    assert all(data.values()) and len({tuple(v) for v in data.values()}) == 7                    # seven different byte streams

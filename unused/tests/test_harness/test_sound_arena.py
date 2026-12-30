"""Task 13.4 part D1: the gameplay sound events of the arena ROM (`nesbuild build games/arena --arena`, -D SOUND_EVENTS). The Engine plays them through the SOUND_EVENT hooks of weapon.s (weapon fire,
melee swing, insufficient Ammo on WF_WARNING, R23.14), grapple.s (grapple hit and miss) and physics.s (damage and death); the arena's audio.yaml names an effect and a priority for each (decision 8 of
docs/spec-proposals/audio-13-4.md, R46.1, R46.9). The expected values come from audio.yaml and the generated audio_events.h (event ids), not from an earlier run.
  * the tables of the build: event id -> effect index -> priority are those of audio.yaml, and the ROM's own tables hold them;
  * each event plays its configured effect: fire, swing, grapple and grapple miss in test_arena_sounds.py (a real route through the arena); here insufficient Ammo (B with the dynamite selected and no
    Item_Ammo: effect no_ammo), damage (a real contact hit in the cellar) and death (the fatal hit): the event id of the hook, then the effect, one frame later;
  * priorities in a real fight (R46.9): in the cellar with B held and rapid_fire, a hit while the shot plays starts the hurt effect over it (5 over 2); fire events during the hurt effect are refused;
    a fatal hit while the hurt effect plays starts the death effect over it (7 over 5); fire events during the death effect are refused; across the whole fight no effect ever starts on a busy
    stream unless its priority is higher than that of the effect it replaces;
  * the arena's worst audio tick and frame cycles are measured in test_arena_audio.py (test_arena_dr9) and test_arena_cycles.py.
Long tests: none (each run is a few seconds)."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
AUDIO = yaml.safe_load((ARENA / "config" / "audio.yaml").read_text())
SOUNDS = [s["name"] for s in AUDIO["sounds"]]
PRIORITY = [s["priority"] for s in AUDIO["sounds"]]
EVENTS = ("weapon_fire", "melee_swing", "item_collect", "extra_life", "damage", "death", "ability_acquired", "boss_defeat", "insufficient_ammo", "grapple", "grapple_miss", "blocked")
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
SPECIAL_ROW = [s["name"] for s in WEAPONS["special_items"]].index("dynamite_blast") + 1
RAPID_ROW = sorted(w["name"] for w in WEAPONS["temporary_weapons"]).index("rapid_fire")
START_HEALTH = int(re.search(r"max_health:\s*(\d+)", (ARENA / "config" / "starting_state.yaml").read_text()).group(1))
PLAYED = {"weapon_fire", "melee_swing", "damage", "death", "insufficient_ammo", "grapple", "grapple_miss"}      # part D1; the rest (item, extra life, Ability, Boss defeat, locked Door) are part D2
def lua(name, prefix=""):
    return prefix + (HARNESS_DIR / "lua" / name).read_text()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("sound_arena")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    return out, out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl")
def header(out):
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"#define (\w+) (\d+)", (out / "generated" / "audio_events.h").read_text())}
def scene(built, name, timeout=120):
    out, rom, sym = built
    consts = (f"SCENE = '{name}'\nEFFECT_PRI = {{ {', '.join(str(p) for p in PRIORITY)} }}\nSPECIAL_ROW = {SPECIAL_ROW}\nRAPID_ROW = {RAPID_ROW}\nSTART_HEALTH = {START_HEALTH}\n")
    result = run_rom(rom, sym, consts + lua("arena_sound_events.lua"), timeout_s=timeout, allow_lag=True)       # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def parse(text):
    """'a@f:b:c:d,...' -> tuples of ints (the first number, then the frame, then the rest)."""
    return [tuple(int(v) for v in re.split("[@:]", item)) for item in text.split(",") if item]
def effect_of(event):
    return SOUNDS.index(AUDIO["events"][event])
def priority_of(event):
    return PRIORITY[effect_of(event)]
# ---- the tables
def test_the_events_of_the_arena_are_the_ones_of_part_d1_with_the_priorities_of_decision_8():
    assert set(AUDIO["events"]) == PLAYED
    assert {e: priority_of(e) for e in PLAYED} == {"death": 7, "damage": 5, "insufficient_ammo": 4, "grapple": 3, "grapple_miss": 3, "weapon_fire": 2, "melee_swing": 2}
    assert "low_health" not in AUDIO                                  # no RAM for the loop in the arena (sound.inc, SOUND_JINGLES)
    assert len({AUDIO["events"][e] for e in PLAYED}) == len(PLAYED)   # each event has its own effect
@emulator
def test_the_rom_holds_the_event_tables_of_audio_yaml_and_the_hooks_use_the_event_ids(built):
    out, rom, sym = built
    h = header(out)
    assert [h[f"AEV_{e.upper()}"] for e in EVENTS] == list(range(len(EVENTS)))
    ids = (out / "generated" / "audio_events_ids.inc").read_text()
    assert {m.group(1).lower(): int(m.group(2)) for m in re.finditer(r"^AEV_(\w+) = (\d+)$", ids, re.M)} == {e: k for k, e in enumerate(EVENTS)}
    data = rom.read_bytes()
    fixed_e = 16 + data[4] * 16384 - 8192                                                                  # file offset of the $E000 bank
    want_effect = [effect_of(e) if e in AUDIO["events"] else 0xFF for e in EVENTS]
    want_pri = [priority_of(e) if e in AUDIO["events"] else 0 for e in EVENTS]
    assert list(data[fixed_e + sym["audio_event_effect"] - 0xE000:][:len(EVENTS)]) == want_effect
    assert list(data[fixed_e + sym["audio_event_priority"] - 0xE000:][:len(EVENTS)]) == want_pri
    assert not {"_sound_jingle", "_sound_frame", "snd_jt"} & set(sym)                                      # the event half only (no RAM for more)
# ---- insufficient Ammo (R23.14)
@emulator
def test_insufficient_ammo_plays_its_sound_on_the_warning_and_not_on_a_shot(built):
    out, rom, sym = built
    h = header(out)
    r = scene(built, "ammo").info
    warn_ev, warn_pl = parse(r["ev_warn"]), parse(r["plays_warn"])
    assert [e[0] for e in warn_ev] == [h["AEV_INSUFFICIENT_AMMO"]], warn_ev                              # one press: one WF_WARNING, one event
    assert [p[0] for p in warn_pl] == [effect_of("insufficient_ammo")], warn_pl                          # the configured effect, started by the NMI
    assert warn_pl[0][1] - warn_ev[0][1] in (0, 1, 2), (warn_ev, warn_pl)                                  # on the frame of the event or the next one
    assert int(r["wpn_sel_after"]) == 0                                                                    # the Weapon fell back to the Main_Weapon (R23.13)
    ev, pl = parse(r["ev"]), parse(r["plays"])
    assert [e[0] for e in ev] == [h["AEV_INSUFFICIENT_AMMO"], h["AEV_MELEE_SWING"]], ev                   # then the Main_Weapon (a melee blade): a Swing is a melee swing event, not a warning
    assert [p[0] for p in pl] == [effect_of("insufficient_ammo"), effect_of("melee_swing")], pl
# ---- damage, death and the priorities in a real fight
@pytest.fixture(scope="module")
def fight(built):
    return scene(built, "fight").info
@emulator
def test_a_hit_plays_the_damage_effect_and_the_fatal_hit_the_death_effect(built, fight):
    h = header(built[0])
    ev, pl = parse(fight["ev"]), parse(fight["plays"])
    ids = [e[0] for e in ev]
    assert h["AEV_DAMAGE"] in ids and h["AEV_DEATH"] in ids and h["AEV_WEAPON_FIRE"] in ids, ids
    assert ids.count(h["AEV_DAMAGE"]) == 1 and ids.count(h["AEV_DEATH"]) == 1                              # one hit each: the fatal hit plays no damage sound
    assert ids.index(h["AEV_DAMAGE"]) < ids.index(h["AEV_DEATH"])
    death_at = ids.index(h["AEV_DEATH"])
    assert h["AEV_MELEE_SWING"] not in ids[:death_at] and h["AEV_INSUFFICIENT_AMMO"] not in ids and h["AEV_GRAPPLE"] not in ids       # nothing else in this fight
    assert set(ids[death_at + 1:]) <= {h["AEV_WEAPON_FIRE"], h["AEV_MELEE_SWING"]}                         # after the death: only attack presses (task 13A.7: the dead Player has no Temporary_Weapon,
                                                                                                             # so B swings the melee Main_Weapon)
    assert int(fight["dead_state"]) == 6                                                                   # PH_ST_DEAD
    effects = [p[0] for p in pl]
    assert effect_of("damage") in effects and effect_of("death") in effects
    assert effects.index(effect_of("damage")) < effects.index(effect_of("death"))
@emulator
def test_damage_wins_over_fire_and_death_over_damage_and_the_lower_ones_are_refused(built, fight):
    h = header(built[0])
    ev, pl = parse(fight["ev"]), parse(fight["plays"])
    fire, hurt, death = effect_of("weapon_fire"), effect_of("damage"), effect_of("death")
    # damage over fire: the hurt effect started while the stream was busy with the shot (priority 2 < 5)
    hp = next(p for p in pl if p[0] == hurt)
    assert (hp[2], hp[4]) == (1, priority_of("weapon_fire")) and hp[3] == priority_of("damage"), hp          # busy, replacing the shot, with the priority of damage
    # death over damage: the death effect started while the hurt effect still played (7 > 5)
    dp = next(p for p in pl if p[0] == death)
    assert (dp[2], dp[4]) == (1, priority_of("damage")) and dp[3] == priority_of("death"), dp
    # fire events during the hurt effect were refused: some came while it played (rapid_fire, every 6 frames), none started an effect
    hurt_f, death_f = hp[1], dp[1]
    fire_during_hurt = [e for e in ev if e[0] == h["AEV_WEAPON_FIRE"] and hurt_f <= e[1] <= death_f]
    assert fire_during_hurt, (hurt_f, death_f)
    assert not [p for p in pl if p[0] == fire and hurt_f < p[1] <= death_f], pl
    # attack events during the death effect (44 frames, the Player is dead): refused as well. Task 13A.7: the dead Player's B is a Swing of the melee Main_Weapon (melee_swing, the same
    # priority 2 as weapon_fire), the pistol fallback of the old start fired weapon_fire
    swing = effect_of("melee_swing")
    assert priority_of("melee_swing") == priority_of("weapon_fire")
    attack_during_death = [e for e in ev if e[0] in (h["AEV_WEAPON_FIRE"], h["AEV_MELEE_SWING"]) and death_f <= e[1] < death_f + 40]
    assert attack_during_death, (death_f, ev)
    assert not [p for p in pl if p[0] in (fire, swing, hurt) and death_f < p[1] < death_f + 40], pl
@emulator
def test_no_effect_ever_starts_on_a_busy_stream_unless_its_priority_is_higher(built, fight):
    pl = parse(fight["plays"])
    assert len(pl) >= 4, pl
    for effect, frame, busy, pri, prev in pl:
        assert pri == PRIORITY[effect], (effect, pri)                                                      # the priority of the request is the effect's own (audio.yaml)
        assert not busy or pri > prev, (effect, frame, pri, prev)                                          # R46.9: higher wins; equal and lower are dropped
# ---- DR9 for the whole audio tick (the sound code of the NMI included)
SONG_LIMIT = 3700                      # DR9, nesbuild.limits.SONG_UPDATE_LIMIT
MARS_FRAMES, INTRO_FRAMES = 2900, 500  # as test_arena_audio.py
@pytest.fixture(scope="module", params=range(len(SOUNDS)), ids=lambda k: SOUNDS[k])
def dr9(built, request):
    """Every effect of the arena is started by the NMI through the event path (sound_nmi: snd_req, snd_rpri) every 24 ticks, in turn, while Mars and then the Area_Intro jingle play."""
    out, rom, sym = built
    body = f"MARS_FRAMES = {MARS_FRAMES}\nINTRO_FRAMES = {INTRO_FRAMES}\nEFFECT = {request.param}\nSCENE = 'dr9'\n" + lua("arena_sound_events.lua")
    result = run_rom(rom, sym, body, timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
@emulator
def test_the_whole_audio_tick_is_under_3700_cycles_with_each_effect_started_by_the_event_path(dr9):
    mars, intro = int(dr9.info["mars_max"]), int(dr9.info["intro_max"])
    print(f"DR9 arena, sound code + update: Mars worst tick {mars} cycles over {dr9.info['mars_ticks']} ticks; jingle {intro} cycles over {dr9.info['intro_ticks']} ticks (limit {SONG_LIMIT})")
    assert int(dr9.info["mars_ticks"]) >= MARS_FRAMES - 100 and int(dr9.info["intro_ticks"]) >= INTRO_FRAMES - 50
    assert 0 < mars < SONG_LIMIT and 0 < intro < SONG_LIMIT, (mars, intro)

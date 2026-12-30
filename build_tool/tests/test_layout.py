"""Task 1.1: repository layout, engine independence, and pinned tool versions."""

from pathlib import Path

import pytest

from nesbuild import cli
from nesbuild.tools import REPO_ROOT, check_tools, load_pins

TOP_LEVEL = ["engine", "build_tool", "test_harness", "games"]
ENGINE_SUBDIRS = ["src", "include", "cfg", "schema", "docs", "third_party"]
HARNESS_SUBDIRS = ["lua", "recordings", "tests", "hardware"]


def test_top_level_directories_are_separate():
    for name in TOP_LEVEL:
        assert (REPO_ROOT / name).is_dir(), name


def test_engine_and_harness_subdirectories_exist():
    for name in ENGINE_SUBDIRS:
        assert (REPO_ROOT / "engine" / name).is_dir(), name
    for name in HARNESS_SUBDIRS:
        assert (REPO_ROOT / "test_harness" / name).is_dir(), name


def test_game_projects_live_under_games():
    assert (REPO_ROOT / "games" / "template").is_dir()
    assert (REPO_ROOT / "games" / "mage").is_dir()             # the trim of 2026-12 retired games/dust_and_iron to unused/games


def _engine_files():
    for p in (REPO_ROOT / "engine").rglob("*"):
        if p.is_file() and p.suffix in {".c", ".h", ".s", ".inc", ".cfg", ".md", ".yaml", ".yml", ".json"}:
            yield p


def test_engine_does_not_reference_game_projects():
    """R1.1, R1.4: Engine files name no Game_Project path."""
    offenders = []
    for p in _engine_files():
        text = p.read_text(errors="replace")
        for needle in ("games/", "dust_and_iron", "Dust & Iron"):
            if needle in text:
                offenders.append(f"{p.relative_to(REPO_ROOT)}: {needle}")
    assert not offenders, offenders


def test_engine_scan_detects_a_game_path(tmp_path, monkeypatch):
    """The scan above must fail when an Engine file does name a game path."""
    bad = REPO_ROOT / "engine" / "src" / "_probe.c"
    bad.write_text('#include "games/template/x.h"\n')
    try:
        offenders = [p for p in _engine_files() if "games/" in p.read_text(errors="replace")]
        assert bad in offenders
    finally:
        bad.unlink()


def test_installed_tools_match_pins():
    statuses = check_tools()
    bad = [s for s in statuses if not s.ok]
    assert not bad, bad


def test_cc65_family_is_pinned_together():
    pins = load_pins()
    names = {s.name for s in check_tools(pins) if s.name in ("cc65", "ca65", "ld65")}
    assert names == {"cc65", "ca65", "ld65"}


def test_version_mismatch_is_reported():
    pins = load_pins()
    pins["cc65"]["reported_version"] = "0.0"
    statuses = check_tools(pins)
    assert any(s.name == "cc65" and not s.ok for s in statuses)


def test_versions_command_exit_status(monkeypatch, capsys):
    assert cli.main(["versions"]) == 0
    out = capsys.readouterr().out
    assert "cc65" in out and "pinned" in out

    pins = load_pins()
    pins["cc65"]["reported_version"] = "0.0"
    monkeypatch.setattr(cli, "check_tools", lambda: __import__("nesbuild.tools", fromlist=["x"]).check_tools(pins))
    assert cli.main(["versions"]) == 1
    assert "MISMATCH" in capsys.readouterr().out

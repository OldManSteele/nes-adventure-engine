"""Pinned tool versions (R2.9): read tools.toml, query the installed tools, compare."""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_FILE = REPO_ROOT / "tools.toml"
FAMISTUDIO_VENDOR = REPO_ROOT / "engine" / "third_party" / "famistudio"   # the vendored sound engine (task 3.1)


@dataclass(frozen=True)
class ToolStatus:
    name: str
    pinned: str
    installed: str | None
    ok: bool


def load_pins(path: Path = TOOLS_FILE) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def _run_version(cmd: list[str]) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (out.stdout + out.stderr).strip()
    m = re.search(r"V?(\d+\.\d+(?:\.\d+)?)", text)
    return m.group(1) if m else None


def installed_cc65_tool(name: str) -> str | None:
    return _run_version([name, "--version"])


def check_tools(pins: dict | None = None) -> list[ToolStatus]:
    pins = pins or load_pins()
    result: list[ToolStatus] = []

    minimum = pins["python"]["minimum"]
    have = f"{sys.version_info.major}.{sys.version_info.minor}"
    need = tuple(int(x) for x in minimum.split("."))
    result.append(ToolStatus("python", f">={minimum}", have, sys.version_info[:2] >= need))

    release = pins["cc65"]["release"]
    reported = pins["cc65"]["reported_version"]
    for tool in ("cc65", "ca65", "ld65"):
        found = installed_cc65_tool(tool)
        # The 2.19 release reports 2.18, so the check compares the reported string and shows both.
        result.append(ToolStatus(tool, f"{release} (reports {reported})", found, found == reported))

    result.append(_famistudio_status(pins))

    result.append(_mesen_status(pins))
    return result


def verify_famistudio(pins: dict | None = None, root: Path | None = None) -> list[str]:
    """Compare every vendored FamiStudio file with its pinned sha256. Returns one message per problem (empty when all match)."""
    pins = pins or load_pins()
    root = Path(root) if root is not None else FAMISTUDIO_VENDOR
    problems = []
    for entry in pins["famistudio"]["files"]:
        f = root / entry["path"]
        if not f.is_file():
            problems.append(f"{entry['path']}: file is missing")
        elif _sha256(f) != entry["sha256"]:
            problems.append(f"{entry['path']}: sha256 does not match the pin")
    return problems


def _famistudio_status(pins: dict) -> ToolStatus:
    """FamiStudio is pinned by the vendored engine files: the status is ok only when every file matches its checksum."""
    version = pins["famistudio"]["version"]
    problems = verify_famistudio(pins)
    if not problems:
        return ToolStatus("famistudio", version, version, True)
    missing = all(p.endswith("file is missing") for p in problems)
    return ToolStatus("famistudio", version, "missing" if missing else "modified", False)


def platform_key() -> str:
    import platform
    machine = platform.machine().lower()
    machine = {"aarch64": "arm64", "amd64": "x64", "x86_64": "x64"}.get(machine, machine)
    system = {"darwin": "darwin", "linux": "linux"}.get(sys.platform, sys.platform)
    return f"{system}-{machine}"


def _mesen_platform(pins: dict) -> dict | None:
    return pins["mesen"]["platforms"].get(platform_key())


def mesen_executable(pins: dict | None = None) -> Path:
    pins = pins or load_pins()
    plat = _mesen_platform(pins)
    if plat is None:
        raise RuntimeError(f"no Mesen build is pinned for {platform_key()}")
    return REPO_ROOT / plat["executable"]


def _mesen_status(pins: dict) -> ToolStatus:
    version = pins["mesen"]["version"]
    plat = _mesen_platform(pins)
    if plat is None:
        return ToolStatus("mesen", version, f"no build for {platform_key()}", False)
    exe = REPO_ROOT / plat["executable"]
    found = None
    if exe.is_file():
        found = version if _sha256(exe) == plat["sha256"] else "other"
    return ToolStatus("mesen", version, found, found == version)


def setup_mesen(pins: dict | None = None) -> Path:
    """Download the pinned Mesen build, verify the archive checksum, unpack it, verify the executable."""
    import shutil
    import urllib.request
    import zipfile

    pins = pins or load_pins()
    plat = _mesen_platform(pins)
    if plat is None:
        raise RuntimeError(f"no Mesen build is pinned for {platform_key()}")
    exe = REPO_ROOT / plat["executable"]
    if exe.is_file() and _sha256(exe) == plat["sha256"]:
        return exe
    install_dir = REPO_ROOT / "tools" / "mesen" / platform_key()
    downloads = REPO_ROOT / "tools" / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    archive = downloads / Path(plat["download"]).name
    if not archive.is_file() or _sha256(archive) != plat["download_sha256"]:
        with urllib.request.urlopen(plat["download"], timeout=120) as r, archive.open("wb") as f:
            shutil.copyfileobj(r, f)
    if _sha256(archive) != plat["download_sha256"]:
        raise RuntimeError(f"checksum mismatch for {archive.name}")
    install_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(install_dir)
    inner = install_dir / "Mesen.app.zip"
    if inner.is_file():
        # `unzip` keeps the file permissions that the macOS app bundle needs; zipfile does not.
        import subprocess
        subprocess.run(["unzip", "-q", "-o", str(inner), "-d", str(install_dir)], check=True)
    exe.chmod(0o755)
    if _sha256(exe) != plat["sha256"]:
        raise RuntimeError("Mesen executable checksum mismatch after unpacking")
    return exe


def setup_famistudio_app(pins: dict | None = None, root: Path | None = None) -> Path | None:
    """Download the pinned FamiStudio application zip, verify its sha256 and unpack it (needed by task 3.2, not by the build).

    Returns the install directory, or None when no application is pinned for this platform.
    """
    import shutil
    import subprocess
    import urllib.request

    pins = pins or load_pins()
    root = Path(root) if root is not None else REPO_ROOT
    plat = pins["famistudio"].get("app", {}).get(platform_key())
    if plat is None:
        return None
    downloads = root / "tools" / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    archive = downloads / Path(plat["download"]).name
    if not archive.is_file() or _sha256(archive) != plat["download_sha256"]:
        with urllib.request.urlopen(plat["download"], timeout=300) as r, archive.open("wb") as f:
            shutil.copyfileobj(r, f)
    if _sha256(archive) != plat["download_sha256"]:
        archive.unlink()
        raise RuntimeError(f"checksum mismatch for {archive.name}")
    install_dir = root / "tools" / "famistudio" / platform_key()
    install_dir.mkdir(parents=True, exist_ok=True)
    # `unzip` keeps the file permissions that an application bundle needs; zipfile does not.
    subprocess.run(["unzip", "-q", "-o", str(archive), "-d", str(install_dir)], check=True)
    return install_dir


def setup_dotnet(pins: dict | None = None, root: Path | None = None) -> Path | None:
    """Download the pinned .NET runtime that the FamiStudio application needs (task 3.2, DR3), verify its sha256 and unpack it
    into tools/dotnet/<platform>. Returns the install directory, or None when no runtime is pinned for this platform."""
    import shutil
    import tarfile
    import urllib.request
    pins = pins or load_pins()
    root = Path(root) if root is not None else REPO_ROOT
    plat = pins["famistudio"].get("dotnet", {}).get(platform_key())
    if plat is None:
        return None
    install_dir = root / "tools" / "dotnet" / platform_key()
    if (install_dir / "dotnet").is_file():
        return install_dir
    downloads = root / "tools" / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    archive = downloads / Path(plat["download"]).name
    if not archive.is_file() or _sha256(archive) != plat["download_sha256"]:
        with urllib.request.urlopen(plat["download"], timeout=300) as r, archive.open("wb") as f:
            shutil.copyfileobj(r, f)
    if _sha256(archive) != plat["download_sha256"]:
        archive.unlink()
        raise RuntimeError(f"checksum mismatch for {archive.name}")
    install_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as t:
        if hasattr(tarfile, "data_filter"):
            t.extractall(install_dir, filter="data")
        else:
            t.extractall(install_dir)
    return install_dir
def _sha256(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def format_report(statuses: list[ToolStatus]) -> str:
    lines = []
    for s in statuses:
        found = s.installed if s.installed is not None else "-"
        flag = "ok" if s.ok else "MISMATCH"
        lines.append(f"{s.name:<11} pinned {s.pinned:<10} installed {found:<8} {flag}")
    return "\n".join(lines)

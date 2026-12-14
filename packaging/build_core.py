#!/usr/bin/env python3
"""Build duo-core: duo.py frozen with PyInstaller into a folder plus one archive.

    python -m pip install pyinstaller
    python packaging/build_core.py

Output: dist/duo-core/ (run dist/duo-core/duo-core) and dist/duo-core-<os>-<arch>.zip|.tar.gz.
A folder build (not one-file) starts fast and does not unpack into a temp folder on every run.
"""
import json
import os
import platform
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
# Standard-library parts duo.py never imports; leaving them out keeps the bundle small.
EXCLUDE = ["tkinter", "_tkinter", "turtle", "turtledemo", "idlelib", "pydoc_data", "lib2to3", "ensurepip",
           "test", "unittest", "curses", "_curses", "xmlrpc"]


def target():
    system = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}.get(platform.system(), platform.system().lower())
    machine = platform.machine().lower()
    machine = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(machine, machine)
    return f"{system}-{machine}"


def main():
    sp.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--name", "duo-core",
            "--distpath", str(DIST), "--workpath", str(ROOT / "build" / "pyinstaller"), "--specpath", str(ROOT / "build"),
            "--log-level", "WARN", *(["--strip"] if sys.platform != "win32" else []),
            *[f"--exclude-module={m}" for m in EXCLUDE], str(ROOT / "duo.py")], check=True)
    folder = DIST / "duo-core"
    exe = folder / ("duo-core.exe" if sys.platform == "win32" else "duo-core")
    out = sp.run([str(exe), "api", "version"], capture_output=True, text=True, timeout=60)
    info = json.loads(out.stdout or "{}")
    if out.returncode or info.get("api") != 1:
        sys.exit(f"smoke test failed: rc={out.returncode} out={out.stdout!r} err={out.stderr!r}")
    help_out = sp.run([str(exe), "--help"], capture_output=True, text=True, timeout=60)
    if help_out.returncode:
        sys.exit("smoke test failed: --help")
    with tempfile.TemporaryDirectory() as home:  # sqlite3 is bundled and the serve loop answers
        env = dict(os.environ, DUO_HOME=home)
        agents = sp.run([str(exe), "api", "call", "agents"], capture_output=True, text=True, timeout=60, env=env, input="")
        served = sp.run([str(exe), "serve"], capture_output=True, text=True, timeout=60, env=env,
                        input='{"id":1,"method":"agents"}\n')
        replies = [json.loads(l) for l in served.stdout.splitlines() if l.strip()]
        if agents.returncode or len(json.loads(agents.stdout)) != 2 or not any(r.get("id") == 1 and len(r.get("result", [])) == 2 for r in replies):
            sys.exit(f"smoke test failed: store/serve {agents.stdout!r} {served.stdout!r} {served.stderr!r}")
    name = f"duo-core-{target()}"
    if sys.platform == "win32":
        archive = Path(shutil.make_archive(str(DIST / name), "zip", DIST, "duo-core"))
    else:
        archive = DIST / f"{name}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(folder, arcname="duo-core")
    size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
    print(f"ok {info} folder={size/1e6:.1f} MB archive={archive.name} {archive.stat().st_size/1e6:.1f} MB")


if __name__ == "__main__":
    main()

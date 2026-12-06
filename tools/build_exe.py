"""Freeze the Python application and its runtime data into one onedir build."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import venv

ROOT = Path(__file__).resolve().parents[1]


def build_process_environment() -> dict[str, str]:
    # Build inputs come from the committed lock and the public index (or an
    # explicitly selected offline wheelhouse), never developer pip settings.
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("PIP_")}
    env["PIP_CONFIG_FILE"] = os.devnull
    return env


def install_build_requirements(python: Path, requirements: Path, wheelhouse: Path | None = None) -> None:
    command = [str(python), "-I", "-m", "pip", "install", "--require-hashes",
               "--only-binary=:all:", "--disable-pip-version-check", "--no-input",
               "--no-cache-dir", "-r", str(requirements)]
    if wheelhouse is None:
        command += ["--index-url", "https://pypi.org/simple"]
    else:
        command += ["--no-index", "--find-links", str(wheelhouse.resolve())]
    subprocess.run(command, check=True, env=build_process_environment())


def verify_tk(python: Path) -> None:
    """Refuse to freeze a runtime whose Tcl/Tk data is missing.

    PyInstaller can import the ``tkinter`` module from a stripped Python build
    but then produces an executable that cannot create a window. Catch that
    before spending time on Analysis and COLLECT.
    """
    result = subprocess.run(
        [str(python), "-I", "-c", "import tkinter; tkinter.Tcl()"],
        capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError("build interpreter cannot create a Tk window: "
                           + (result.stderr.strip() or result.stdout.strip()))


def write_build_info(workpath: Path, channel: str) -> Path:
    """Always regenerate identity, including stable builds reusing a preview's work directory."""
    if channel not in ("stable", "pre-release"):
        raise ValueError("unsupported build channel")
    text = (ROOT / "fnthink_battery.pyw").read_text(encoding="utf-8")
    versions = re.findall(r'^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"\r?$', text, re.MULTILINE)
    if len(versions) != 1:
        raise ValueError("expected one numeric VERSION in fnthink_battery.pyw")
    workpath.mkdir(parents=True, exist_ok=True)
    metadata = workpath / "build-info.json"
    metadata.write_text(json.dumps({"schema": 1, "channel": channel, "version": versions[0]}) + "\n",
                        encoding="utf-8")
    return metadata


def freeze_python(python: Path, distpath: Path, workpath: Path,
                  channel: str = "stable") -> None:
    """Freeze with the caller's freshly created and hash-verified interpreter."""
    for required in (ROOT / "fnthink.ico", ROOT / "version_info.txt"):
        if not required.is_file():
            raise FileNotFoundError(f"Generate the build asset first: {required}")
    specpath = workpath / "spec" / "FnthinkBattery.spec"
    specpath.parent.mkdir(parents=True, exist_ok=True)
    metadata = write_build_info(workpath, channel)
    # Runtime legal metadata already contains the full grants/NOTICE texts.
    # Developer audit inputs and duplicate plaintext exports stay in source.
    datas = [(str(metadata), "fnthink"), (str(ROOT / "updatelog.md"), "."),
             (str(ROOT / "fnthink/iconify_data/registry.json.gz"), "fnthink/iconify_data"),
             (str(ROOT / "fnthink/iconify_data/manifests"), "fnthink/iconify_data/manifests"),
             (str(ROOT / "docs/licenses"), "licenses"),
             (str(ROOT / "docs/credits.md"), "licenses"),
             (str(ROOT / "assets/app-icon.png"), "assets"),
             (str(ROOT / "assets/app-icon-header-dark.png"), "assets"),
             (str(ROOT / "assets/fonts"), "assets/fonts")]
    # Pillow's hook pulls every image plugin, and the AVIF plugin drags in the
    # libavif-backed _avif extension (7.5 MB). The app reads only PNG, ICO and
    # JPEG for tray and settings artwork and never opens AVIF, so the decoder
    # is dead weight in the installer.
    excludes = ["PIL.AvifImagePlugin", "PIL._avif"]
    spec = f"""from PyInstaller.utils.hooks import collect_data_files

a = Analysis([{str(ROOT / 'fnthink_battery.pyw')!r}],
    pathex=[], binaries=[],
    datas={datas!r} + collect_data_files('libusb_package'),
    hiddenimports=['hid', 'pystray._win32', 'serial', 'serial.tools.list_ports',
                   'usb.backend.libusb1', 'tkinter', 'tkinter.font', 'PIL.ImageTk'],
    hookspath=[], hooksconfig={{}}, runtime_hooks=[], excludes={excludes!r},
    noarchive=False, optimize=0)
# Binary collection can still sweep PIL/_avif*.pyd; drop it defensively.
a.binaries = [entry for entry in a.binaries if "avif" not in entry[0].lower()]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='FnthinkBattery',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=False,
    version={str(ROOT / 'version_info.txt')!r}, icon=[{str(ROOT / 'fnthink.ico')!r}])
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='FnthinkBattery')
"""
    specpath.write_text(spec, encoding="utf-8")
    env = build_process_environment()
    # Anaconda keeps the DLLs behind _ctypes, _ssl and _tkinter in
    # <prefix>\Library\bin rather than beside python.exe. PyInstaller resolves
    # dependent DLLs through PATH, so without this a frozen build starts with
    # "ImportError: DLL load failed while importing _ctypes". Prepend the
    # interpreter's own runtime directories and leave the caller's PATH intact.
    runtime_root = Path(sys.base_prefix)
    runtime_dirs = [runtime_root / "Library" / "bin", runtime_root / "DLLs", runtime_root]
    env["PATH"] = os.pathsep.join(
        [str(path) for path in runtime_dirs if path.is_dir()]
        + ([env["PATH"]] if env.get("PATH") else []))
    env["PYINSTALLER_CONFIG_DIR"] = str(workpath / "cache")
    subprocess.run([str(python), "-I", "-m", "PyInstaller", str(specpath), "--noconfirm", "--clean",
                    "--distpath", str(distpath.resolve()), "--workpath", str(workpath)],
                   check=True, env=env)


def generate_assets(python: Path) -> None:
    env = build_process_environment()
    for script, output in (("make_icon.py", "fnthink.ico"), ("make_version.py", "version_info.txt")):
        subprocess.run([str(python), "-I", str(ROOT / "tools" / script), str(ROOT / output)],
                       check=True, cwd=ROOT, env=env)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distpath", type=Path, default=ROOT / "dist")
    parser.add_argument("--workpath", type=Path, default=ROOT / ".build/pyinstaller")
    parser.add_argument("--channel", choices=("stable", "pre-release"), default="stable",
                        help="Bundled build identity; only pre-release builds offer an equal-version stable update")
    parser.add_argument("--wheelhouse", type=Path,
                        help="Install the hashed build requirements from this offline wheel directory")
    parser.add_argument("--prepare-local-build", action="store_true",
                        help="Generate assets using the same verified build environment")
    args = parser.parse_args()
    if not args.prepare_local_build:
        for required in (ROOT / "fnthink.ico", ROOT / "version_info.txt"):
            if not required.is_file():
                parser.error(f"Generate the build asset first: {required}")
    workpath = args.workpath.resolve()
    workpath.mkdir(parents=True, exist_ok=True)
    # A fresh environment forces every artifact through pip's hash checks.
    # Installing into an existing environment can skip already installed,
    # unverified requirements. Build environments never ship in the app.
    print(f"Build interpreter: {sys.executable} ({sys.version.split()[0]})", flush=True)
    with tempfile.TemporaryDirectory(prefix="build-environment-", dir=workpath) as directory:
        environment = Path(directory)
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        install_build_requirements(python, ROOT / "requirements" / "requirements-build.txt", args.wheelhouse)
        verify_tk(python)
        if args.prepare_local_build:
            generate_assets(python)
        freeze_python(python, args.distpath, workpath, args.channel)


if __name__ == "__main__":
    main()

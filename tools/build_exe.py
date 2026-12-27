"""Builds the Windows program: dist/Suffer Launcher/ and, packed for others, dist/Suffer-Launcher-<version>-win64.zip with its checksum.

    pip install -r requirements.txt pyinstaller
    python tools/build_exe.py [--no-build]

The program is started afterwards with an empty user folder and must pass its self-test (suffer/selftest.py)."""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD, DIST = ROOT / "build", ROOT / "dist"
PACKAGES = ("requests", "urllib3", "certifi", "charset-normalizer", "idna")


def make_icon(target: Path) -> None:
    """The painted logo as an .ico file with all sizes Windows asks for."""
    code = "import sys; sys.path.insert(0, sys.argv[1])\nfrom PySide6.QtGui import QGuiApplication\nfrom pathlib import Path\napp = QGuiApplication([])\n" \
           "from suffer.ui.liquid.icons import app_icon\nicon = app_icon()\nfor s in (16, 24, 32, 48, 64, 128, 256): icon.pixmap(s, s).toImage().save(str(Path(sys.argv[2]) / f'{s}.png'))\n"
    folder = target.parent / "icon"
    folder.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-c", code, str(ROOT), str(folder)], check=True, env=dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="1"))
    images = [(int(p.stem), p.read_bytes()) for p in sorted(folder.glob("*.png"), key=lambda p: int(p.stem))]
    at, head, body = 6 + 16 * len(images), struct.pack("<HHH", 0, 1, len(images)), b""
    for size, png in images:
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), at + len(body))
        body += png
    target.write_bytes(head + body)


def collect_licences(target: Path) -> None:
    """The licence texts of everything that is inside the exe."""
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copy(ROOT / "THIRD_PARTY_NOTICES.md", target)
    shutil.copy(ROOT / "ingame_menu" / "art" / "LICENSE-Roboto.txt", target)
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", target / "Python.txt")
    shutil.copytree(ROOT / "packaging" / "licenses", target, dirs_exist_ok=True)               # Qt, PySide6, FFmpeg
    for name in PACKAGES:
        for f in metadata.files(name) or ():
            if re.search(r"licen[cs]e|notice|copying", f.as_posix(), re.I) and f.locate().is_file() and f.suffix not in (".py", ".pyc"):
                shutil.copy(f.locate(), target / f"{name}-{f.name}")


def self_test(exe: Path) -> dict:
    """Starts the program with an empty user folder. The window opens outside the screen."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        report, t = Path(home) / "report.json", time.monotonic()
        code = subprocess.run([str(exe), "--self-test", str(report)], env=dict(os.environ, USERPROFILE=home, HOME=home), timeout=180).returncode
        out = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {"problems": ["it did not even start"]}
        shutil.copy(report.with_suffix(".png"), BUILD / f"{exe.stem}.png")
    print(f"  {exe.name}: {'passed' if code == 0 else 'FAILED'} in {time.monotonic() - t:.0f} s, background on the {out.get('surface')}, ready after {out.get('ready_after_s')} s")
    if code or out["problems"]:
        sys.exit("\n".join(out["problems"]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true", help="only test and pack what is in dist/")
    a = ap.parse_args()
    version = re.search(r'__version__ = "([^"]+)"', (ROOT / "suffer" / "__init__.py").read_text(encoding="utf-8")).group(1)
    folder, packed = DIST / "Suffer Launcher", DIST / f"Suffer-Launcher-{version}-win64.zip"
    if not a.no_build:
        BUILD.mkdir(exist_ok=True)
        make_icon(BUILD / "icon.ico")
        collect_licences(BUILD / "licenses")
        subprocess.run([sys.executable, "-m", "PyInstaller", str(ROOT / "packaging" / "suffer-launcher.spec"), "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"), "--noconfirm", "--log-level", "WARN", "--clean"],
                       check=True, env=dict(os.environ, SUFFER_BUILD_DIR=str(BUILD), SUFFER_VERSION=version))
    print("Testing")
    self_test(folder / "Suffer Launcher.exe")
    print("Packing")
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(p for p in folder.rglob("*") if p.is_file()):
            z.write(f, f"Suffer Launcher/{f.relative_to(folder).as_posix()}")
    checksum = hashlib.sha256(packed.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS.txt").write_text(f"{checksum}  {packed.name}\n", encoding="utf-8", newline="\n")
    print(f"  {packed.name}: {packed.stat().st_size / 1e6:.1f} MB, SHA-256 {checksum}")


if __name__ == "__main__":
    main()

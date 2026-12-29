"""Puts "Suffer Launcher" on the desktop. The shortcut starts the launcher from this folder with the installed Python, without a console window.

    python tools/make_shortcut.py

For everybody who runs the launcher from its source code, for example because Windows' Smart App Control blocks the exe. It always opens what is in
this folder, so it never becomes old. If the folder is moved, run this again."""
from __future__ import annotations
import os
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICON = ROOT / "assets" / "launcher.ico"
SCRIPT = """$ErrorActionPreference = 'Stop'
$file = Join-Path $(if ($env:S_FOLDER) { $env:S_FOLDER } else { [Environment]::GetFolderPath('Desktop') }) 'Suffer Launcher.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($file)
$s.TargetPath = $env:S_PYTHON; $s.Arguments = '"' + $env:S_MAIN + '"'; $s.WorkingDirectory = $env:S_ROOT; $s.IconLocation = $env:S_ICON; $s.Description = 'Suffer Launcher'
$s.Save()
$file"""


def make_icon(target: Path) -> None:
    """The painted logo as an .ico file with all sizes Windows asks for. Only needed after a change of the logo; the exe uses the same file."""
    code = "import sys; sys.path.insert(0, sys.argv[1])\nfrom PySide6.QtCore import QBuffer\nfrom PySide6.QtGui import QGuiApplication\napp = QGuiApplication([])\nfrom suffer.ui.liquid.icons import app_icon\nicon = app_icon()\n" \
           "for s in (16, 24, 32, 48, 64, 128, 256):\n    b = QBuffer(); b.open(QBuffer.OpenModeFlag.WriteOnly); icon.pixmap(s, s).toImage().save(b, 'PNG'); print(s, bytes(b.data()).hex())\n"
    out = subprocess.run([sys.executable, "-c", code, str(ROOT)], check=True, capture_output=True, text=True, env=dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="1")).stdout
    images = [(int(size), bytes.fromhex(png)) for size, png in (line.split() for line in out.splitlines() if line.strip())]
    at, head, body = 6 + 16 * len(images), struct.pack("<HHH", 0, 1, len(images)), b""
    for size, png in images:
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), at + len(body))
        body += png
    target.write_bytes(head + body)


def make_shortcut(folder: str = "") -> Path:
    """`folder` is only for tests: the desktop if it is empty."""
    python = Path(sys.executable).with_name("pythonw.exe")
    if sys.platform != "win32" or not python.exists():
        sys.exit("This needs Windows and a Python with pythonw.exe.")
    env = dict(os.environ, S_FOLDER=folder, S_PYTHON=str(python), S_MAIN=str(ROOT / "main.py"), S_ROOT=str(ROOT), S_ICON=str(ICON))
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + SCRIPT], env=env, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        sys.exit(r.stderr)
    return Path(r.stdout.strip())


if __name__ == "__main__":
    if "--icon" in sys.argv:
        make_icon(ICON)
    print("Created:", make_shortcut())

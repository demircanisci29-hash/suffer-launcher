# The Windows program: a folder with "Suffer Launcher.exe". Run it through tools/build_exe.py, which also makes the icon and the licence folder,
# tests the result and packs it. (A single exe file was tried as well: Windows' Smart App Control blocks it, because it is not signed.)
import os
import sys
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo

ROOT, WORK, VERSION = Path(SPECPATH).parent, Path(os.environ["SUFFER_BUILD_DIR"]), os.environ["SUFFER_VERSION"]
number = tuple(int(x) for x in VERSION.split("-")[0].split(".")) + (0,)
about = VSVersionInfo(ffi=FixedFileInfo(filevers=number, prodvers=number), kids=[
    StringFileInfo([StringTable("040904B0", [StringStruct(k, v) for k, v in {
        "FileDescription": "Suffer Launcher", "ProductName": "Suffer Launcher", "FileVersion": VERSION, "ProductVersion": VERSION,
        "OriginalFilename": "Suffer Launcher.exe", "Comments": "Not an official Minecraft product. Not approved by or associated with Mojang or Microsoft."}.items()])]),
    VarFileInfo([VarStruct("Translation", [0x409, 1200])])])

a = Analysis(
    [str(ROOT / "main.py")], pathex=[str(ROOT)], hookspath=[str(ROOT / "packaging" / "hooks")],
    datas=[(str(ROOT / "assets" / "backgrounds" / "blackhole"), "assets/backgrounds/blackhole"), (str(ROOT / "assets" / "ingame"), "assets/ingame"), (str(ROOT / "assets" / "packs"), "assets/packs"),
           (str(ROOT / "suffer" / "ui" / "liquid" / "BlackHoleScene.qml"), "suffer/ui/liquid"), (str(ROOT / "suffer" / "ui" / "liquid" / "BlackHoleCurve.frag.qsb"), "suffer/ui/liquid"),
           (str(WORK / "licenses"), "licenses")],
    excludes=["tkinter", "unittest", "pydoc", "numpy", "PIL", "cv2", "cryptography", "OpenSSL", "win32api", "win32con", "win32evtlog", "win32evtlogutil", "winerror", "PySide6.QtMultimediaWidgets"])
# never used here: software OpenGL (Qt Quick draws with Direct3D, without a driver the launcher paints by itself), Qt's translations, PDF pictures
unused = ("opengl32sw.dll", "translations", "qpdf.dll", "Qt6Pdf.dll", "Qt6VirtualKeyboard", "qtvirtualkeyboardplugin.dll", "qopensslbackend.dll")
a.binaries = [e for e in a.binaries if not any(u in e[0] for u in unused)]
# only files of Python and its packages: PyInstaller also takes DLLs of other programs that happen to be in the PATH (Windows itself has these)
python = {Path(p).resolve() for p in (sys.prefix, sys.base_prefix)}
a.binaries = [e for e in a.binaries if any(p in Path(e[1]).resolve().parents for p in python)]
a.datas = [e for e in a.datas if not any(u in e[0].replace("\\", "/").split("/") for u in unused)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Suffer Launcher", console=False, icon=str(WORK / "icon.ico"), version=about, upx=False)
COLLECT(exe, a.binaries, a.datas, name="Suffer Launcher", upx=False)

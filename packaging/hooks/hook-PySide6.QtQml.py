"""Packs only the QML modules the background scene needs. PyInstaller's own hook takes every module that is installed, also Qt WebEngine."""
from pathlib import PurePath

from PyInstaller.utils.hooks.qt import add_qt6_dependencies, pyside6_library_info

KEEP = {"QtQml", "QtQml/Models", "QtQml/WorkerScript", "QtQuick", "QtQuick/Window", "QtMultimedia"}

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
for found, target in zip(pyside6_library_info.collect_qtqml_files(), (binaries, datas)):
    target += [(source, folder) for source, folder in found if PurePath(folder).as_posix().split("/qml/")[-1] in KEEP]

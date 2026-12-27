# Third-party software

The Windows program contains the software below. The licence texts are in its folder `_internal/licenses`.

| Software | Licence | What for |
|---|---|---|
| [Python 3.12](https://www.python.org/) with OpenSSL and libffi | PSF-2.0, Apache-2.0, MIT | runs the launcher |
| [Qt 6 and PySide6](https://doc.qt.io/qtforpython-6/) | LGPL-3.0 | windows, drawing, video |
| [FFmpeg](https://ffmpeg.org/), part of Qt Multimedia | LGPL-2.1 or later | plays the background videos |
| [Requests](https://requests.readthedocs.io/) | Apache-2.0 | internet connections |
| [urllib3](https://urllib3.readthedocs.io/), [charset-normalizer](https://charset-normalizer.readthedocs.io/) | MIT | used by Requests |
| [certifi](https://github.com/certifi/python-certifi) | MPL-2.0 | list of trusted certificates |
| [idna](https://github.com/kjd/idna) | BSD-3-Clause | used by Requests |
| [Roboto](https://fonts.google.com/specimen/Roboto) | Apache-2.0 | letters of the menu inside Minecraft, changed into a picture |
| [PyInstaller](https://pyinstaller.org/) start program | GPL-2.0 or later, with an exception for programs made with it | starts the exe |

Qt, PySide6 and FFmpeg are used unchanged, as separate DLL files that can be replaced. Their source code: <https://download.qt.io/official_releases/> (Qt and PySide6, version 6.12.0; Qt's
FFmpeg version is named in its release notes).

`ingame_menu/gradle/wrapper` is the start program of [Gradle](https://gradle.org/) (Apache-2.0). It is only in the source code.

**Minecraft** is not part of this project. The launcher downloads it from Mojang's servers when an instance is started, and mods from Modrinth or CurseForge when the player installs them.

Suffer Launcher is not an official Minecraft product. It is not approved by or associated with Mojang or Microsoft.

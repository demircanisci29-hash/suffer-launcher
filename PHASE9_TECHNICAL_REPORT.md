# Phase 9 - technical report

What was built, why it was built this way, what was measured, and what is not verified. Changes for users: `PHASE9_CHANGELOG.md`.
Component reference: `docs/DESIGN_SYSTEM.md`.

**Test machine** (all numbers below): Windows 11 build 26300, RTX 3050 6 GB Laptop, 8 GB RAM, 1920 x 1080 at 125 %, Python 3.12.0rc3, PySide6 6.12.0.

## 1. Architecture

```
main.py                      start-up
suffer/window.py             MainWindow: navigation, appearance settings -> background/light/theme, resizing, dimming, notifications
suffer/ui/shell.py           title bar, status bar
suffer/ui/widgets.py         launcher-specific widgets          suffer/ui/stack.py   page transitions
suffer/ui/anim.py            Motion (global switches), Tween (interruptible animation), later()
suffer/ui/liquid/            design system and background        suffer/pages/        11 pages
suffer/core/config.py        9 new fields in the existing settings model
suffer/core/ingame.py        start arguments for the black hole menu inside Minecraft (docs/INGAME_MENU.md)      ingame_menu/   its sources
suffer/mods/manager.py       repaired mod updates (section 4)  suffer/utils/files.py   waits for files that are open for a moment
```

* `AppContext` stays the only link between pages, services and window. New signals: `notice` (notification), `backgroundStatus`, `backgroundRefresh`.
* Backend preserved: 8 of 12 non-UI packages and `launch_cli.py` are byte-identical to phase 8 (checked with `diff -r`). In `core/` only `config.py` changed and `ingame.py` is new, in `mods/`
  only `manager.py` changed, `utils/` got one new file, and `minecraft/launch.py` one line (a hint for crashes with the in-game menu).
* There is one settings store. `background` (video / static / procedural) keeps its old meaning because it is synced by Suffer Cloud and stored in existing
  files; `static` is now the black hole still, `procedural` the painted gradient. The other appearance fields are per device and are not synced.

## 2. Decisions and the measurements behind them

**Video behind about 110 translucent widgets, 1080p, 30 fps** (prototype, before the design was chosen):

| Technique | CPU (one core) | widget repaints / s | GUI delay p95 |
|---|---|---|---|
| QVideoSink + QPainter (phase 8) | 90-95 % | 580 | 14-17 ms |
| QOpenGLWidget + QPainter | 44 % | 0 | 10 ms |
| **Qt Quick scene (chosen)** | **13.5 %** | **0** | **0.8 ms** |

The Qt Quick scene keeps decoded frames on the graphics card; Python runs no code per frame. The QPainter version remains as a fallback.

**Readability.** First idea: measure the brightness of the video and darken it accordingly. Reading frames back turned out to block the GUI thread
(`QVideoFrame.toImage()` 120-400 ms, `map()` 9-160 ms). The final solution needs no measurement: `BlackHoleCurve.frag` maps every pixel to `c / (1 + limit * max(c))`,
and `contrast.py` computes `limit` so that even pure white ends up dark enough for secondary text (4.5:1 on average over a panel). Dark areas keep their brightness.
Tests compare this model with the really painted glass, and the GPU test reads the rendered result back. In the corner highlights of a panel the
contrast over a *pure white* video can drop to about 3.5:1. `#77758B` (muted) cannot reach 4.5:1 even on plain `#0B0B12`, so it is used only for placeholders and disabled text.

**Transitions.** The next video starts below the visible one and is blended in on top once its first frame has arrived. Closing the old file right away blocked the
GUI thread for 240-540 ms (driver tears the decoder down); pausing it instead costs 30-60 ms. While everything is paused, closing takes 10 ms - that is used by the sleep mode.

**Glass.** Every surface is rendered once per size and state into a pixmap that all equal surfaces share (LRU cache, 48 MB, 24 MB in low-power mode; about 17 MB are used after
visiting all pages). Hover, press and selection are separate light-only pixmaps blended on top. No QGraphicsEffect. While the window is being resized, the last pixmap is stretched.

**Pointer light.** One event filter on the native window (it never consumes events) moves one sprite in the GPU scene. In full quality the surface under the pointer gets
a highlight, too; only that area is repainted. The timer stops when the light has arrived.

## 3. Phase 8 and phase 9 compared

Same machine, same data (6 instances), Home page, 1240 x 760. Phase 8 played a 640 x 360 video, phase 9 plays 1920 x 1080.

| | Phase 8 | Phase 9 |
|---|---|---|
| CPU, video running (one core) | 52 % | 18-21 % |
| GUI delay p95 / max | 7.4 / 13.2 ms | 0.8 / 2.4 ms |
| Page change, blocking part, median / max | 146 / 295 ms | 29-42 / 64-102 ms |
| CPU after visiting all pages, background paused | 300 % (runaway Store requests) | 5 % |
| Working set: video running / all pages visited | 203 / 405 MB | 285 / 438 MB |
| Working set asleep (for example while Minecraft runs) | - | 285 MB (379 MB before) |
| Start until the window is visible (warm) | 4.3 s | 4.9 s |

Phase 9 needs more memory than phase 8 while it is in use: a second 1080p decoder (about 85-135 MB) and Qt Quick. One gap of 30-60 ms per video change remains (opening the file).
These numbers describe one computer; no frame rate is promised for others.

## 4. Mod updates

The first real use of the launcher showed three bugs in `suffer/mods/manager.py`, all from phase 8. They are reproduced by `tests/test_mod_updates.py`.

| Bug | Cause | Now |
|---|---|---|
| Mod deleted by its own update | the previous version was removed by file name *after* the download; with an unchanged name that was the new file | files are downloaded under a temporary name and put in place at the end, previous versions are deleted last; "the same file" is decided by the file system, not by comparing names |
| Fabric mod replaced by its NeoForge build | Vanilla has no loader, so Modrinth was asked without one and answered with the newest file of any loader | in a Vanilla instance every mod keeps its own loader (Modrinth's entry for the installed file, then the metadata in the jar); it also applies to dependencies, pinned ones included |
| Dependency installed twice | only mods installed by the launcher were known | files added by hand are identified by their hash, once per action; without a connection it works as before |

Checked on a copy of a real mods folder (57 files, Minecraft 1.21.11) with the real Modrinth, without downloading: in a Vanilla instance the old code offered 11 updates, 7 of them for
the wrong loader; the new code offers 9, none wrong. In a Fabric instance both offer the same 9, and for 5 of them the old code also planned dependencies that were already in the folder.

If an installed file is in use (Windows locks the jars of a running game), the update now stops with a message and changes nothing. Before, the old and the new version stayed side by side.

## 5. Tests

| | |
|---|---|
| Phase 8 suite | 261 tests and `test_core.py`, a script that checks itself when it is imported; unchanged files |
| New | 274 tests: design 17, components 38, background 36, window and pages 50, settings 7, cloud page 4 (against the real local cloud server), GPU 5, mods 57, in-game menu 36, resource pack 16, Windows program and shortcut 8 |
| Result | 535 tests: 511 passed, 20 failed, 4 skipped. All 274 new tests pass |

`python -m unittest discover -s tests -p "test_*.py"` needs about 4 minutes here and ends with `Ran 535 tests`, `failures=3, errors=17, skipped=9`:
these are the 20 failures explained below, the 4 skipped tests and the 5 GPU tests, which only run on request.

The 4 skipped tests are marked in the project itself as not for Windows (they need POSIX shell scripts).

The GUI tests run on Qt's invisible `offscreen` platform with temporary folders; they never touch `~/.suffer_launcher`. The 5 GPU tests need a screen and run
only with `SUFFER_GPU_TESTS=1`; they passed on the test machine.

**The 20 failures are the same 20 tests that fail with the untouched phase 8 code on this Windows PC.** They assume Linux:
* 15 use `/usr/bin/java` or a shell script as fake Java (`test_engine_integration` 12, `test_java_accounts_crash` 2, `test_download_center` 1). In a copy with the path of the installed JDK 21,
  10 of them pass; the other 5 fail because of path separators, several installed JDKs and the shell scripts.
* 5 in `test_worlds_screens` create symbolic links, which Windows allows only to administrators or in developer mode (WinError 1314).

**Also checked by hand/script on the real desktop:** round corners and shadow (drawn by Windows 11), maximise without covering the task bar, restore, minimise (video pauses), clean exit
while loading and while playing, all pages at 1040 x 660 / 1240 x 760 / 1536 x 816, all three themes, a bright 1440p video from outside the project, live search in the Mod Store.
A complete launch was run through the new Launch button with the real engine: fake Mojang server → download → verification → Java 21 process → log → finished, and the same with a crashing game.

**The real game** was started by the launcher's engine many times with Fabric, Minecraft 1.21.11 and 26.3, to check the in-game menu: `docs/INGAME_MENU.md`.

**Not verified**
* Microsoft sign-in and CurseForge (needs a key).
* Windows 10, Linux, macOS; PySide6 versions other than 6.12; computers without a dedicated graphics card; screens with other scaling.
* Screen readers (names and roles are set and tested, but no reader was used).

## 6. Known limits
* On systems other than Windows 11 the window has hard round corners without a shadow.
* File dialogs are the native ones of the operating system.
* Without a usable graphics driver every video frame repaints the window. If that is too slow, the launcher switches to the still image for the session and says so.
* The Mod Store shows one source at a time; modpacks are not supported (unchanged).

## 7. Diagnosis
* `SUFFER_BACKGROUND_SURFACE=software` or `gpu` forces one of the two background surfaces.
* Settings → Appearance → Playlist shows the current file, the number of videos and why files were skipped.
* `~/.suffer_launcher/logs/launcher.log` contains graphics driver problems and unplayable files.

## 8. Packaging
`tools/build_exe.py` makes the Windows program with PyInstaller (`packaging/suffer-launcher.spec`): a folder with "Suffer Launcher.exe", about 150 MB, packed as a ZIP file. Afterwards it starts
the program with an empty user folder and `--self-test` (`suffer/selftest.py`): every page is shown, the video must play, encryption, certificates and the files for the in-game menu must be there.
GitHub does the same on a clean Windows computer for every version tag (`.github/workflows/windows.yml`) and adds the result to the release.

The published program 0.4.0-dev was also unpacked and started once on such a computer, with an empty user folder and an instance with Fabric 26.3: in 30 seconds it downloaded Mojang's Java 25,
Minecraft and Fabric (750 MB) and started the game, which loaded the in-game menu. That computer has no graphics card, so the game could not open its window there.

* Only files of Python and its packages are packed. Without that rule PyInstaller also took DLLs of unrelated programs that were in the `PATH` of the build computer.
* Of Qt's QML modules only `QtQuick` and `QtMultimedia` are packed (`packaging/hooks`); taking all of them would also pack Qt WebEngine, whose main file alone has 200 MB.
* The program is not signed. On the test computer Smart App Control was on: it allowed two builds of the folder version and blocked a third, and blocked the single exe file that was tried first.
  That is why there is no single file, and why the README explains how to run the launcher from its source code.

This is a development version (`0.4.1-dev`): the interface was tested as described above, but it is not claimed to be production-ready.

## 9. Acceptance criteria

| Criterion | State |
|---|---|
| Default interface is no longer the Cloud theme; default is Liquid Black Hole | done (Cloud code removed) |
| Several background videos, working transitions | done, tested with real files on both surfaces |
| All pages use the new visual language, all buttons are liquid glass | done; a test forbids raw Qt controls in pages and dialogs |
| No PNG button backgrounds | done; a test forbids PNG artwork in the interface |
| Mouse glow works and can be disabled | done, tested |
| Interface stays responsive | measured, see section 3 |
| Existing Minecraft functionality preserved | engine unchanged apart from the repaired mod updates and one crash hint; launch checked end to end with the project's fake server |
| Existing tests pass or failures are documented | of the 261 phase 8 tests 237 pass, 4 are skipped and 20 fail; the same 20 fail with the phase 8 code on this computer, see section 5 |
| Final archive | created |

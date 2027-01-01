# Changelog

## 0.5.0-dev (not published yet)
### Added
- **Opening scene in Minecraft** (Fabric with 26.3 or 1.21.11), a short film in place of the loading screen: Steve on an island in space, different camera positions while the game loads, then a kick in slow motion
  sends a small black hole into the Mojang logo. It swallows the logo, the island and Steve and becomes the background of the title screen. A click or the space bar hurries it. Settings → Appearance → *Opening scene in Minecraft*. docs/INGAME_MENU.md.
- **Resource pack "Suffer Black Hole"** (26.3 and 1.21.11, every loader and Vanilla): a black hole behind the inventory, chests and every other window of the game, with slots, hotbar, buttons and messages
  of dark glass, in the colours of the launcher's theme. Resource Packs → *Add black hole pack*. docs/RESOURCE_PACK.md.
- *New instance* and *Change version* list **every version of Minecraft** (105 releases at the moment, with the check box also snapshots, betas and alphas) instead of a short list, and say at once when a loader
  does not exist for the chosen version.
- Mods that were added while a profile was Vanilla **come along when it gets a loader**. Up to now they stayed in the folder of the Vanilla set without a word, and the game looked as if it had no loader at all.
  For profiles where this has happened already, Launch asks once whether the stored mods should be used, and the Mods page has a button for it. Older copies of the same mod, mods that exclude each
  other and mods whose requirements are missing are switched off instead of stopping the game; files for other loaders stay where they are. docs/MODS.md.
- The title screen inside Minecraft names the loader next to the version.
### Fixed
- Mods page: no false alarms any more for MixinExtras (part of every loader), for libraries that a mod brings along inside its own file, and for files that are made for several loaders at once.
- NeoForge for Minecraft 26.x was not found.
- Menu inside Minecraft: a mod that paints buttons itself (MaceFlow) was visible through the buttons of the title screen and showed "?" for Turkish letters in the other menus; *Reimagined Intro* played a second intro
  after the opening. docs/INGAME_MENU.md.
- 49 more tests.

## 0.4.1-dev (2026-12-29)
### Fixed
- Menu inside Minecraft: it could disappear until the next start of the game, because one image of the video arrived with a wrong length (seen once in a real game after leaving a
  world; the cause was not found, docs/INGAME_MENU.md). Such an image is now left out, the image no longer depends on that length, and after any other problem the menu comes back
  after ten seconds, at most twice.
### Added
- Home shows which menu a profile opens with (*Black hole menu* or *Original menu*), and starting a profile that cannot have the black hole menu says why.
- `tools/make_shortcut.py` puts a desktop shortcut for the launcher in this folder.
- 4 more tests.

## 0.4.0-dev (2026-12-27) – Cloud Evolution
### Added
- Real Minecraft engine: Mojang manifest (release/snapshot), client/libraries/assets/natives download with sha1/size verification,
  launch-argument generation (modern + legacy), log4j config, legacy asset layouts.
- Java: detection (JAVA_HOME, PATH, common vendor folders, SDKMAN, launcher runtimes), version probing, automatic compatible
  selection, official Mojang runtime download, manual override (per launcher / per instance), min/max RAM, JVM arguments.
- Loaders: Fabric, Quilt (official meta API), Forge, NeoForge (official installers).
- Download engine: resume, retry with backoff, atomic writes, hash verification, speed limit, speed/ETA, cancellation.
- Live game console (Logs window), readable crash analysis (crash reports, hs_err, common causes), Cancel / Stop game.
- Secret-redacting logging (rotating file in ~/.suffer_launcher/logs); path-traversal and zip-slip protection.
- Settings: Java selection, minimum RAM, JVM arguments, download speed limit, log level.
- 261 automated tests (stdlib `unittest`; 221 more since phase 9), including end-to-end runs against a local fixture server with a real JVM.
- Per-version mod sets: separate `mods` and `dependencies` folders for every Minecraft version + loader; automatic switching on
  *Change version…* and before launch (no manual moving). Dependencies can be marked per mod.
- Accounts (phase 4): Microsoft device-code sign-in (Xbox Live → XSTS → Minecraft Services), multiple accounts, silent token refresh with
  refresh-token rotation, readable error messages (XSTS codes, unapproved app id, no Minecraft licence), offline accounts clearly
  labelled, Accounts page, per-launch session resolution on a worker thread. Tokens in DPAPI/keychain/memory only, never in accounts.json or logs.
- Phase 5: **Mod Store** (Modrinth + CurseForge with the user's own key), dependency resolution, update checks (hash-based on Modrinth), install
  history, uninstall with unused-dependency cleanup, mod problem detection (loader/duplicate/missing/version/breaks); instances: duplicate,
  export/import, backup/restore with rollback, per-instance Java/RAM/JVM args, custom icons. docs/MODS.md.
- Phase 6: **Download Center** (Downloads page): job queue with concurrency limit, live progress/speed/time left, pause/resume (Range) – with an
  honest flag when a server cannot resume –, cancel, retry, shared speed limit, persistent history; game, Java runtime, loader and mod
  downloads all appear there; *Download version* pre-installs a Minecraft version. docs/DOWNLOADS.md.
- Phase 7: **Suffer Cloud** – self-hostable dependency-free WSGI backend (accounts with scrypt, hashed expiring tokens, rate limits, HTTPS enforcement, quotas,
  blob store abstraction, document sync with versions, backups catalogue) and launcher client: two-way sync of settings/instances/profiles with conflict
  detection and resolution UI, offline queue, cloud backups of config/worlds with verified restore (undo folder). Secrets are never synced (tested). docs/CLOUD.md, docs/CLOUD_DEPLOY.md, deploy/.
- Phase 8: **Worlds** (level.dat info, back up / restore with undo folder, export / import, guarded delete) and **Screenshots** (lazy thumbnails, preview, export,
  confirmed delete) pages. docs/WORLDS_SCREENSHOTS.md.
- Phase 9: **Liquid Black Hole** – new interface (liquid glass design system, vector icons, new window layout, all 11 pages and every dialog), GPU video
  background with playlist and crossfades, pointer light, Appearance settings, GUI tests. The Cloud interface was removed. PHASE9_CHANGELOG.md, docs/DESIGN_SYSTEM.md.
- **Black hole menu inside Minecraft** for Fabric instances with Minecraft 26.3 or 1.21.11: video, pointer light that the hole swallows, glass buttons.
  Settings → Appearance, docs/INGAME_MENU.md.
- **Windows program**: `tools/build_exe.py` builds "Suffer Launcher.exe" (PyInstaller, folder version), starts it with an empty user folder and lets it test itself
  (`--self-test`). GitHub builds it for every version tag (.github/workflows/windows.yml). Licences of what is inside: THIRD_PARTY_NOTICES.md.
### Fixed
- Launch: a double click started the game and cancelled it at once, because the button turns into *Cancel* at the first click. A cancelled launch is now also said.
- Mod updates: an update with an unchanged file name deleted the mod; in Vanilla instances Fabric mods were replaced by NeoForge/Quilt builds; dependencies added
  by hand were installed twice; installed files are now replaced only after every download is complete. PHASE9_CHANGELOG.md, docs/MODS.md.
- Play: a signal was connected to a lambda and touched widgets from the launch worker thread; launch errors are now shown in a
  dialog (with the last log lines and the log path) and the Logs window also shows launcher steps. Progress ticks no longer scan
  mod/pack folders on the GUI thread.
- Smoothness: cloud buttons and glass panels render once into cached pixmaps (previously ~15 vector operations per repaint on every
  background frame); painted label shadows instead of QGraphicsDropShadowEffect; page transitions use two cached snapshots instead of an
  opacity effect on a live page; sky video is 640x360 and drawn without smooth-scaling/clip when corners are square; if the window repaints
  slower than ~14 fps for a few seconds the background switches to the static sky for that session.
### Added (tools)
- `launch_cli.py`: launches/prepares an instance without the GUI using the same engine (diagnoses engine vs UI problems).
### Changed
- The simulated launch service was removed; every progress value now comes from real work.
- Instance/Settings models gained optional fields (0.3.0 data loads unchanged).
- Codename: Cloud Evolution → Liquid Black Hole (phase 9).
### Not yet done
See docs/PLAN.md. The Windows program is not signed.

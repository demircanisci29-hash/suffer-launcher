# Suffer Launcher 0.4.0 "Liquid Black Hole" – implementation plan & status

Status legend: ✅ done and tested · 🟡 implemented, not verifiable in the dev sandbox · ⬜ not started

## Findings from the phase-1 inspection of 0.3.0
* UI layer (PySide6, Cloud widgets, 5 pages) existed; the Qt-free core was small (config, instances, local mod/pack files).
* `LaunchService` was a **simulation** → removed in 0.4.0-dev. Launching, downloading, versions, Java, accounts, cloud: absent.
* Java path / RAM settings existed but were not used by anything.

## Architecture (adapted to the existing layout)
    suffer/
      core/        config, instances (models + persistence), packs (local mods / resource packs)
      minecraft/   endpoints, paths, versions (manifest), metadata (rules/libs/inheritance/args), installer,
                   loaders (Fabric/Quilt API; Forge/NeoForge installers), launch (command, process, crash analysis)
      java/        detect (find + probe + select), runtime (official Mojang runtime download)
      downloads/   engine (verified, resumable, rate-limited, cancellable downloads)
      accounts/    session (AuthSession, offline profiles)  → phase 4 adds Microsoft + secure storage
      services/    engine (Qt-free orchestration), launch (Qt wrapper: signals/threads)
      utils/       safepath (traversal / zip-slip), logging_setup (secret redaction)
      ui/, pages/  Liquid Black Hole design system (ui/liquid), window parts, 11 pages  → docs/DESIGN_SYSTEM.md
Rule: everything in core/minecraft/java/downloads/accounts/utils/services.engine is Qt-free and unit-testable.

## Phases
| # | Phase | Status |
|---|-------|--------|
| 1 | Inspect repository | ✅ |
| 2 | Plan + docs | ✅ (this file) |
| 3 | Minecraft engine: manifest, install, Java detect/runtime, loaders, launch, logs, crash reports | ✅ engine tested with a local fixture server and real Java 21 · 🟡 live Mojang/Fabric/Quilt/Forge/NeoForge endpoints |
| 4 | Accounts: Microsoft device-code flow → Xbox → XSTS → Minecraft; secure token storage; multi-account; offline profiles; Accounts page | ✅ chain, refresh/rotation, errors, storage logic, offline accounts tested against scripted endpoints · 🟡 real Microsoft/Mojang (needs an approved Azure app id), Windows DPAPI call, Qt UI |
| 5 | Instance manager (duplicate/export/import/backup/change version/loader/icons) + mod manager (Modrinth, CurseForge, updates, deps, history) + Mod Store page | ✅ core + providers + manager tested against scripted APIs/local files · 🟡 real Modrinth/CurseForge servers, Qt UI |
| 6 | Download Center page (queue, pause/resume, history) | ✅ queue manager, pause/resume (Range), retry, limits, tracked flows, history tested with a local server; page covered by GUI tests |
| 7 | Suffer Cloud: REST backend (dev server + deployment guide), sync engine, conflicts, offline queue, Cloud Sync page | ✅ backend over real HTTP, sync engine with two devices, conflicts, offline queue, privacy checks, backups tested; page tested against the local server · 🟡 deploy templates (Docker/systemd/Caddy not run) |
| 8 | Worlds + Screenshots pages | ✅ NBT reader, world backup/restore/export/import/delete, screenshots tested; pages covered by GUI tests |
| 9 | Liquid Black Hole: new interface for the window, all pages and dialogs; GPU video background; appearance settings; GUI tests; performance pass | ✅ run and measured on Windows 11 / RTX 3050 with PySide6 6.12 · real sessions with Minecraft 1.21.11 and 26.3 (Vanilla, Fabric) · 🟡 other systems |
| 10 | Release: changelog, Windows build (PyInstaller, tested by GitHub on a clean Windows), README with films | ✅ · ⬜ signing the program (needs a certificate) |

## Design decisions (phase 3)
* **Shared data** (`versions/ libraries/ assets/ runtime/`) under the game dir; **per-instance game dir** `instances/<id>/` (mods, saves, options.txt…).
* **Verification:** sha1/size for every file Mojang describes; asset objects are content-addressed (size check on re-runs for speed).
* **Security:** every destination is validated against its base dir (`safe_join`); archives extracted with traversal/symlink/zip-bomb checks; tokens registered with the redactor and masked in the launcher log, game console and command logging.
* **Java:** manual path > automatic. Automatic = installed Java with exact major, else the nearest newer, else the official Mojang runtime for the version's `javaVersion.component`. A manual Java older than required is refused with an explanation.
* **Loaders:** Fabric/Quilt use the official meta profile JSON; Forge/NeoForge run the official installer headless (`--installClient`).
* **Compatibility:** all new settings/instance fields have defaults; 0.3.0 `settings.json` and `suffer_instances.json` load unchanged (tested).

## Per-version mod sets (added after phase 3, user request)
Each instance keeps a separate **mods + dependencies** set for every (Minecraft version, loader) pair
(`instances/<id>/mod-sets/<version>-<loader>/{mods,dependencies}`). The live `mods/` folder always equals the active set;
switching (Change version…, or launching) moves files between the stored set and `mods/` automatically. Implemented in
`core/modsets.py`; covered by tests (switching back and forth, disable toggles, name clashes, interruption mid-switch, corrupt manifest,
0.3.0 data, rollback when a file is locked). Dependencies are marked per file (Mods page → right-click → *Mark as dependency*).
Not versioned (shared by all sets): `config/`, `saves/`, `resourcepacks/`, `options.txt`. The Mod Store installs into the active set (implemented).

## Known limitations after phase 3
* Microsoft sign-in needs the launcher's own Azure application ID **approved by Mojang** (docs/ACCOUNTS.md); without it only offline accounts work. Windows DPAPI storage and the real Microsoft endpoints could not be exercised in the dev sandbox.
* Not exercised against the real internet in the dev sandbox (no network): official Mojang, Fabric, Quilt, Forge, NeoForge endpoints and the Mojang Java runtime index. The code follows their documented formats; the first real run is the real test.
* The PySide6 UI was first executed in phase 9 (Windows 11). Linux and macOS are still untested.
* Forge/NeoForge install is as reliable as the upstream installers; versions before 1.5.2 are not supported. NeoForge for 1.20.1 (old coordinates) is not supported.
* New-instance dialog still offers a built-in version list (live manifest in the dialog: not done).
* Mod Store: Modrinth/CurseForge were exercised only against scripted fixtures shaped like their documented API; CurseForge needs the user's own key. Problem detection is heuristic. No modpack (.mrpack / CurseForge pack) import yet; resource packs/shaders are not in the store yet.

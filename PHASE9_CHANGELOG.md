# Phase 9 - Liquid Black Hole

The Cloud/Sky interface was replaced by a new design system. The game engine was not touched: `suffer/minecraft`, `downloads`, `java`, `accounts`,
`worlds`, `screens`, `cloud`, `services`, `suffer_cloud` and `launch_cli.py` are byte-identical to phase 8, apart from one new line in `suffer/minecraft/launch.py` (a hint
for crashes with the in-game menu). The one larger exception is the repair of the mod updates described below (`suffer/mods/manager.py`, plus the small helper `suffer/utils/files.py`).

## The black hole menu inside Minecraft (27 December 2026)
- When Minecraft opens, its title screen shows the black hole: a video in the colours of the launcher theme, light that leaves the mouse pointer and is swallowed by the hole,
  glass buttons, a word mark and a short opening. Options, worlds, servers and the pause menu use the same glass.
- For **Fabric** instances with Minecraft **26.3** or **1.21.11**; no other mod is needed and nothing is copied into the mods folder. Every other instance starts as before.
- Settings → Appearance → *Black hole menu in Minecraft* switches it off. If it has a problem, Minecraft's own menu takes over. Everything about it: `docs/INGAME_MENU.md`.
- **Fixed: a double click on Launch started the game and cancelled it at once**, because the button turns into *Cancel* at the first click. The second click of a double click is now
  ignored, also on *Cancel*, and a cancelled launch is said in a notification.
- 29 new tests.

## Mod updates repaired (26 December 2026, bugs of phase 8 that damaged a real mods folder)
- **An update could delete the mod.** If the new version had the same file name as the old one, the launcher deleted the file it had just downloaded.
- **An update could install the wrong loader.** In a Vanilla instance the loader was ignored, so Fabric mods became NeoForge or Quilt builds. Every mod now
  stays with its own loader, and so do the dependencies that come with it.
- **A dependency could be installed twice**, next to a copy that was added by hand. Modrinth now recognises those files.
- An update happens completely or not at all: installed files are replaced only after every download is complete. If a file is in use, nothing changes and
  the message says to close Minecraft.
- Installing into a Vanilla instance now says that Vanilla does not load mods and which loader the file is for; the version list names the loader, too.
- 30 tests; 24 of the 29 engine tests fail with the old code.

## New
- **Design system** `suffer/ui/liquid`: central tokens (colours, sizes, timings), layered glass painter with a shared cache, 49 vector icons, isometric
  blocks for the loaders, logo and window icon, and all components listed in the phase 9 brief. Reference: `docs/DESIGN_SYSTEM.md`.
- **Black hole background**: plays every video of a folder in natural order, blends from one to the next (default every 10 s, 0.9 s crossfade), loops, skips
  broken files and names them, falls back to a still image or a painted gradient. Runs on the graphics card (Qt Quick); without one it is painted in software.
- **Three original 1080p clips** and a still image, rendered by the new `tools/make_blackhole_videos.py` (no third-party footage).
- **Guaranteed readability**: a small shader compresses highlights, so text on the glass keeps its contrast over any video, also a white one.
- **Pointer light**: one shared light behind the glass, stronger over glass, plus a highlight on the surface under the pointer. Sleeps when the pointer rests.
- **Main window**: title bar with logo, version, account and window buttons; navigation with labels and a gliding pill; status bar with instance, version,
  loader, launch status, progress, downloads and a Launch button on every page. The window can be resized at all edges and corners.
- **Home**: large launch area, instance details, mods/packs/memory, recent instances, account and download status, quick actions.
- **Settings**: six sections. *Appearance* has theme (Liquid Black Hole, Blueshift, Redshift), glass intensity, mouse glow, animations, performance mode,
  background video on/off, video folder, playlist refresh and status, time per video, crossfade and the picture used without video.
- **Notifications** for short messages that used to be dialogs ("All mods are up to date", "Backup saved" ...).
- Reduced motion: the setting of the operating system is respected.
- Performance modes, sleep mode: in the background the video pauses, and after 8 seconds its memory is released (about 95 MB) while the picture stays.
- 156 new tests for the interface, the background engine and the settings (215 together with the mod updates and the in-game menu).

## Changed
- All 11 pages and all 19 dialogs use the new components. No action, field or signal connection was removed.
- "Play" is now called "Launch". Yes/No questions name the action ("Delete", "Restore", "Remove"), and Enter never confirms something destructive.
- Home greets a first start without instances with "Welcome" instead of "Welcome back".
- Mods and Resource Packs: every row has a "..." button for the menu that was only available by right-click.
- Sliders and dropdowns react to the mouse wheel only when they have the focus, so scrolling a page cannot change a setting by accident.
- Lists are rebuilt only when something changed; slider settings are saved after a short pause instead of on every step.
- `Settings` has 9 new optional fields. Old files load unchanged; `background` keeps its three values because Suffer Cloud syncs it.
- `AppContext(user_dir=...)` can be created with another data folder (used by the tests).

## Fixed (bugs of phase 8 that showed up when the interface was run for the first time)
- Instance menu: *Settings*, *Duplicate*, *Export* and *Change icon* raised `AttributeError`.
- Mod Store: leaving the page before the first answer arrived made it load *all* mods (over 14,000) in the background: about 5 requests per second and up to 3 CPU cores.
- Home → Logs raised an error when it was opened a second time.
- Deleting or switching a mod could fail silently or with an error while the metadata scan had the file open (Windows).
- New rows of a list (Mod Store, Worlds, Instances ...) were drawn squashed on top of each other for one frame.
- Page transitions hid the background for a moment, button labels were cut off, the Mods toolbar overlapped, dropdown arrows were drawn as bars.

## Removed
- `suffer/ui/cloud.py`, `suffer/ui/sky.py`, `suffer/ui/style.py` (replaced by `suffer/ui/liquid`).
- The PNG pack in `assets/` is no longer used. It was left in place, see `assets/README.md`.

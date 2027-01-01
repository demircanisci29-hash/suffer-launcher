# The black hole menu inside Minecraft

When the game opens, its title screen is the black hole of the launcher: a video behind the menu, light that leaves the mouse pointer and is
swallowed by the hole, glass buttons, a word mark and a short opening. The other menus (options, worlds, servers, creating a world, the pause menu)
use the same glass, and the video wherever Minecraft shows its panorama.

**The opening** is a short film in place of Minecraft's loading screen. Steve stands on an island in space, a small black hole at his feet and the Mojang logo in front of him. While the game loads, the camera
shows him from far away, over his shoulder and from the front; a thread of light in the lower bar shows how far it is. As soon as everything is ready he kicks the hole, in slow motion. The camera follows it to the
logo; the hole swallows the logo, tears up the island, swallows Steve and grows into the background of the title screen. After loading this takes six to seven seconds, Minecraft's own fade about two; a
click, the space bar, Enter or Escape hurries it. Later loading screens (new resource packs) stay Minecraft's own.

**Needs:** a Fabric instance with Minecraft **26.3** or **1.21.11**. Vanilla cannot load it, because Minecraft without a mod loader cannot be changed. Forge, NeoForge,
Quilt and other versions start as before. No other mod is needed, not even Fabric API.

**Which profile has it:** the Home page shows *Black hole menu* or *Original menu* next to the profile, and the launcher says so when a profile without it is started.

**Switch:** Settings → Appearance → *Black hole menu in Minecraft* (on by default, valid from the next launch), and below it *Opening scene in Minecraft* for the opening alone. **Colours** follow the launcher theme: Liquid Black Hole is purple,
Blueshift blue, Redshift orange.

## What stays Minecraft's
The mod only draws. The title screen is still Minecraft's own (`SufferTitleScreen` extends `TitleScreen`), so its buttons, those of other mods, tooltips, keyboard, narrator and the
credits behind the copyright line work as always. All other menus keep their content; only the pictures of buttons, sliders and text fields are replaced.
Minecraft's own setting for the blur behind menus still applies.

The same goes for the opening (`OpeningOverlay` extends `LoadingOverlay`): what is loaded, and what happens afterwards, is decided by Minecraft's own code, only the picture is another. The Mojang logo, Steve's
skin and the blocks are read from the game that is running; no picture of Mojang is part of this project. The sounds are Minecraft's too and follow its volume settings. With *Hide Lightning Flashes* the flashes are weaker, and *Distortion Effects* decides how much the camera shakes.

**Other mods with a menu of their own.** Only the title screen is arranged by this mod, and its buttons are not drawn by anyone else there. In the other menus it only replaces pictures, so what other mods add stays visible.
Two mods get special treatment while this menu is switched on: *Reimagined Intro* does not play its own intro after the opening (its key for playing it still works), and *MaceFlow* (1.21.11) does not paint the buttons
outside of a world, because its letters lack those of Turkish and many other languages. Switch this menu off and both behave as before.

If anything goes wrong while drawing (driver, another mod, a missing file), the error is written to the game log and Minecraft's own menu takes over. After ten seconds this menu tries again, at
most twice; then Minecraft's own menu stays until the next start. A single damaged image of the video is only left out.
If the game does crash with the menu involved, the launcher's crash report says how to switch it off.

## How it gets into the game
`suffer/core/ingame.py` adds start arguments when `AppContext.launch_config` prepares a launch. Nothing is copied into the instance, and the mods folder is not changed:

| Argument | Meaning |
|---|---|
| `-Dfabric.addMods=<assets/ingame/suffer-menu-….jar>` | Fabric loads one more mod. Files that the player adds the same way are kept in the list. Left out if a `suffer-menu*.jar` is already in the mods folder |
| `-Dsuffer.menu.video=<assets/ingame/blackhole.sfv>` | the video; without it the still image inside the mod is shown |
| `-Dsuffer.menu.theme=<theme id>` | the colours |
| `-Dsuffer.menu.opening=off` | only if the opening scene is switched off |

`launch_cli.py` is a tool for finding errors and starts the game without the menu.

## Files
| | |
|---|---|
| `assets/ingame/` | what the launcher uses: one jar for every Minecraft version and the video |
| `ingame_menu/src/common` | shared code, shaders, letters and icons |
| `ingame_menu/src/mc1.21.11`, `src/mc26.3` | the thin layer that differs: drawing calls, shader set-up, mixins |
| `ingame_menu/src/probe` | test tool, see below; not shipped in the jars |
| `tools/make_menu_video.py`, `tools/make_menu_atlas.py` | make the video and the letters, icons and word mark |

The letters come from Roboto (Apache License 2.0; `ingame_menu/art/LICENSE-Roboto.txt`, also inside the jars). The video is rendered by the tool, there is no third-party footage.

**Video.** Minecraft has no video player, so the clip is stored as 240 grey JPEG images (1600 x 900, 20 per second, a loop of 12 s, 21 MB). A thread of its own unpacks them a little ahead
and stops by itself in a world. The graphics card blends neighbouring images, so the movement is as smooth as the frame rate, and adds the colours.
Every image also carries the place and size of the hole; that is where the light goes.

**The opening** is calculated while it runs, nothing of it is recorded. `Opening.java` is the script: shots, cuts, movements, sounds. `Eye.java` is the camera and `Stage.java` what stands in front of it: the island, grass in the wind and
Steve, all of them boxes and flat pictures that are divided into small pieces, lit at every corner and sorted by distance. They are drawn through the same interface as the rest of the menu, so no part of Minecraft's world renderer is needed
while the game is still loading. The ball is the hole of the menu's video, drawn small (`orb.fsh`), which is why it can simply grow until it fills the screen. `film.fsh` adds the bars, dark corners and a little grain.
`Pull.java` is the movement with which things fall in. Every corner of Steve and the island is moved by it; for the logo `logo.fsh` does the same backwards for every pixel. The numbers in both files must be the same; a test
compares them.

## Building
    cd ingame_menu
    gradlew                 # both jars into ../assets/ingame

Needs a JDK 25 and the internet the first time. Minecraft 26.3 is taken from the launcher's folder, so an instance with Fabric 26.3 must have been started once (`-PgameDir=…` for another place).
`tests/test_ingame_menu.py` fails if the shaders or pictures in the jars are not those of the sources.

**Another Minecraft version:** add a folder next to `src/mc26.3` with the same classes and name it in `settings.gradle` and in the `install` task. The launcher finds the new jar by its name
(`suffer-menu-<version>.jar`). **Another theme:** the ids in `Theme.java` must be those of the launcher; a test compares them.

## Checked in the real game
Windows 11, RTX 3050 6 GB Laptop, 8 GB RAM, Fabric Loader 0.20.1, the jars of `assets/ingame` with the arguments made by the launcher:

| | 26.3 | 1.21.11 |
|---|---|---|
| Title, options, creating a world, pause menu in a world | yes | yes |
| The opening from the first frame to the title screen; hurried by a click; an error in the middle, Minecraft's own loading screen takes over | yes | yes |
| With other mods | Sodium, Iris, Litematica, Litematica Printer, Controlify, Hotwire, MaLiLib, YACL, Fabric API | the 48 mods of a real profile, among them Sodium, Litematica, Axiom, MaceFlow, Reimagined Intro, WalksyLib, Mod Menu, ReplayMod, ClickCrystals, In-Game Account Switcher, Simple Voice Chat, Fabric API |
| OpenGL / Vulkan | yes / yes | yes / does not exist |
| Reloading resource packs, return to Minecraft's own menu after an error | yes | yes |
| Five damaged images of the video in a row are left out, the menu stays | yes | yes |
| After 21 of them Minecraft's own menu, ten seconds later this one again | yes | yes |
| Long run: menu, into a world, back to the menu | 5 minutes, two rounds, with the mods above | 1 minute, one round; 100 seconds in the menus |
| Window | 1280 x 720, 1920 x 1080 | 854 x 480, 1280 x 720, 1920 x 1055 |

At 1920 x 1080 (26.3, OpenGL) the title screen ran at 60 frames per second: median 16.7 ms, 99 % below 17.5 ms, longest 17.7 ms, the same as Minecraft's own title screen on this computer.
It used 52 to 57 % of one processor core instead of 48 %, and up to 81 % while the mouse was moved quickly. 1.21.11 had the same frame times with 60 % of one core. These numbers describe one computer; no frame rate is promised for others.

The opening at the same size (26.3): median 16.7 ms, 99 % below 17.9 ms, longest 33.6 ms, 43 to 45 % of one core. From the moment everything was loaded to the title screen it took 6.0 to 6.7 seconds.

**Seen once:** on 27 December 2026 version 1.0.0 lost the menu in a real game (26.3, on the "saving world" screen): the small blurred picture of the video had a buffer of 31 instead of 5600 bytes.
The cause was not found. The same code was repeated about 370,000 times inside the game and with other Java settings without a wrong result. Since 1.0.1 this picture no longer uses a buffer
that counts its own position, and one bad picture is left out instead of ending the menu.

**Not checked:** how the sounds of the opening are to the ear (the tests run without sound; the calls themselves cause no error), other graphics cards and drivers, Linux and macOS, a screen reader, every mod that changes menus. A mod that replaces the title screen completely wins; then only the
other menus have the new look.

### The test tool
`open furnace raw_iron coal` puts a block below the player, opens its window and fills its first slots (`open inventory`, `open mob` for a villager or a horse nearby).
`gradlew probe` builds `build/probe/suffer-probe-<version>.jar`. It plays a script in an invisible window and leaves pictures and measurements. Add these JVM arguments to an instance:

    -Dfabric.addMods=C:/…/suffer-probe-26.3.jar "-Dsuffer.probe=title; wait 4; path .2 .9 .6 .3 1; shot title; press menu.options; wait 1; shot options; quit" -Dsuffer.probe.out=C:/pictures

All steps are in `Probe.java`. `opening 3` plays the opening again as if loading took three seconds, `loaded` measures a real start. `film name 60; …; cut` records a video of everything in between (needs ffmpeg: `-Dsuffer.probe.ffmpeg=path`). While it records, the game's clock moves on by one
picture at a time, so the film is smooth on every computer. The clips in the README were made this way.

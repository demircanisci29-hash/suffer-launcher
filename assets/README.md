# Assets

| Folder | Used by the launcher |
|---|---|
| `backgrounds/blackhole/` | **yes** - videos and still image of the background, see its README |
| `ingame/` | **yes** - the black hole menu for Minecraft itself (one jar per Minecraft version and the video), see `docs/INGAME_MENU.md` |
| everything else | **no** - the PNG pack of the former Cloud interface (buttons, controls, panels, icons, decorations, `sky_*`) |

Since phase 9 the interface is painted: glass, controls, icons, block pictures and the logo come from `suffer/ui/liquid` (QPainter and
inline SVG). No PNG decides how a control looks, and a test (`tests/test_liquid_design.py`) makes sure it stays that way.

The old PNG pack was left in place because it is not needed for the change to remove it. Nothing refers to it any more, so it can be
deleted together with `assets-manifest.json` and `tools/make_sky_video.py` whenever you like (about 2 MB).
`suffer.paths.asset("creeper-icon")` still finds PNG files by name if you want to use artwork from it.

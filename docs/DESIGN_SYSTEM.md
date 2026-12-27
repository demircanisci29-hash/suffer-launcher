# Liquid Black Hole - design system

Everything visible is built from `suffer/ui/liquid/`. Pages and dialogs only arrange these components.

| Module | Content |
|---|---|
| `tokens.py` | colours (`Palette`, `THEMES`), radii, font sizes, timings, control heights. No Qt. |
| `theme.py` | the active theme (`theme`), fonts, application palette, the small remaining style sheet |
| `contrast.py` | readability maths: how dark the background must be for text on glass. No Qt. |
| `painter.py` | glass materials and how they are painted and cached |
| `icons.py` | line icons (inline SVG), isometric blocks for the mod loaders, logo |
| `effects.py` | `PointerLight` (one per window), `LiveResize` |
| `text.py` `panels.py` `buttons.py` `inputs.py` `controls.py` `navigation.py` `dialogs.py` `tooltip.py` | components |
| `playlist.py` `background.py` `BlackHoleScene.qml` `BlackHoleCurve.frag(.qsb)` | the video background |

Launcher-specific widgets made of these components are in `suffer/ui/widgets.py` (instance icon, avatar, chips, grids) and
`suffer/ui/shell.py` (title bar, status bar).

## Components
`LiquidGlassButton` (variants primary, secondary, destructive, ghost, launch; sizes sm, md, lg, xl; `setLoading`), `LiquidGlassIconButton`, `LaunchButton`,
`LiquidGlassPanel`, `LiquidGlassCard`, `LiquidGlassNavButton`, `LiquidGlassNavRail`, `LiquidGlassInput`, `LiquidGlassTextArea`, `LiquidGlassTextView`, `LiquidGlassDropdown`,
`LiquidGlassSlider`, `LiquidGlassToggle`, `LiquidGlassCheckbox`, `LiquidGlassRadioButton`, `LiquidGlassProgressBar`, `LiquidGlassDialog`, `LiquidGlassMessageBox`,
`LiquidGlassMenu`, `LiquidGlassTooltip`, `LiquidGlassNotification` (+ `NotificationCenter`), `LiquidGlassScrollbar`, `LiquidScrollArea`, `LiquidGlassTab` (+ `LiquidGlassTabBar`).

All interactive ones are subclasses of the native Qt class (QPushButton, QLineEdit, QComboBox, QSlider ...), so keyboard control, accessibility and signals work as usual.

```python
from suffer.ui.liquid import LiquidGlassButton, LiquidGlassPanel, ask, label, panel_layout

panel = LiquidGlassPanel()
lay = panel_layout(panel)                                  # margins count from the visible glass edge
lay.addWidget(label("Worlds", 18, bold=True))
b = LiquidGlassButton("Delete", "trash", "destructive")
b.clicked.connect(lambda: ask(panel, "Delete", "Really?", yes="Delete", danger=True))
```

## Rules
* Colours come from `theme.color("accent")` and friends, never from hex values in a page. New theme = one more `Palette` in `THEMES` + its id in `core.config.THEME_IDS` + its colours in `ingame_menu/src/common/java/suffer/menu/Theme.java` (then build the in-game menu again).
* `text2` is the darkest colour for text that has to be read. `muted` is only for placeholders and disabled things (it cannot reach 4.5:1 on dark).
* Text directly on the video uses the colour `text` and `shadow=True`.
* Controls reserve `HALO` = 4 px around their visible shape for focus ring and glow; panels reserve `PANEL_PAD` for the shadow. Layout spacings are therefore small.
* Nothing may repaint continuously. Animations use `Tween` (interruptible, one object per property), and endless ones (spinner, busy bar) stop when they are hidden.
* No `QGraphicsEffect`, no picture files for controls, no per-widget style sheets except where Qt paints the content itself (text areas, menus).
* Names of worlds, mods and files are data: labels are plain text, never markup.

## Changing the shader
`BlackHoleCurve.frag` has to be compiled after a change (the tool comes with PySide6):

    pyside6-qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o BlackHoleCurve.frag.qsb BlackHoleCurve.frag

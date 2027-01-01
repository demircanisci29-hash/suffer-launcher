# The resource pack "Suffer Black Hole"

A black hole behind the inventory, the chests and every other window of Minecraft, with slots, buttons and messages of dark glass. In the three colours of the launcher.
**Resource Packs → Add black hole pack** puts it into the chosen profile and switches it on. It needs no mod and no loader: it also works in a Vanilla profile.

For Minecraft **26.3** and **1.21.11**. In other versions the button is not shown, see *Titles* below.

## What it changes
| | |
|---|---|
| Windows | inventory (survival and creative), chest, double chest, barrel, shulker box, crafting table, crafter, furnace, blast furnace, smoker, brewing stand, enchanting table, anvil, grindstone, smithing table, stonecutter, loom, cartography table, hopper, dispenser, dropper, beacon, villager, horse, recipe book, advancements |
| In the world | hotbar, experience bar, the sun (a small black hole) |
| Everywhere | buttons, text fields, sliders, check boxes, scroll bars, tool tips, two of the messages in the corner, the background of menus and lists, the picture around the title screen (only seen without the black hole menu) |

Not changed: items, blocks, hearts and food, books, signs, boss bars, the messages with black text, the icons in empty slots.

## Colours
`assets/packs/black-hole.zip` is not a finished pack but the material for it: the large pictures once, as steps of brightness, and the small ones for every theme. `suffer/core/gamepack.py` puts the
finished pack together (about 5.7 MB) and only replaces the table of colours inside the PNG files for the large pictures. This is why all three themes together need 7 MB and not 16.
When the theme of the launcher has changed since, the button reads *Recolour black hole pack*; when the pictures of the launcher are newer, *Update black hole pack*.

## Titles
The game writes the names of its windows in dark grey (`#404040`), which cannot be read on a black hole, and a resource pack cannot choose another colour. So the pack contains the game's shader for text with one
addition: exactly this grey becomes light. Everything else keeps its colour. The shader is different in every version of Minecraft, and the pack only has those of 26.3 and 1.21.11.

## Making it
    python tools/make_texture_pack.py                  # assets/packs/black-hole.zip, about 30 seconds; needs Pillow and NumPy
    python tools/make_texture_pack.py --try folder     # also the three finished packs

Every pixel is drawn by this program. The black hole is an image of the project's own video; of Minecraft only the layout is used, that is where the slots and arrows of a window are. The pictures have four pixels for
every pixel of the window, so they are sharp up to GUI scale 4. Raise `DRAWN` in `gamepack.py` after a change, otherwise profiles that have the pack are not offered the new one.

## Checked in the real game
Windows 11, RTX 3050 Laptop: every window of the table above except barrel, blast furnace, smoker and dropper (they use the same pictures or the same layout as others) was opened in 26.3 and in 1.21.11,
with real blocks and things in the slots, at 1280 x 720 and GUI scale 3. No error about a picture or a shader in the game's log. All file names, sizes and proportions were compared with those of both versions.
Also with the nine mods of a real 26.3 profile (Sodium, Iris, Controlify …) and the 48 of a real 1.21.11 profile (Sodium, Litematica, Axiom, MaceFlow, Simple Voice Chat …): inventory, chest, furnace, hot bar and pause
menu as above; MaceFlow draws its own hot bar. Without a loader (1.21.11) the game loaded the pack without an error; no pictures were taken there.

**Not checked:** other graphics cards, a shader pack of Iris, other resource packs that change the same windows (the pack is put above them), mods with windows of their own (they keep their look).

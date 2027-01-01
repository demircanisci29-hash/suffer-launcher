package suffer.menu;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Supplier;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.SharedConstants;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.components.AbstractButton;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.PlainTextButton;
import net.minecraft.client.gui.components.Renderable;
import net.minecraft.client.gui.components.events.GuiEventListener;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.contents.TranslatableContents;
import net.minecraft.world.entity.player.PlayerSkin;
import suffer.menu.mixin.ScreenAccess;

/**
 * Arrangement and look of the title screen. It stays Minecraft's title screen: the buttons are the original ones, also those that
 * other mods add, so everything they do, their tooltips, the keyboard and the narrator keep working.
 */
final class TitleMenu {
    private static final String MARK = "SUFFER";
    private static final int TEXT = 0xF5F3FF, QUIET = 0xAAA8BD;
    private static boolean introduced;                       // the long opening is played once per start of the game

    private enum Kind { BIG, HALF, SMALL, NOTE, OTHER }

    private static final class Item {
        final AbstractWidget widget;
        final Kind kind;
        final String icon;
        final int rank;
        float hover, press;
        boolean lit;
        int order;

        Item(AbstractWidget widget, Kind kind, String icon, int rank) {
            this.widget = widget;
            this.kind = kind;
            this.icon = icon;
            this.rank = rank;
        }
    }

    private final Minecraft minecraft = Minecraft.getInstance();
    private final Screen screen;
    private final List<Item> items = new ArrayList<>();
    private final boolean opening = !introduced;
    private boolean showered, arrived;
    private int arranged, left, column, width, height;
    private float age, markTop, markSize;
    private Supplier<PlayerSkin> skin;

    TitleMenu(Screen screen) {
        this.screen = screen;
    }

    /** Minecraft has created its buttons again. */
    void changed() {
        arranged = 0;
    }

    // ------------------------------------------------------------------------------------------------ arrangement
    private static Item item(AbstractWidget w) {
        if (w instanceof PlainTextButton) return new Item(w, Kind.NOTE, "", 98);
        if (!(w instanceof AbstractButton)) return new Item(w, Kind.OTHER, "", 99);
        String key = w.getMessage().getContents() instanceof TranslatableContents t ? t.getKey() : "", name = (key + " " + w.getMessage().getString()).toLowerCase();
        if (w.getWidth() <= 30) return new Item(w, Kind.SMALL, key.contains("language") ? "lang" : key.contains("accessibility") ? "access" : "", 50);
        return switch (key) {
            case "menu.singleplayer", "menu.playdemo" -> new Item(w, Kind.BIG, "single", 0);
            case "menu.multiplayer", "menu.resetdemo" -> new Item(w, Kind.BIG, "multi", 1);
            case "menu.online" -> new Item(w, Kind.HALF, "realms", 3);
            case "menu.options" -> new Item(w, Kind.HALF, "options", 8);
            case "menu.quit" -> new Item(w, Kind.HALF, "quit", 9);
            default -> name.contains("modmenu") || name.contains("mods") ? new Item(w, Kind.HALF, "mods", 2) : new Item(w, Kind.HALF, name.contains("replay") ? "replay" : "next", 5);
        };
    }

    /** Other mods add their buttons after `init`, so this looks for changes in every frame. */
    private void arrange() {
        int now = 17 * width + 31 * height;
        for (GuiEventListener l : screen.children()) if (l instanceof AbstractWidget w && w.visible) now = now * 31 + System.identityHashCode(w);
        if (now == arranged) return;
        arranged = now;
        List<Item> old = List.copyOf(items);
        items.clear();
        for (GuiEventListener l : screen.children()) {
            if (l instanceof AbstractWidget w && w.visible) items.add(old.stream().filter(i -> i.widget == w).findFirst().orElseGet(() -> item(w)));
        }
        items.sort((a, b) -> Integer.compare(a.rank, b.rank));                    // stable: buttons of other mods keep their order
        List<Item> big = of(Kind.BIG), half = of(Kind.HALF), small = of(Kind.SMALL);
        column = Math.max(150, Math.min(204, Math.round(width * .31f)));
        left = Math.max(12, Math.min(Math.round(width * .07f), width - column - 12));
        int rows = (half.size() + 1) / 2, room = height - 40, bigH = 25, halfH = 21, gap = 5;
        float mark = 30, below = 25;
        while (mark + below + big.size() * (bigH + gap) + rows * (halfH + gap) + (small.isEmpty() ? 0 : 24) > room && bigH > 17) {
            bigH--;
            halfH = Math.max(16, halfH - 1);
            gap = Math.max(3, gap - (bigH % 3 == 0 ? 1 : 0));
            mark = Math.max(20, mark - 2);
            below = Math.max(17, below - 1);
        }
        float block = mark + below + big.size() * (bigH + gap) + rows * (halfH + gap) + (small.isEmpty() ? 0 : 24);
        markSize = mark;
        markTop = Math.max(12, (height - block) * .46f);
        int y = Math.round(markTop + mark + below), order = 0;
        for (Item i : big) {
            i.widget.setRectangle(column, bigH, left, y);
            i.order = order++;
            y += bigH + gap;
        }
        int w = (column - gap) / 2;
        boolean odd = half.size() % 2 == 1;
        for (int k = 0; k < half.size(); k++) {
            Item i = half.get(k);
            int place = odd ? k + 1 : k;                                           // an odd one gets a row for itself
            if (odd && k == 0) i.widget.setRectangle(column, halfH, left, y);
            else i.widget.setRectangle(w, halfH, place % 2 == 0 ? left : left + column - w, y);
            i.order = order++;
            if (place % 2 == 1) y += halfH + gap;
        }
        int x = left;
        for (Item i : small) {
            i.widget.setPosition(x, y + 3);
            i.order = order;
            x += i.widget.getWidth() + 4;
        }
    }

    /** Drawn completely by this class. Small buttons of other mods bring their own picture and only get the glass. */
    private static boolean own(Item i) {
        return i.kind == Kind.BIG || i.kind == Kind.HALF || i.kind == Kind.SMALL && !i.icon.isEmpty();
    }

    private List<Item> of(Kind k) {
        return items.stream().filter(i -> i.kind == k).toList();
    }

    // ------------------------------------------------------------------------------------------------ drawing
    /** 0 to 1: how far something has appeared that starts `at` seconds after the menu has opened. */
    private float shown(float at, float takes) {
        return Paint.clamp((age - at) / takes);
    }

    void paint(Canvas g, int mx, int my, float partial) throws java.io.IOException {
        width = screen.width;
        height = screen.height;
        arrange();
        if (age == 0 && Opening.arrived()) {                                          // the black hole is already there, so the rest can come at once
            arrived = true;
            age = .72f;
        }
        float exposure = arrived ? 1 : opening ? .04f + .96f * Paint.out(age / 2.1f) : .55f + .45f * Paint.out(age / .5f), zoom = arrived ? 1 : 1 + (opening ? .26f * (1 - Paint.out(age / 3.4f)) : .04f * (1 - Paint.out(age / .9f)));
        Backdrop.draw(g, width, height, .74f, exposure, zoom);
        if (!Backdrop.visible()) return;                                            // the first image is still being unpacked
        introduced = true;
        age += Backdrop.step();
        if (!showered && age > (opening ? .7f : .05f)) {
            showered = true;
            if (opening) Backdrop.shower(width, height);
        }
        float start = opening ? 1.25f : .02f;
        List<Renderable> all = ((ScreenAccess) screen).suffer$renderables();
        for (Item i : items) if (own(i)) surface(g, i, Paint.out(shown(start + i.order * (opening ? .075f : .03f), .55f)), mx, my, partial);
        account(g, Paint.out(shown(start + (opening ? .55f : .1f), .5f)));
        Backdrop.shine(g, height, 1);                                               // above the glass, below the text
        Ink ink = Backdrop.ink();
        mark(g, ink);
        for (Item i : items) if (own(i)) label(g, ink, i, Paint.out(shown(start + i.order * (opening ? .075f : .03f), .55f)));
        float late = Paint.out(shown(start + (opening ? .6f : .1f), .5f));
        for (Renderable r : all) {
            Item i = r instanceof AbstractWidget w ? items.stream().filter(k -> k.widget == w).findFirst().orElse(null) : null;
            if (i != null && (own(i) || i.kind == Kind.NOTE && note(g, ink, i.widget, late, mx, my, partial))) continue;
            if (i != null) i.widget.setAlpha(i.kind == Kind.SMALL ? late : late * .6f);
            Compat.show(g, r, mx, my, partial);
        }
        accountName(g, ink, late);
        footer(g, ink, late);
    }

    /** Minecraft notices the pointer and shows tooltips while it draws a button, so this has to happen although nothing of it may be seen. */
    private static void notice(Canvas g, AbstractWidget w, int mx, int my, float partial) {
        w.setAlpha(0);
        if (w instanceof Unseen u) u.suffer$notice(g, mx, my, partial);
        else Compat.show(g, w, mx, my, partial);
        w.setAlpha(1);
    }

    /** The glass of a button. */
    private void surface(Canvas g, Item i, float p, int mx, int my, float partial) {
        AbstractWidget w = i.widget;
        notice(g, w, mx, my, partial);
        boolean lit = w.active && w.isHoveredOrFocused();
        float dt = Backdrop.step(), h = w.getHeight();
        if (lit && !i.lit && p > .9f) for (int k = 0; k < 4; k++) Backdrop.lights().burst((float) (w.getX() + 3) / height, (w.getY() + h * (.2f + .2f * k)) / height, 1, .2f);
        i.lit = lit;
        i.hover = Paint.ease(i.hover, lit ? 1 : 0, lit ? 15 : 8, dt);
        i.press = Paint.ease(i.press, lit && w.isHovered() && minecraft.mouseHandler.isLeftPressed() ? 1 : 0, 26, dt);
        float x = w.getX() - 22 * (1 - p), y = w.getY() + .6f * i.press;
        Glass.draw(g, x, y, w.getWidth(), h, Math.min(h / 2, 8), w.active ? i.kind == Kind.BIG ? Glass.MAIN : Glass.BUTTON : Glass.OFF, i.hover, i.press, lit && !w.isHovered() ? 1 : 0, p);
        if (i.hover > .01f) {                                                       // a ray of light at the left edge
            Quads q = new Quads(Quads.Look.GLOW, 1);
            float cx = x + 1.2f, cy = y + h / 2, half = h * .62f * i.hover;
            int c = Paint.alpha(Theme.active().accent2(), i.hover * p);
            q.vertex(cx - 3, cy - half, -1, -1, c);
            q.vertex(cx - 3, cy + half, -1, 1, c);
            q.vertex(cx + 3, cy + half, 1, 1, c);
            q.vertex(cx + 3, cy - half, 1, -1, c);
            q.draw(g);
        }
    }

    private void label(Canvas g, Ink ink, Item i, float p) {
        AbstractWidget w = i.widget;
        boolean big = i.kind == Kind.BIG;
        if (i.kind == Kind.SMALL) {
            ink.icon(g, i.icon, w.getX() - 22 * (1 - p) + w.getWidth() / 2f - 5.5f, w.getY() + w.getHeight() / 2f - 5.5f + .6f * i.press, 11, Paint.alpha(Paint.mix(0xC9C5DE, Theme.active().accent(), i.hover), p));
            return;
        }
        float h = w.getHeight(), size = big ? Math.min(10.4f, h * .44f) : Math.min(8.6f, h * .42f), sign = big ? 12 : 9.5f, x = w.getX() - 22 * (1 - p) + (big ? 10 : 8) + 2 * i.hover, cy = w.getY() + h / 2 + .6f * i.press;
        float on = w.active ? 1 : .42f;
        String text = w.getMessage().getString().replaceAll("(\\.\\.\\.|…)$", "");
        if (!big && w.getWidth() < 110) text = text.replaceFirst("^Minecraft ", "");                 // "Minecraft Realms" does not fit into half a column
        ink.icon(g, i.icon, x, cy - sign / 2, sign, Paint.alpha(Paint.mix(0xC9C5DE, Theme.active().accent(), i.hover), p * on));
        x += sign + (big ? 8 : 5.5f);
        float room = w.getX() + w.getWidth() - 7 - x - (big ? 10 : 0);
        int color = Paint.alpha(Paint.mix(0xE9E6F6, 0xFFFFFF, i.hover), p * on);
        if (ink.knows(text)) {
            float wide = ink.width(text, size, .15f);
            if (wide > room) size *= Math.max(.7f, room / wide);
            while (text.length() > 2 && ink.width(text, size, .15f) > room + 1) text = text.replaceAll(".…?$", "…");
            ink.text(g, text, x, cy + ink.capHeight * size / 2, size, color, big ? .055f : .035f, .15f);
        } else {
            Compat.text(g, screen.getFont(), w.getMessage(), Math.round(x), Math.round(cy - 4), color);
        }
        if (big && i.hover > .02f) ink.icon(g, "next", w.getX() + w.getWidth() - 18 + 3 * i.hover, cy - 5, 10, Paint.alpha(Theme.active().accent(), i.hover * p));
    }

    /** The copyright line in small, quiet letters. It still opens the credits. */
    private boolean note(Canvas g, Ink ink, AbstractWidget w, float p, int mx, int my, float partial) {
        String s = w.getMessage().getString();
        if (!ink.knows(s)) return false;
        float wide = ink.width(s, 6.4f, .1f), x = width - 9 - wide;
        w.setRectangle((int) Math.ceil(wide) + 2, 11, (int) x - 1, height - 15);
        notice(g, w, mx, my, partial);
        ink.text(g, s, x, height - 8, 6.4f, Paint.alpha(w.isHoveredOrFocused() ? TEXT : QUIET, p * (w.isHoveredOrFocused() ? 1 : .5f)), .01f, .1f);
        return true;
    }

    /** The word mark. Its letters come out of the direction of the hole; from time to time a wave of light runs through them. */
    private void mark(Canvas g, Ink ink) {
        float gap = .235f, wide = gap * (MARK.length() - 1);
        for (char c : MARK.toCharArray()) wide += ink.markWidth(c, 1);
        float size = Math.min(markSize, column / wide), x = left, y = markTop + (markSize - size) / 2;
        for (int k = 0; k < MARK.length(); k++) {
            float at = opening ? .75f + k * .09f : k * .03f, p = Paint.out(shown(at, opening ? 1.1f : .4f)), a = shown(at, opening ? .5f : .25f), wave = (age * .9f - k * .16f) % 7.5f - 3.2f;
            float light = (float) Math.exp(-wave * wave * 7), glow = .42f + 1.3f * (1 - p) + .9f * light;
            ink.mark(g, MARK.charAt(k), x + 34 * (1 - p), y, size, Paint.alpha(Paint.mix(Theme.active().accent(), Theme.active().accent2(), light), a), 0, Math.min(1.7f, glow));
            ink.mark(g, MARK.charAt(k), x + 34 * (1 - p), y, size, Paint.alpha(Paint.mix(TEXT, Theme.active().accent(), .5f * (1 - p)), a), 0, 0);
            x += (ink.markWidth(MARK.charAt(k), 1) + gap) * size;
        }
        String line = "MINECRAFT  " + SharedConstants.getCurrentVersion().name() + "  ·  FABRIC";             // without mods it looks like Vanilla otherwise
        float s = 6.4f, p = Paint.out(shown(opening ? 1.35f : .1f, .7f)), w = ink.width(line, s, 0), track = Math.min(3.2f, (column - w) / (line.length() - 1));
        ink.text(g, line, left + .5f, markTop + markSize + 12.5f + 4 * (1 - p), s, Paint.alpha(QUIET, p * .95f), .02f, track);
    }

    private int accountWidth(Ink ink) {
        String name = minecraft.getUser().getName();
        return Math.round(6 + 12 + 6 + (ink.knows(name) ? ink.width(name, 8.2f, .1f) : screen.getFont().width(name)) + 9);
    }

    private void account(Canvas g, float p) throws java.io.IOException {
        int w = accountWidth(Backdrop.ink());
        if (width - w - 12 > left + column) Glass.draw(g, width - w - 12, 11 - 5 * (1 - p), w, 20, 10, Glass.PANEL, 0, 0, 0, p);
    }

    private void accountName(Canvas g, Ink ink, float p) {
        int w = accountWidth(ink), x = width - w - 12, y = Math.round(11 - 5 * (1 - p));
        if (x <= left + column || p < .02f) return;
        if (skin == null) skin = minecraft.getSkinManager().createLookup(minecraft.getGameProfile(), false);
        Compat.face(g, skin.get(), x + 6, y + 4, 12, Paint.alpha(0xFFFFFF, p));
        String name = minecraft.getUser().getName();
        if (ink.knows(name)) ink.text(g, name, x + 24, y + 10 + ink.capHeight * 4.1f, 8.2f, Paint.alpha(TEXT, p), .04f, .1f);
        else Compat.text(g, screen.getFont(), Component.literal(name), x + 24, y + 6, Paint.alpha(TEXT, p));
    }

    private void footer(Canvas g, Ink ink, float p) {
        FabricLoader loader = FabricLoader.getInstance();
        long mods = loader.getAllMods().stream().filter(m -> m.getContainingMod().isEmpty() && !m.getMetadata().getType().equals("builtin") && !m.getMetadata().getId().equals("fabricloader") && !m.getMetadata().getId().equals("suffer_menu")).count();
        String fabric = loader.getModContainer("fabricloader").map(ModContainer::getMetadata).map(m -> " " + m.getVersion().getFriendlyString()).orElse("");
        String line = "Fabric" + fabric + "  ·  " + mods + (minecraft.getLanguageManager().getSelected().startsWith("tr") ? " mod" : mods == 1 ? " mod" : " mods");
        ink.text(g, line, left + .5f, height - 8, 6.4f, Paint.alpha(QUIET, p * .7f), .015f, .25f);
    }
}

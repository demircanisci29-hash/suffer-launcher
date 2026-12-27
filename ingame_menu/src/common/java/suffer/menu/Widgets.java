package suffer.menu;

import it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.resources.Identifier;

/**
 * Minecraft draws every button, slider and text field with a few pictures ("sprites"). Drawing glass in their place changes all menus at once,
 * also those of other mods, and leaves what the widgets do untouched.
 */
public final class Widgets {
    private static final class State {
        float hover, press;
        long seen;
    }

    private static final Long2ObjectOpenHashMap<State> STATES = new Long2ObjectOpenHashMap<>();
    private static Screen screen;
    private static long frame;

    private Widgets() {}

    /** @return true if glass was drawn and Minecraft must not draw the sprite */
    public static boolean sprite(Canvas g, Identifier id, int x, int y, int w, int h, int color) {
        String s = id.getPath();
        if (!SufferMenu.on() || !s.startsWith("widget/") || !id.getNamespace().equals("minecraft")) return false;
        boolean lit = s.endsWith("_highlighted");
        String name = s.substring(7, s.length() - (lit ? 12 : 0));
        float alpha = (color >>> 24) / 255f;
        try {
            Minecraft mc = Minecraft.getInstance();
            Screen open = Compat.screen();
            if (open == null) return false;
            switch (name) {
                case "button", "realms_button", "slider_handle", "slider", "tab", "tab_selected", "checkbox", "checkbox_selected" -> {}
                case "button_disabled", "realms_button_disabled", "text_field", "scroller", "scroller_background" -> lit &= name.equals("text_field");
                default -> {
                    return false;
                }
            }
            if (alpha <= .004f) return true;
            State st = state(open, x, y, w, h, lit);
            boolean over = Backdrop.mouseX() >= x && Backdrop.mouseX() < x + w && Backdrop.mouseY() >= y && Backdrop.mouseY() < y + h;
            st.press = Paint.ease(st.press, lit && over && mc.mouseHandler.isLeftPressed() ? 1 : 0, 26, Backdrop.step());
            float r = Math.min(h / 2f, 7), key = lit && !over ? st.hover : 0;
            switch (name) {
                case "button", "realms_button" -> Glass.draw(g, x, y, w, h, r, Glass.BUTTON, st.hover, st.press, key, alpha);
                case "button_disabled", "realms_button_disabled" -> Glass.draw(g, x, y, w, h, r, Glass.OFF, 0, 0, 0, alpha);
                case "tab" -> Glass.draw(g, x + 1, y + 2, w - 2, h - 3, 6, Glass.OFF, st.hover * .8f, 0, 0, alpha);
                case "tab_selected" -> Glass.draw(g, x + 1, y + 1, w - 2, h - 2, 6, Glass.BUTTON, .55f + .45f * st.hover, 0, 0, alpha);
                case "text_field" -> Glass.draw(g, x, y, w, h, r, Glass.FIELD, 0, 0, st.hover, alpha);
                case "slider" -> Glass.draw(g, x, y, w, h, r, Glass.FIELD, 0, 0, st.hover * .5f, alpha);
                case "slider_handle" -> Glass.draw(g, x, y + 1, w, h - 2, 4, Glass.KNOB, st.hover, st.press, key, alpha);
                case "scroller" -> Glass.draw(g, x + 1, y, w - 2, h, 3, Glass.KNOB, 0, 0, 0, alpha);
                case "scroller_background" -> Glass.draw(g, x + 1, y, w - 2, h, 3, Glass.FIELD, 0, 0, 0, alpha * .7f);
                default -> {
                    Glass.draw(g, x, y, w, h, 5, Glass.FIELD, 0, 0, st.hover, alpha);
                    if (name.equals("checkbox_selected")) Glass.draw(g, x + w * .24f, y + h * .24f, w * .52f, h * .52f, 3, Glass.KNOB, 1, 0, 1, alpha);
                }
            }
            return true;
        } catch (Throwable t) {
            SufferMenu.failed("The glass of the buttons", t);
            return false;
        }
    }

    /** Remembers how far the light on a widget is. Widgets are recognised by their place; what was not drawn for a while is forgotten. */
    private static State state(Screen now, int x, int y, int w, int h, boolean lit) {
        if (now != screen) {
            screen = now;
            STATES.clear();
        }
        long key = (long) (x & 0xFFFF) << 48 | (long) (y & 0xFFFF) << 32 | (long) (w & 0xFFFF) << 16 | h & 0xFFFF;
        State s = STATES.computeIfAbsent(key, k -> new State());
        if (s.seen != frame) {
            s.hover = Paint.ease(s.hover, lit ? 1 : 0, lit ? 16 : 9, Backdrop.step());
            s.seen = frame;
        }
        return s;
    }

    static void frame() {
        if (++frame % 600 == 0) STATES.values().removeIf(s -> s.seen < frame - 60);
    }
}

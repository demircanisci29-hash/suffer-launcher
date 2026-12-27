package suffer.menu;

import net.minecraft.client.gui.screens.Screen;

/** The short movement when a menu opens. There is one menu at a time, so one clock is enough and nothing can pile up. */
public final class Transition {
    private static Screen current;
    private static float age;

    private Transition() {}

    /** How far below its place the menu still is, in GUI pixels. */
    public static float way(Screen s) {
        if (!SufferMenu.on()) return 0;
        if (s != current) {
            current = s;
            age = 0;
        }
        age += Backdrop.step();
        return age > .26f ? 0 : 9 * (1 - Paint.out(age / .26f));
    }
}

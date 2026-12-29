package suffer.menu;

import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.TitleScreen;

/** Minecraft's title screen, painted by {@link TitleMenu}. */
public final class SufferTitleScreen extends TitleScreen {
    private final TitleMenu menu = new TitleMenu(this);
    private boolean original;

    private SufferTitleScreen() {
        super(false);
    }

    /** Every title screen that is about to be opened passes here. */
    public static Screen instead(Screen s) {
        if (s == null || s.getClass() != TitleScreen.class || !SufferMenu.on()) return s;
        try {
            return new SufferTitleScreen();
        } catch (Throwable t) {
            SufferMenu.failed("Opening the title screen", t);
            return s;
        }
    }

    @Override
    protected void init() {
        super.init();
        menu.changed();
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor g, int mx, int my, float partial) {
        if (SufferMenu.on()) {
            try {
                menu.paint((Canvas) g, mx, my, partial);
                original = false;
                return;
            } catch (Throwable t) {
                SufferMenu.failed("The title screen", t);
            }
        }
        if (!original) {
            original = true;
            rebuildWidgets();                                           // Minecraft's own arrangement
        }
        super.extractRenderState(g, mx, my, partial);
    }
}

package suffer.menu;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.screens.LoadingOverlay;
import net.minecraft.client.gui.screens.Overlay;
import suffer.menu.mixin.LoadingAccess;

/** Minecraft's loading screen, painted by {@link Opening}. Loading itself, and what happens afterwards, stays Minecraft's own. */
public final class OpeningOverlay extends LoadingOverlay {
    private final Opening opening = new Opening();
    private final LoadingAccess own = (LoadingAccess) (Object) this;

    private OpeningOverlay(LoadingAccess a) {
        super(Minecraft.getInstance(), a.suffer$reload(), a.suffer$onFinish(), false);
    }

    /** Every overlay passes here. Only the one at the start of the game does not fade in; later ones (new resource packs) stay as they are. */
    public static Overlay instead(Overlay o) {
        if (o == null || o.getClass() != LoadingOverlay.class || !Opening.wanted()) return o;
        try {
            LoadingAccess a = (LoadingAccess) o;
            if (a.suffer$fadeIn()) return o;
            SufferMenu.noOtherIntro();
            return new OpeningOverlay(a);
        } catch (Throwable t) {
            SufferMenu.failed("The opening", t);
            return o;
        }
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor g, int mx, int my, float partial) {
        if (SufferMenu.on()) {
            try {
                if (opening.paint((Canvas) g, g.guiWidth(), g.guiHeight(), own.suffer$reload().getActualProgress(), own.suffer$fadeOutStart() != -1)) Minecraft.getInstance().gui.setOverlay(null);
                return;
            } catch (Throwable t) {
                SufferMenu.failed("The opening", t);
            }
        }
        super.extractRenderState(g, mx, my, partial);
    }
}

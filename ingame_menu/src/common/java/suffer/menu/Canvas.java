package suffer.menu;

import net.minecraft.client.gui.navigation.ScreenRectangle;
import org.joml.Matrix3x2fStack;

/** What the menu draws on. A mixin makes Minecraft's own drawing class implement it; that class has a different name in every version. */
public interface Canvas {
    Matrix3x2fStack suffer$pose();

    /** The area drawing is limited to, null if there is no limit. */
    ScreenRectangle suffer$clip();

    void suffer$draw(Quads q);
}

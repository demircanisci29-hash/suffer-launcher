package suffer.menu.mixin;

import java.util.Optional;
import java.util.function.Consumer;
import net.minecraft.client.gui.screens.LoadingOverlay;
import net.minecraft.server.packs.resources.ReloadInstance;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;

@Mixin(LoadingOverlay.class)
public interface LoadingAccess {
    @Accessor("reload")
    ReloadInstance suffer$reload();

    @Accessor("onFinish")
    Consumer<Optional<Throwable>> suffer$onFinish();

    @Accessor("fadeIn")
    boolean suffer$fadeIn();

    /** -1 until everything has been loaded and the first menu has been prepared. */
    @Accessor("fadeOutStart")
    long suffer$fadeOutStart();
}

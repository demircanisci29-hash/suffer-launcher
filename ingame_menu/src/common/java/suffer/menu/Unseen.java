package suffer.menu;

/** Every widget of Minecraft is one, see AbstractWidgetMixin. */
public interface Unseen {
    /** Everything that happens when a widget is drawn (it notices the pointer, asks for the hand as pointer, shows its tooltip) except the drawing. */
    void suffer$notice(Canvas g, int mx, int my, float partial);
}

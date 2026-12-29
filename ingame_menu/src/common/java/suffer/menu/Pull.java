package suffer.menu;

/**
 * How the black hole swallows something flat: everything runs inwards like water into a drain, turns while it falls and is drawn out into a
 * spiral. The shader of the logo (logo.fsh) does the same backwards for every pixel. All lengths are fractions of the screen height.
 */
final class Pull {
    /** How far the spiral turns and how flat it is. The same numbers are in logo.fsh. */
    static final float TURN = 1.35f, FLAT = .55f;
    /** The hole, and how far away something may have been to be swallowed by now. */
    float x, y, reach;
    /** Where the point of the last call is now. `left` is 1 if it has not moved yet and 0 if it is gone. */
    float atX, atY, left;

    void move(float px, float py) {
        atX = px;
        atY = py;
        left = 1;
        if (reach <= 0) return;
        float ex = px - x, ey = (py - y) / FLAT, before = (float) Math.hypot(ex, ey), rest = before * before - reach * reach;
        if (rest <= 1e-7f) {
            atX = x;
            atY = y;
            left = 0;
            return;
        }
        left = (float) Math.sqrt(rest) / before;
        float turn = -TURN * (float) Math.log(left), c = (float) Math.cos(turn) * left, s = (float) Math.sin(turn) * left;       // clockwise, like the gas in the video
        atX = x + c * ex - s * ey;
        atY = y + (s * ex + c * ey) * FLAT;
    }

    /** Distance as the pull sees it. */
    float distance(float px, float py) {
        return (float) Math.hypot(px - x, (py - y) / FLAT);
    }
}

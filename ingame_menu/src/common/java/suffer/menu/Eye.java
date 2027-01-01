package suffer.menu;

/** The camera of the opening. x points to the right, y up and -z to the logo; one unit is a block. */
final class Eye {
    private static final float NEAR = .15f;
    float x, y, z, wide;
    /** How many screen heights something of size 1 fills at distance 1. */
    float lens;
    private float rx, ry, rz, ux, uy, uz, fx, fy, fz;
    /** What {@link #see} has found: the place on the screen, in fractions of its height, and how far away it is. */
    float atX, atY, far;

    void look(float px, float py, float pz, float tx, float ty, float tz, float angle, float roll, float wide) {
        x = px;
        y = py;
        z = pz;
        this.wide = wide;
        lens = .5f / (float) Math.tan(Math.toRadians(angle) / 2);
        float dx = tx - px, dy = ty - py, dz = tz - pz, d = (float) Math.sqrt(dx * dx + dy * dy + dz * dz);
        fx = dx / d;
        fy = dy / d;
        fz = dz / d;
        float flat = (float) Math.hypot(fx, fz), sx = -fz / flat, sz = fx / flat, vx = -sz * fy, vy = sz * fx - sx * fz, vz = sx * fy;
        float c = (float) Math.cos(Math.toRadians(roll)), s = (float) Math.sin(Math.toRadians(roll));
        rx = c * sx + s * vx;
        ry = s * vy;
        rz = c * sz + s * vz;
        ux = c * vx - s * sx;
        uy = c * vy;
        uz = c * vz - s * sz;
    }

    /** False if the point is behind the camera. */
    boolean see(float px, float py, float pz) {
        float dx = px - x, dy = py - y, dz = pz - z;
        far = dx * fx + dy * fy + dz * fz;
        if (far < NEAR) return false;
        float k = lens / far;
        atX = wide / 2 + (dx * rx + dy * ry + dz * rz) * k;
        atY = .5f - (dx * ux + dy * uy + dz * uz) * k;
        return true;
    }

    /** The same for a direction, for things that are infinitely far away. */
    boolean seeSky(float dx, float dy, float dz) {
        far = dx * fx + dy * fy + dz * fz;
        if (far < .05f) return false;
        float k = lens / far;
        atX = wide / 2 + (dx * rx + dy * ry + dz * rz) * k;
        atY = .5f - (dx * ux + dy * uy + dz * uz) * k;
        return true;
    }
}

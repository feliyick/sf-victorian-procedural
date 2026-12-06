// nb_lib.h — shared VEX for the SF neighbourhood generator (terrain, grids, contour roads).
// Houdini axes: Y up, ground = XZ plane, metres. (USD export converts to Z-up.)
#ifndef NB_LIB_H
#define NB_LIB_H

// ---------- terrain: a few Gaussian hills on a gentle tilt ----------
// hills are passed as arrays (functions can't see snippet globals): centre x/z, height, radius
float nb_height(float x, z; float hx[], hz[], hh[], hr[]; float tilt_x, tilt_z) {
    float y = tilt_x * x + tilt_z * z;
    for (int i = 0; i < len(hx) && i < 16; i++) {
        float d2 = (x - hx[i]) * (x - hx[i]) + (z - hz[i]) * (z - hz[i]);
        y += hh[i] * exp(-d2 / (2.0 * hr[i] * hr[i]));
    }
    return y;
}

// slope (rise / run) at a point, by central differences
float nb_slope(float x, z; float hx[], hz[], hh[], hr[]; float tilt_x, tilt_z) {
    float e = 2.0;
    float dx = nb_height(x + e, z, hx, hz, hh, hr, tilt_x, tilt_z) - nb_height(x - e, z, hx, hz, hh, hr, tilt_x, tilt_z);
    float dz = nb_height(x, z + e, hx, hz, hh, hr, tilt_x, tilt_z) - nb_height(x, z - e, hx, hz, hh, hr, tilt_x, tilt_z);
    return sqrt(dx * dx + dz * dz) / (2 * e);
}

// grade of a straight segment a -> b (worst over its length)
float nb_grade(vector a, b; float hx[], hz[], hh[], hr[]; float tilt_x, tilt_z) {
    int n = 12; float worst = 0;
    float y0 = nb_height(a.x, a.z, hx, hz, hh, hr, tilt_x, tilt_z);
    for (int k = 1; k <= n; k++) {
        vector p = lerp(a, b, float(k) / n);
        float y1 = nb_height(p.x, p.z, hx, hz, hh, hr, tilt_x, tilt_z);
        worst = max(worst, abs(y1 - y0) / (length(b - a) / n));
        y0 = y1;
    }
    return worst;
}

// 2D helpers on the XZ plane
vector nb_rot(vector p; float ang) {          // rotate about Y by ang (radians)
    float c = cos(ang), s = sin(ang);
    return set(p.x * c - p.z * s, p.y, p.x * s + p.z * c);
}
float nb_side(vector p; vector o; float ang) { // which side of a line through o at angle ang (+ / -)
    vector d = set(cos(ang), 0, sin(ang));
    return d.x * (p.z - o.z) - d.z * (p.x - o.x);
}

// clip a convex XZ polygon to the side of a line where nb_side(p) * want >= off (Sutherland-Hodgman)
vector[] nb_clip_side(vector poly[]; vector o; float ang; float want; float off) {
    vector out[];
    int n = len(poly);
    for (int i = 0; i < n; i++) {
        vector a = poly[i], b = poly[(i + 1) % n];
        float da = nb_side(a, o, ang) * want - off, db = nb_side(b, o, ang) * want - off;
        if (da >= 0) append(out, a);
        if ((da >= 0) != (db >= 0)) { vector q = lerp(a, b, da / (da - db)); append(out, q); }
    }
    return out;
}
#endif

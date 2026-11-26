#!/usr/bin/env python3
"""Film-grade sci-fi HUD Plymouth themes built around the Arch logo.

    arch-h-lock    flat targeting reticle: search, scan, lock, hold, release
    arch-h-gimbal  three tick-marked rings tumbling in 3D, snapping into one plane

Render/review:  run.py hud.py OUT_DIR
"""
import importlib.util
import math
import pathlib

_p = pathlib.Path(__file__).resolve().parent.parent / "make-arch-plymouth-themes.py"
_s = importlib.util.spec_from_file_location("base", _p)
base = importlib.util.module_from_spec(_s)
_s.loader.exec_module(base)

ARCH = base.ARCH_PATH
BLUE = "#1793d1"
WHITE = "#f2f8fc"
AMBER = "#ffb000"
S = 640
C = S / 2
X0, Y0, X1, Y1 = base.BBOX


# ---- small helpers -----------------------------------------------------------
def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ease(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease5(t):
    t = clamp(t)
    return t * t * t * (t * (6 * t - 15) + 10)


def back_out(t, k=2.2):
    """Snap in with a small overshoot, then settle."""
    t = clamp(t) - 1
    return 1 + t * t * ((k + 1) * t + k)


def doc(body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}">'
            f'<defs>{defs}</defs><rect width="{S}" height="{S}" fill="#000"/>{body}</svg>')


def pol(r, deg, cx=C, cy=C):
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def arc_d(r, a0, a1):
    """Arc path from angle a0 to a1 (degrees, clockwise on screen, a1 > a0)."""
    out, a, first = [], a0, True
    while a < a1 - 1e-6:
        b = min(a + 170, a1)
        x0, y0 = pol(r, a)
        x1, y1 = pol(r, b)
        if first:
            out.append(f"M{x0:.2f} {y0:.2f}")
            first = False
        out.append(f"A{r:.2f} {r:.2f} 0 0 1 {x1:.2f} {y1:.2f}")
        a = b
    return "".join(out)


def ticks_d(r0, r1, angles):
    out = []
    for a in angles:
        x0, y0 = pol(r0, a)
        x1, y1 = pol(r1, a)
        out.append(f"M{x0:.2f} {y0:.2f}L{x1:.2f} {y1:.2f}")
    return "".join(out)


def path(d, stroke, w, op=1.0, extra=""):
    if op <= 0.004 or not d:
        return ""
    return f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{w}" stroke-opacity="{op:.3f}" {extra}/>'


def text(x, y, s, size=9, fill=BLUE, op=1.0, anchor="start", extra=""):
    if op <= 0.004:
        return ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="monospace" font-size="{size}" fill="{fill}" '
            f'fill-opacity="{op:.3f}" text-anchor="{anchor}" letter-spacing="1.2" {extra}>{s}</text>')


def logo_tr(height, cx, cy):
    s = height / (Y1 - Y0)
    tx = cx - (X0 + X1) / 2 * s
    ty = cy - (Y0 + Y1) / 2 * s
    return s, tx, ty, f"translate({tx:.2f} {ty:.2f}) scale({s:.5f})"


def hexword(seed, digits=4):
    v = (seed * 2654435761 + 0x9E3779B9) & 0xFFFFFFFF
    v ^= v >> 13
    v = (v * 0x5BD1E995) & 0xFFFFFFFF
    return f"{v >> 8 & (16 ** digits - 1):0{digits}X}"


# ==============================================================================
# 1. arch-h-lock
# ==============================================================================
LK_H = 226                       # logo height
LK_CY = C - LK_H * 0.125         # shifted up so the three tips sit on one circle about C
TIPS = (-90.0, 36.87, 143.13)    # directions of the three logo tips from C
T_SCAN0, T_SCAN1 = 0.10, 0.39
T_LOCK = 0.42
T_REL = 0.90


def frame_lock(f, n):
    t = f / n
    s, tx, ty, tr = logo_tr(LK_H, C, LK_CY)
    top, bot = LK_CY - LK_H / 2, LK_CY + LK_H / 2
    tau = (t - T_REL) % 1.0                    # 0 at release, 0.52 at lock
    search = clamp(tau / (1 - T_REL + T_LOCK))  # 0..1 over the unlocked part of the loop
    locked = T_LOCK <= t < T_REL
    since = t - T_LOCK                         # time since lock (valid while locked)
    flash = math.exp(-since / 0.022) if locked else 0.0
    settle = math.exp(-since / 0.03) * math.sin(since * 150) if locked else 0.0
    o = []

    # -- fixed fine structure: cross hairs, outer scale ---------------------------
    o.append(path(f"M{C - 300} {C}H{C - 168}M{C + 168} {C}H{C + 300}M{C} {C - 300}V{C - 250}M{C} {C + 250}V{C + 300}",
                  BLUE, 0.8, 0.45))
    o.append(path(arc_d(158, 0, 360), BLUE, 0.8, 0.55))
    o.append(path(arc_d(288, 0, 360), BLUE, 0.6, 0.28))

    # -- tick ring (slow clockwise drift) with tiny bearing numerals -------------
    rb = 30 * t
    o.append(path(ticks_d(170, 176, [rb + 5 * k for k in range(72) if k % 6]), BLUE, 0.9, 0.75))
    o.append(path(ticks_d(168, 181, [rb + 30 * k for k in range(12)]), WHITE, 1.4, 0.95))
    for k in range(12):
        a = rb + 30 * k
        x, y = pol(189, a)
        o.append(text(x, y + 2.2, f"{(k * 30 + 90) % 360:03d}", 6, WHITE, 0.6, "middle",
                      f'transform="rotate({a + 90:.2f} {x:.2f} {y:.2f})"'))

    # -- bold segmented ring: one full turn while searching, hard stop on lock ----
    rc = -360 * ease5(search) + 7 * settle
    segs = [(TIPS[0] + 16, TIPS[1] - 16), (TIPS[1] + 16, TIPS[2] - 16), (TIPS[2] + 16, TIPS[0] + 360 - 16)]
    dC = "".join(arc_d(212, a + rc, b + rc) for a, b in segs)
    o.append(path(dC, BLUE, 9, 1.0))
    o.append(path("".join(arc_d(220.5, a + rc + 3, b + rc - 3) for a, b in segs), "#000", 1.2, 1.0))
    # end caps: fine white ticks at each segment end
    o.append(path(ticks_d(203, 226, [x + rc for a, b in segs for x in (a - 3, b + 3)]), WHITE, 1.0, 0.9))

    # -- counter-rotating white hairline arcs ---------------------------------------
    rd = -180 * t
    o.append(path(arc_d(236, rd + 10, rd + 130) + arc_d(236, rd + 190, rd + 310), WHITE, 1.0, 0.85))
    o.append(path(ticks_d(232, 240, [rd + 10, rd + 130, rd + 190, rd + 310]), WHITE, 1.0, 0.85))
    o.append(path(arc_d(241, rd + 140, rd + 180) + arc_d(241, rd + 320, rd + 360), BLUE, 3, 0.9))

    # -- dashed ring ------------------------------------------------------------------
    re_ = 60 * t
    o.append(f'<circle cx="{C}" cy="{C}" r="254" fill="none" stroke="{BLUE}" stroke-width="5" stroke-opacity="0.55" '
             f'stroke-dasharray="1 {2 * math.pi * 254 / 180 - 1:.4f}" transform="rotate({re_:.2f} {C} {C})"/>')

    # -- outer progress arc: winds on with the scan, unwinds on release ------------
    scan = clamp((t - T_SCAN0) / (T_SCAN1 - T_SCAN0))
    if t < T_REL:
        pa0, pa1 = -90, -90 + 360 * scan
    else:
        pa0, pa1 = -90 + 360 * ease((t - T_REL) / 0.085), 270
    if pa1 - pa0 > 0.3:
        o.append(path(arc_d(270, pa0, pa1), WHITE, 2.6, 1.0))
        o.append(path(ticks_d(263, 281, [pa1 if t < T_REL else pa0]), WHITE, 1.2, 1.0))
    o.append(path(arc_d(270, 0, 360), BLUE, 0.8, 0.5))
    o.append(path(ticks_d(274, 282, [-90 + 22.5 * k for k in range(16)]), BLUE, 1.0, 0.7))

    # -- the logo: hairline outline always; fill arrives as slats behind the scan ---
    pitch = 6.0
    bars = []
    k = 0
    y = top - 2
    while y < bot + 2:
        if t < T_REL:
            ys = top - 8 + (bot - top + 16) * scan
            g = back_out(clamp((ys - y) / 46), 1.2) if ys > y else 0.0
        else:
            g = 1 - ease(((t - T_REL) - (bot - y) / (bot - top) * 0.045) / 0.04)
        h = pitch * clamp(g, 0, 1.0)
        if h > 0.05:
            bars.append(f'<rect x="{C - 130}" y="{y + (pitch - h) / 2:.2f}" width="260" height="{h + 0.05:.2f}"/>')
        y += pitch
        k += 1
    defs = (f'<clipPath id="lg"><path d="{ARCH}" transform="{tr}" fill-rule="evenodd"/></clipPath>'
            f'<clipPath id="bars">{"".join(bars)}</clipPath>'
            f'<clipPath id="disc"><circle cx="{C}" cy="{C}" r="157"/></clipPath>'
            f'<linearGradient id="trail" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BLUE}" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="{BLUE}" stop-opacity="0.34"/></linearGradient>')
    o.append(f'<path d="{ARCH}" transform="{tr}" fill="{BLUE}" fill-opacity="0.2" fill-rule="evenodd"/>')
    if bars:
        o.append(f'<g clip-path="url(#bars)"><path d="{ARCH}" transform="{tr}" fill="{BLUE}" fill-rule="evenodd"/></g>')
    if flash > 0.01:
        o.append(f'<path d="{ARCH}" transform="{tr}" fill="{WHITE}" fill-opacity="{flash:.3f}" fill-rule="evenodd"/>')
    ol = 0.95 if not locked else 0.95
    o.append(f'<path d="{ARCH}" transform="{tr}" fill="none" stroke="{WHITE if locked else BLUE}" '
             f'stroke-width="{1.6 / s:.3f}" stroke-opacity="{ol}" stroke-linejoin="miter" fill-rule="evenodd"/>')

    # -- scan beam -----------------------------------------------------------------
    if 0 < scan < 1:
        ys = top - 8 + (bot - top + 16) * scan
        o.append(f'<g clip-path="url(#disc)"><rect x="{C - 160}" y="{ys - 46:.2f}" width="320" height="46" fill="url(#trail)"/>'
                 f'<path d="M{C - 160} {ys:.2f}H{C + 160}" stroke="{WHITE}" stroke-width="1.6"/></g>')
        half = math.sqrt(max(0.0, 158 ** 2 - (ys - C) ** 2))
        for sg in (-1, 1):
            x = C + sg * half
            o.append(f'<path d="M{x + sg * 4:.2f} {ys:.2f}l{sg * 9} -4.5v9z" fill="{WHITE}"/>')
        o.append(f'<g clip-path="url(#lg)"><path d="M{C - 160} {ys:.2f}H{C + 160}" stroke="{WHITE}" stroke-width="3.2"/></g>')

    # -- three tip markers: orbit while searching, snap onto the logo tips ----------
    if locked:
        mr, mo = 0.0, 0.0
    else:
        u_in = (T_LOCK - 0.065)
        if t < T_LOCK:
            mr = 1 - back_out((t - u_in) / 0.065, 2.6) if t > u_in else 1.0
        else:
            mr = ease((t - T_REL) / 0.07)
        mo = 360 * ease5(search)
    mcol = AMBER if locked and since < 0.10 else WHITE
    for i, a0 in enumerate(TIPS):
        a = a0 + mo
        r = 150 + 96 * mr
        cx_, cy_ = pol(r, a)
        g = (f'<g transform="translate({cx_:.2f} {cy_:.2f}) rotate({a:.2f})">'
             f'<path d="M15 -15H2V15H15" fill="none" stroke="{mcol}" stroke-width="2.6" stroke-linejoin="miter"/>'
             f'<path d="M22 0H60" stroke="{mcol}" stroke-width="1" stroke-opacity="0.9"/>'
             f'<path d="M-3 0l-7 -4v8z" fill="{mcol}"/></g>')
        o.append(g)

    # -- readouts ---------------------------------------------------------------------
    blink = (f // 3) % 2 == 0
    lx, ly = C - 248, C - 248
    o.append(path(f"M{lx} {ly + 30}V{ly}H{lx + 30}", BLUE, 1.6, 0.9))
    o.append(text(lx + 8, ly + 14, "TGT 01 / ARCH", 9, WHITE, 0.9))
    if locked:
        o.append(f'<rect x="{lx + 8}" y="{ly + 20}" width="46" height="13" fill="{AMBER}"/>')
        o.append(text(lx + 12, ly + 30, "LOCK", 10, "#000", 1.0, extra='font-weight="bold"'))
    elif t < T_LOCK:
        o.append(text(lx + 8, ly + 30, "ACQUIRE" if t >= T_SCAN0 else "SEARCH", 10, BLUE, 1.0 if blink else 0.35))
    else:
        o.append(text(lx + 8, ly + 30, "RELEASE", 10, BLUE, 1.0 if blink else 0.35))
    rx, ry = C + 248, C + 248
    o.append(path(f"M{rx} {ry - 30}V{ry}H{rx - 30}", BLUE, 1.6, 0.9))
    brg = (rc % 360)
    o.append(text(rx - 8, ry - 22, f"BRG {brg:05.1f}", 9, WHITE, 0.9, "end"))
    o.append(text(rx - 8, ry - 9, f"{scan * 100:03.0f}% 0x{hexword(f if not locked else 9999)}", 9, BLUE, 0.9, "end"))
    rx2, ry2 = C + 248, C - 248
    o.append(path(f"M{rx2 - 30} {ry2}H{rx2}V{ry2 + 30}", BLUE, 1.6, 0.9))
    o.append(text(rx2 - 8, ry2 + 14, f"F {f:03d}/{n}", 9, BLUE, 0.9, "end"))
    lx2, ly2 = C - 248, C + 248
    o.append(path(f"M{lx2} {ly2 - 30}V{ly2}H{lx2 + 30}", BLUE, 1.6, 0.9))
    # small level meter: 8 cells that fill with the scan
    for j in range(8):
        on = scan * 8 > j + 0.5 and t < T_REL
        o.append(f'<rect x="{lx2 + 8 + j * 7}" y="{ly2 - 16}" width="4.5" height="9" fill="{WHITE if on else BLUE}" '
                 f'fill-opacity="{1.0 if on else 0.35}"/>')
    return doc("".join(o), defs)


# ==============================================================================
# 2. arch-h-gimbal
# ==============================================================================
def v_add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def v_mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def v_dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def v_cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def rot(v, axis, ang):
    """Rodrigues rotation of v about unit axis by ang radians."""
    c, s_ = math.cos(ang), math.sin(ang)
    return v_add(v_add(v_mul(v, c), v_mul(v_cross(axis, v), s_)), v_mul(axis, v_dot(axis, v) * (1 - c)))


GM_TILT = math.radians(64)
GM_ROLL = math.radians(-17)
GM_PERSP = 2400.0


def gm_basis():
    e1, e2, nz = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    X, Z = (1, 0, 0), (0, 0, 1)
    out = []
    for v in (e1, e2, nz):
        v = rot(v, X, GM_TILT)
        v = rot(v, Z, GM_ROLL)
        out.append(v)
    return out


GM_E1, GM_E2, GM_N = gm_basis()


class Ring:
    """A ring in 3D; collects stroked polylines split into back (z<0) and front."""

    def __init__(self, radius, beta_deg, phi):
        b = math.radians(beta_deg)
        axis = v_add(v_mul(GM_E1, math.cos(b)), v_mul(GM_E2, math.sin(b)))
        self.R = radius
        self.e1 = rot(GM_E1, axis, phi)
        self.e2 = rot(GM_E2, axis, phi)
        self.n = rot(GM_N, axis, phi)
        self.back, self.front = [], []

    def pt(self, deg, dr=0.0, h=0.0):
        a = math.radians(deg)
        r = self.R + dr
        p = v_add(v_add(v_mul(self.e1, r * math.cos(a)), v_mul(self.e2, r * math.sin(a))), v_mul(self.n, h))
        k = 1 / (1 - p[2] / GM_PERSP)
        return C + p[0] * k, C + p[1] * k, p[2]

    def _emit(self, pts, style):
        run, sign = [], None
        for x, y, z in pts:
            sg = z >= 0
            if sign is None or sg == sign:
                run.append((x, y))
            else:
                run.append((x, y))
                (self.front if sign else self.back).append((run, style))
                run = [(x, y)]
            sign = sg
        if len(run) > 1:
            (self.front if sign else self.back).append((run, style))

    def arc(self, a0, a1, style, dr=0.0, h=0.0, step=2.0):
        k = max(2, int(math.ceil((a1 - a0) / step)) + 1)
        self._emit([self.pt(a0 + (a1 - a0) * i / (k - 1), dr, h) for i in range(k)], style)

    def tick(self, a, style, dr0=0.0, dr1=0.0, h0=0.0, h1=0.0):
        self._emit([self.pt(a, dr0, h0), self.pt(a, dr1, h1)], style)

    def render(self, which):
        groups = {}
        for run, style in (self.front if which == "front" else self.back):
            groups.setdefault(style, []).append("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in run))
        return groups


GM_H = 176
GM_CY = C - GM_H * 0.06


def frame_gimbal(f, n):
    t = f / n
    # tumble phase per ring: staggered launch, staggered snap back into the shared plane
    sched = ((0.10, 0.76, 1), (0.13, 0.83, -2), (0.16, 0.90, 3))
    phis, settles = [], []
    for t0, t1, k in sched:
        u = clamp((t - t0) / (t1 - t0))
        g = ease5(u)
        since = t - t1
        wob = math.exp(-since / 0.022) * math.sin(since * 170) * 0.085 if since > 0 else 0.0
        phis.append(k * math.pi * g + wob)
        settles.append(since)
    T_ALIGN = sched[2][1]
    aligned = t >= T_ALIGN or t < sched[0][0]
    since_al = (t - T_ALIGN) % 1.0
    flash = math.exp(-since_al / 0.03) if aligned else 0.0

    outer = Ring(250, 0, phis[0])
    mid = Ring(203, 58, phis[1])
    inner = Ring(152, 121, phis[2])

    # styles: (stroke, width)
    HB, HW = (BLUE, 0.9), (WHITE, 1.0)
    # outer: a tick-ladder band (two hairline edges, rungs every 3 deg, heavier every 15)
    sp = 15 * t * 2
    outer.arc(0, 360, HB, h=-7)
    outer.arc(0, 360, HB, h=7)
    outer.arc(0, 360, HB, dr=-10)
    for k in range(120):
        a = 3 * k + sp
        if k % 5 == 0:
            outer.tick(a, (WHITE, 1.5), h0=-11, h1=11)
            outer.tick(a, (WHITE, 1.5), dr0=-10, dr1=10)
        else:
            outer.tick(a, (BLUE, 0.9), h0=-7, h1=7)
    for a in (0, 180):                               # two heavy blocks, mirror-symmetric about the tumble axis
        outer.arc(a - 14, a + 14, (BLUE, 5), h=0, step=1.5)
        outer.arc(a - 14, a + 14, (BLUE, 3), dr=-14, step=1.5)
        outer.arc(a - 14, a + 14, (BLUE, 2.2), h=-13, step=1.5)
        outer.arc(a - 14, a + 14, (BLUE, 2.2), h=13, step=1.5)

    # mid: heavy broken ring + hairline companion and radial teeth
    sm = -90 * t * 2
    for a in (0, 90, 180, 270):
        mid.arc(a + sm + 9, a + sm + 81, (BLUE, 6.5), step=1.5)
        mid.tick(a + sm + 9, HW, dr0=-9, dr1=14)
        mid.tick(a + sm + 81, HW, dr0=-9, dr1=14)
    mid.arc(0, 360, HW, dr=13)
    for k in range(36):
        mid.tick(10 * k + sm + 5, HB, dr0=13, dr1=20)

    # inner: white hairline double ring with short teeth, spinning the other way
    si = 30 * t * 2
    inner.arc(0, 360, (WHITE, 1.6))
    inner.arc(0, 360, HB, dr=-8)
    for k in range(24):
        inner.tick(15 * k + si, (WHITE, 1.2), dr0=0, dr1=9)
    for a in (0, 120, 240):
        inner.arc(a + si * 4 + 20, a + si * 4 + 70, (BLUE, 4), dr=-8, step=1.5)

    rings = (outer, mid, inner)
    o = []
    # fixed frame: fine outer scale and cross hairs
    o.append(path(arc_d(300, 0, 360), BLUE, 0.6, 0.3))
    o.append(path(ticks_d(294, 306, [0, 90, 180, 270]), WHITE, 1.2, 0.9))
    o.append(path(ticks_d(297, 303, [10 * k for k in range(36) if k % 9]), BLUE, 0.8, 0.6))

    def draw(which, dim):
        for r in rings:
            for (stroke, w), ds in r.render(which).items():
                d = "".join(ds)
                if which == "front":
                    o.append(path(d, "#000", w + 4.5, 1.0, 'stroke-linecap="butt"'))
                o.append(path(d, stroke, w if which == "front" else max(0.7, w * 0.8), dim))

    draw("back", 0.38)
    s, tx, ty, tr = logo_tr(GM_H, C, GM_CY)
    o.append(f'<path d="{ARCH}" transform="{tr}" fill="#000" stroke="#000" stroke-width="{7 / s:.2f}" fill-rule="evenodd"/>')
    o.append(f'<path d="{ARCH}" transform="{tr}" fill="{WHITE}" fill-rule="evenodd"/>')
    draw("front", 1.0)

    # amber confirm: a short arc + pips on the fixed scale when all three rings share a plane
    o.append(path("".join(arc_d(300, a - 12, a + 12) for a in (45, 135, 225, 315)),
                  AMBER if aligned else BLUE, 2.4 + 2.0 * flash, 1.0 if aligned else 0.9))
    # readouts
    def deg(p):
        return math.degrees(p) % 360
    lx, ly = C - 236, C - 236
    o.append(text(lx, ly + 8, "GIMBAL / ARCH", 9, WHITE, 0.9))
    for i, nm in enumerate("ABC"):
        o.append(text(lx, ly + 21 + 11 * i, f"{nm} {deg(phis[i]):05.1f}", 9, BLUE, 0.95))
    rx, ry = C + 236, C + 236
    if aligned:
        o.append(f'<rect x="{rx - 62}" y="{ry - 13}" width="62" height="13" fill="{AMBER}"/>')
        o.append(text(rx - 5, ry - 3, "ALIGNED", 10, "#000", 1.0, "end", 'font-weight="bold"'))
    else:
        o.append(text(rx, ry - 3, "SLEWING", 10, BLUE, 1.0 if (f // 3) % 2 == 0 else 0.35, "end"))
    o.append(text(rx, ry - 18, f"0x{hexword(f)} {f:03d}", 9, BLUE, 0.9, "end"))
    return doc("".join(o))


THEMES = {
    "arch-h-lock": (frame_lock, 120, 2, "Targeting reticle searches, scans the Arch logo in, locks and holds"),
    "arch-h-gimbal": (frame_gimbal, 120, 2, "Three tick-marked rings tumble in 3D around the Arch logo and snap into one plane"),
}

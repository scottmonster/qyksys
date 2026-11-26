#!/usr/bin/env python3
"""Kinetic-geometry Plymouth themes: choreographed straight-line animation around the Arch logo.

Render/review:  run.py kinetic.py OUT_DIR
"""
import importlib.util
import math
import pathlib

_p = pathlib.Path(__file__).resolve().parent.parent / "make-arch-plymouth-themes.py"
_s = importlib.util.spec_from_file_location("base", _p)
base = importlib.util.module_from_spec(_s)
_s.loader.exec_module(base)

ARCH_PATH, BBOX, mix = base.ARCH_PATH, base.BBOX, base.mix
BLUE, WHITE = "#1793d1", "#ffffff"

S = 640                    # frame size (px)
C = S / 2
SLOPE = 0.5                # the logo's flanks run 1 across for 2 down
PHI = math.degrees(math.atan(SLOPE))


# ---- timing helpers ---------------------------------------------------------------
def clamp01(v):
    return max(0.0, min(1.0, v))


def seg(t, a, b):
    """0..1 progress of t through [a, b]."""
    return clamp01((t - a) / (b - a))


def out_expo(p):
    return 1.0 if p >= 1 else 1 - 2 ** (-10 * p)


def in_expo(p):
    return 0.0 if p <= 0 else 2 ** (10 * (p - 1))


def in_cubic(p):
    return p ** 3


def out_cubic(p):
    return 1 - (1 - p) ** 3


def io_cubic(p):
    return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def out_back(p, k=1.9):
    """Ease out with overshoot (k = how far past the target)."""
    return 1 + (k + 1) * (p - 1) ** 3 + k * (p - 1) ** 2


def in_back(p, k=2.2):
    """Ease in with anticipation (pulls back before it goes)."""
    return (k + 1) * p ** 3 - k * p ** 2


# ---- canvas -------------------------------------------------------------------------
def frame(body, defs="", fade_from=0.72):
    """Black square; everything is faded out radially so the square is never visible."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}"><defs>'
            f'<radialGradient id="rf" cx="0.5" cy="0.5" r="0.5"><stop offset="{fade_from}" stop-color="#fff"/>'
            f'<stop offset="0.97" stop-color="#000"/><stop offset="1" stop-color="#000"/></radialGradient>'
            f'<mask id="edge" maskUnits="userSpaceOnUse" x="0" y="0" width="{S}" height="{S}">'
            f'<rect width="{S}" height="{S}" fill="url(#rf)"/></mask>{defs}</defs>'
            f'<rect width="{S}" height="{S}" fill="#000"/><g mask="url(#edge)">{body}</g></svg>')


def placement(height, cy):
    x0, y0, x1, y1 = BBOX
    s = height / (y1 - y0)
    tx = C - (x0 + x1) / 2 * s
    ty = cy - (y0 + y1) / 2 * s
    return s, tx, ty, f"translate({tx:.2f} {ty:.2f}) scale({s:.5f})"


def logo(tr, fill, extra=""):
    return f'<path d="{ARCH_PATH}" transform="{tr}" fill="{fill}" fill-rule="evenodd" {extra}/>'


def line(x1, y1, x2, y2, w, col=WHITE, op=1.0, cap="butt"):
    if op <= 0.004 or w <= 0.01:
        return ""
    return (f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{col}" '
            f'stroke-width="{w:.2f}" stroke-opacity="{op:.3f}" stroke-linecap="{cap}"/>')


def poly(pts, fill, op=1.0, extra=""):
    if op <= 0.004:
        return ""
    return (f'<polygon points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in pts)}" fill="{fill}" '
            f'fill-opacity="{op:.3f}" {extra}/>')


# ===================================================================================
# 1. arch-k-compass: two blades hinge open from the apex and cut the logo out
# ===================================================================================
def _open(t):
    """How far the blades are open: 0 = shut (vertical), 1 = on the logo's flanks."""
    if t < 0.115: return 0.0
    if t < 0.30:  return out_back(seg(t, 0.115, 0.30), 2.4)
    if t < 0.70:  return 1.0
    if t < 0.765: return 1.0 + 0.16 * io_cubic(seg(t, 0.70, 0.765))      # anticipation: open wider
    if t < 0.835: return 1.16 * (1 - in_cubic(seg(t, 0.765, 0.835)))     # snap shut
    return 0.0


def frame_compass(f, n):
    t = f / n
    s, tx, ty, tr = placement(318, C + 8)
    ax, ay = 128 * s + tx, BBOX[1] * s + ty                  # apex
    by = BBOX[3] * s + ty                                    # base line
    lag = 0.022                                              # right blade trails the left one

    def ang(tt, side):
        return side * PHI * _open(tt - (lag if side > 0 else 0))

    def pt(deg, r):
        a = math.radians(deg)
        return ax + math.sin(a) * r, ay + math.cos(a) * r

    # the blades grow out of the apex as one vertical stroke, and collapse back into it
    grow = out_expo(seg(t, 0.02, 0.115)) * (1 - in_expo(seg(t, 0.84, 0.955)))
    if grow <= 0.002:
        return frame("")
    down, up = 640 * grow, 190 * grow
    moving = (0.115 < t < 0.33) or (0.69 < t < 0.84)
    # heavy while they move, hairline while they hold
    heavy = 1 - io_cubic(seg(t, 0.30, 0.37)) + io_cubic(seg(t, 0.665, 0.72))
    wt = 1.4 + 9.6 * clamp01(heavy)

    defs, body = [], []
    # the logo, cut out by the opening wedge: a white leading edge with blue following behind it
    for cid, d, col in (("ww", 0.0, WHITE), ("wb", 0.05, BLUE)):
        oL = min(abs(ang(t, -1)), abs(ang(t - d, -1))) if d else abs(ang(t, -1))
        oR = min(abs(ang(t, 1)), abs(ang(t - d, 1))) if d else abs(ang(t, 1))
        if oL < 0.05 and oR < 0.05:
            continue
        defs.append(f'<clipPath id="{cid}">{poly([(ax, ay - 4), pt(-oL, 900), pt(oR, 900)], "#fff")}</clipPath>')
        body.append(f'<g clip-path="url(#{cid})">{logo(tr, col)}</g>')

    # base rule: shoots out from the centre once the blades lock, with a tick scale
    rule = out_expo(seg(t, 0.285, 0.40)) * (1 - in_cubic(seg(t, 0.70, 0.78)))
    if rule > 0.002:
        half = 292 * rule
        yy = by + 15
        body.append(line(C - half, yy, C + half, yy, 1.3))
        for k in range(-14, 15):
            x = C + k * 20
            if abs(x - C) < half - 2:
                body.append(line(x, yy, x, yy + (11 if k % 5 == 0 else 5), 1.3, op=0.9))
        # heavy counter-bar that slides along the rule and settles under the logo
        bx = C - 400 + 400 * out_back(seg(t, 0.33, 0.47), 1.4) + 520 * in_back(seg(t, 0.66, 0.76))
        body.append(f'<rect x="{bx - 59:.2f}" y="{yy + 20:.2f}" width="118" height="7" fill="{WHITE}"/>')

    # echo fan: hairlines at the angles the blades have just passed through
    if moving:
        for side in (-1, 1):
            for k in range(1, 9):
                a = ang(t - k * 0.0085, side)
                if abs(a - ang(t, side)) < 0.5:
                    continue
                op = 0.75 * (1 - k / 9)
                body.append(line(*pt(a + 180, up * 0.9), *pt(a, down), 1.2, op=op))

    # the blades themselves: hairline above the apex, heavy below it
    for side in (-1, 1):
        a = ang(t, side)
        if side > 0 and abs(a) < 0.05 and abs(ang(t, -1)) < 0.05:
            continue                                         # both vertical: draw one stroke only
        body.append(line(*pt(a + 180, up), ax, ay, 1.4))
        body.append(line(ax, ay, *pt(a, down), wt))

    # hold: a ray swings across from the left blade to the right one, cutting a black line through the
    # logo (white where it leaves it); when it lands, a heavy dash fires out along the right blade
    sw = seg(t, 0.39, 0.555)
    if 0 < sw < 1:
        defs.append(f'<clipPath id="lg"><path d="{ARCH_PATH}" transform="{tr}" fill-rule="evenodd"/></clipPath>')
        cut, lit = [], []
        for k in range(0, 7):
            pk = clamp01(sw - k * 0.035)
            if k and (pk <= 0 or sw >= 1):
                continue
            a = PHI * (2 * io_cubic(pk) - 1)
            op = 1.0 if k == 0 else 0.55 * (1 - k / 7)
            w = 3.2 if k == 0 else 1.2
            cut.append(line(ax, ay, *pt(a, 640), w, "#000", op))
            lit.append(line(ax, ay, *pt(a, 640), 1.3 if k == 0 else 1.0, WHITE, op * (1.0 if k == 0 else 0.6)))
        body.append("".join(lit))
        body.append(f'<g clip-path="url(#lg)">{logo(tr, BLUE)}{"".join(cut)}</g>')
    p = seg(t, 0.53, 0.675)
    if 0 < p < 1:
        r = -200 + 800 * io_cubic(p)
        ln = 30 + 80 * math.sin(math.pi * p)
        body.append(line(*pt(PHI, r), *pt(PHI, r + ln), 6))

    return frame("".join(body), "".join(defs), fade_from=0.74)


# ===================================================================================
# 2. arch-k-chevron: chevrons of graded weight rise, stack into the logo, sweep away
# ===================================================================================
# band k lies between two nested chevrons whose tips sit A[k] and A[k]+W[k] below the apex (logo units)
_W = [41, 30, 22, 16, 11, 7.5, 5, 3.5, 3.5, 3.5]
_GAP = 5.0
_A = []
_a = -9.0
for _w in _W:
    _A.append(_a)
    _a += _w + _GAP


def _chev(a0, a1, dy, ybot):
    """Chevron band polygon in logo units: tips at a0 / a1 below the apex, moved down by dy, legs cut at ybot."""
    y0, y1 = BBOX[1] + a0 + dy, BBOX[1] + a1 + dy
    if ybot <= y0:
        return None
    h0, h1 = (ybot - y0) * SLOPE, max(0.0, (ybot - y1) * SLOPE)
    if ybot <= y1:
        return [(128, y0), (128 + h0, ybot), (128 - h0, ybot)]
    return [(128, y0), (128 + h0, ybot), (128 + h1, ybot), (128, y1), (128 - h1, ybot), (128 - h0, ybot)]


def frame_chevron(f, n):
    t = f / n
    s, tx, ty, tr = placement(322, C + 6)
    K = len(_W)
    defs = [f'<clipPath id="lg"><path d="{ARCH_PATH}" fill-rule="evenodd"/></clipPath>']
    under, over = [], []
    base_y = BBOX[3]
    far = 520.0                                              # logo units: well outside the frame

    merge = io_cubic(seg(t, 0.455, 0.53)) * (1 - io_cubic(seg(t, 0.64, 0.685)))   # gaps close into a solid logo
    for k in range(K):
        a0, a1 = _A[k], _A[k] + _W[k]
        t_in = 0.02 + 0.265 * (k / (K - 1)) ** 0.8          # stagger: the rhythm quickens
        d_in = 0.16
        t_out = 0.69 + 0.14 * (k / (K - 1)) ** 0.8             # peel away from the outside in
        d_out = 0.14
        if t < t_in or t >= t_out + d_out:
            continue
        if t < t_in + d_in:                                  # rising from below, overshooting its seat
            p = seg(t, t_in, t_in + d_in)
            dy = 330 * (1 - out_back(p, 1.5))
            under.append(poly(_chev(a0, a1, dy, far) or [], WHITE) if _chev(a0, a1, dy, far) else "")
        elif t < t_out:                                      # seated: trim the legs, turn blue
            q = seg(t, t_in + d_in, t_in + d_in + 0.07)
            ybot = far + (base_y + 4 - far) * out_expo(q)
            g0 = a0 - (_GAP / 2 + 0.4) * merge if k else a0
            g1 = a1 + (_GAP / 2 + 0.4) * merge
            if k == K - 1:
                g1 = a1 + 60 * merge
            if q < 1:                                        # white legs retract under the logo
                c = _chev(a0, a1, 0, ybot)
                if c:
                    under.append(poly(c, WHITE, 1 - seg(q, 0.7, 1)))
            col = mix(WHITE, BLUE, io_cubic(seg(q, 0.15, 1)))
            under.append(f'<g clip-path="url(#lg)">{poly(_chev(g0, g1, 0, far), col)}</g>')
        else:                                                # anticipate (dip), then shoot up and out
            p = seg(t, t_out, t_out + d_out)
            if p < 0.32:                                     # the dip: still part of the logo
                dy = 9 * math.sin(math.pi * p / 0.32)
                under.append(f'<g clip-path="url(#lg)">{poly(_chev(a0, a1, dy, far), mix(BLUE, WHITE, p / 0.32))}</g>')
            else:
                q = (p - 0.32) / 0.68
                dy = -640 * in_cubic(q)
                ybot = base_y + 4 + (far - base_y) * out_expo(q * 2.5)   # legs shoot back out
                thin = 1 - 0.8 * in_cubic(q)                 # the band slims to a hairline as it goes
                mid, hw = (a0 + a1) / 2, max((a1 - a0) / 2 * thin, 0.7)
                c = _chev(mid - hw, mid + hw, dy, ybot + dy)
                if c:
                    under.append(poly(c, WHITE))

    # hold: hairline chevrons keep rising through the solid logo (black cut inside, white outside)
    for j, t0 in enumerate((0.47, 0.525, 0.58)):
        p = seg(t, t0, t0 + 0.2)
        if 0 < p < 1:
            dy = 300 - 620 * (0.5 * p + 0.5 * io_cubic(p))
            w = (1.6, 1.6, 4.2)[j]
            c = _chev(0, w, dy, far)
            if c:
                over.append(poly(c, WHITE))
                over.append(f'<g clip-path="url(#lg)">{poly(c, "#000")}</g>')

    body = f'<g transform="{tr}">{"".join(under)}{"".join(over)}</g>'
    return frame(body, "".join(defs), fade_from=0.70)


THEMES = {
    "arch-k-compass": (frame_compass, 110, 2, "Two blades hinge open from the apex and cut the Arch logo out of black"),
    "arch-k-chevron": (frame_chevron, 110, 2, "Chevrons of graded weight rise and stack into the Arch logo, then sweep away"),
}

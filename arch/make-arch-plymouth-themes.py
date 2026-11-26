#!/usr/bin/env python3
"""Generate qyksys's Arch-logo Plymouth themes.

    make-arch-plymouth-themes.py OUT_DIR [THEME...]
    make-arch-plymouth-themes.py --list

More themes live in plymouth-themes/*.py next to this script (each defines a
THEMES dict like the one below); they are picked up automatically.

Writes OUT_DIR/<theme>/ with progress-N.png frames, <theme>.plymouth and
<theme>.script, the same layout as the adi1090x themes, so qyk-plymouth-theme
can preview and set them. Needs python3 and rsvg-convert (librsvg).

Themes: arch-splash, arch-pulse, arch-orbit, arch-scan, arch-draw,
arch-vortex, arch-bloom, arch-lattice, arch-converge, arch-twirl,
arch-shards, arch-tunnel, arch-hatch, arch-blueprint, arch-slice.
The Arch Linux logo is a trademark of Arch Linux; these are for personal use.
"""
import math
import os
import random
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

# The Arch mark (the "A"), from /usr/share/pixmaps/archlinux-logo.svg, 256x256 viewBox.
ARCH_PATH = (
    "m127.98 12.07c-10.316 25.309-16.543 41.855-28.031 66.41 7.043 7.4609 15.691 16.156 29.734 "
    "25.977-15.098-6.207-25.395-12.445-33.094-18.918-14.703 30.68-37.742 74.391-84.492 158.39 "
    "36.746-21.219 65.23-34.293 91.773-39.289-1.1406-4.8945-1.7852-10.195-1.7422-15.734l0.042969"
    "-1.1719c0.58203-23.551 12.828-41.645 27.336-40.418 14.508 1.2266 25.781 21.316 25.199 44.867"
    "-0.10938 4.4219-0.60938 8.6914-1.4805 12.641 26.258 5.1328 54.438 18.18 90.684 39.105-7.1484"
    "-13.156-13.527-25.016-19.621-36.316-9.5938-7.4336-19.605-17.117-40.023-27.594 14.035 3.6406 "
    "24.082 7.8516 31.914 12.555-61.941-115.32-66.957-130.66-88.199-180.5z"
)
BLUE = "#1793d1"      # Arch blue
LIGHT = "#7cc8f0"
WHITE = "#eef6fb"


# ---- geometry: flatten the path into polygons -------------------------------
def flatten(d, steps=16):
    toks = re.findall(r"[mMcClLzZ]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?", d)
    polys, cur, x, y, cmd, i = [], [], 0.0, 0.0, None, 0
    sx = sy = 0.0

    def num():
        nonlocal i
        v = float(toks[i]); i += 1
        return v

    while i < len(toks):
        if re.fullmatch(r"[mMcClLzZ]", toks[i]):
            cmd = toks[i]; i += 1
            if cmd in "zZ":
                if cur: polys.append(cur)
                cur, x, y = [], sx, sy
                continue
        rel = cmd.islower()
        if cmd in "mM":
            nx, ny = num(), num()
            x, y = (x + nx, y + ny) if rel else (nx, ny)
            if cur: polys.append(cur)
            cur, sx, sy = [(x, y)], x, y
            cmd = "l" if rel else "L"          # implicit lineto after moveto
        elif cmd in "lL":
            nx, ny = num(), num()
            x, y = (x + nx, y + ny) if rel else (nx, ny)
            cur.append((x, y))
        elif cmd in "cC":
            p = [num() for _ in range(6)]
            if rel: p = [p[0] + x, p[1] + y, p[2] + x, p[3] + y, p[4] + x, p[5] + y]
            x0, y0 = x, y
            for k in range(1, steps + 1):
                t = k / steps; mt = 1 - t
                cur.append((mt**3 * x0 + 3 * mt * mt * t * p[0] + 3 * mt * t * t * p[2] + t**3 * p[4],
                            mt**3 * y0 + 3 * mt * mt * t * p[1] + 3 * mt * t * t * p[3] + t**3 * p[5]))
            x, y = p[4], p[5]
    if cur: polys.append(cur)
    return polys


POLYS = flatten(ARCH_PATH)
XS = [p[0] for poly in POLYS for p in poly]
YS = [p[1] for poly in POLYS for p in poly]
BBOX = (min(XS), min(YS), max(XS), max(YS))
PATH_LEN = sum(math.dist(a, b) for poly in POLYS for a, b in zip(poly, poly[1:] + poly[:1]))


def inside(px, py):
    """Even-odd point-in-polygon over all subpaths (the logo uses evenodd)."""
    c = False
    for poly in POLYS:
        n = len(poly)
        for k in range(n):
            (x1, y1), (x2, y2) = poly[k], poly[(k + 1) % n]
            if (y1 > py) != (y2 > py) and px < (x2 - x1) * (py - y1) / (y2 - y1) + x1:
                c = not c
    return c


# ---- frame canvas -------------------------------------------------------------
SIZE = 520                 # frame is SIZE x SIZE px, drawn centred on the screen
LOGO = 330                 # logo height in px


def logo_transform(height=LOGO, cx=SIZE / 2, cy=SIZE / 2):
    x0, y0, x1, y1 = BBOX
    s = height / (y1 - y0)
    tx = cx - (x0 + x1) / 2 * s
    ty = cy - (y0 + y1) / 2 * s
    return s, tx, ty, f"translate({tx:.2f} {ty:.2f}) scale({s:.5f})"


def svg(body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" '
            f'viewBox="0 0 {SIZE} {SIZE}"><defs>{defs}</defs>'
            f'<rect width="{SIZE}" height="{SIZE}" fill="#000"/>{body}</svg>')


def glow(fid, std):
    return (f'<filter id="{fid}" x="-50%" y="-50%" width="200%" height="200%">'
            f'<feGaussianBlur stdDeviation="{std:.2f}" result="b"/>'
            f'<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')


def ease(t):
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


# ---- 1. arch-splash: sunflower dots inside the logo, rippling outward ---------
def splash_points():
    s, tx, ty, _ = logo_transform()
    x0, y0, x1, y1 = BBOX
    cx, cy = (x0 + x1) / 2, y0 + (y1 - y0) * 0.62      # ripple centre: the logo's "heart"
    pts, i, golden = [], 0, math.radians(137.508)
    while True:
        r = 2.9 * math.sqrt(i)
        if r > 190: break
        a = i * golden
        px, py = cx + r * math.cos(a), cy + r * math.sin(a)
        if inside(px, py):
            pts.append((px * s + tx, py * s + ty, r))
        i += 1
    return pts


def frame_splash(f, n, pts=[]):
    if not pts: pts.extend(splash_points())
    t = f / n
    out = []
    for x, y, r in pts:
        w = 0.5 + 0.5 * math.sin(2 * math.pi * (t * 1.0 - r / 120))
        rad = 1.1 + 3.2 * w
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rad:.2f}" fill="{mix(BLUE, WHITE, w * 0.85)}"/>')
    return svg("".join(out))


# ---- 2. arch-pulse: breathing glow + comet arc on a ring ----------------------
def frame_pulse(f, n):
    t = f / n
    b = 0.5 - 0.5 * math.cos(2 * math.pi * t)            # 0..1..0 breath
    _, _, _, tr = logo_transform(LOGO * 0.82)
    R = 228
    c = 2 * math.pi * R
    body = [f'<circle cx="260" cy="260" r="{R}" fill="none" stroke="{BLUE}" stroke-opacity="0.18" stroke-width="2"/>']
    for k, (length, op, w) in enumerate([(0.30, 0.15, 2), (0.20, 0.35, 2.5), (0.12, 0.65, 3), (0.05, 1.0, 3.5)]):
        rot = 360 * t * 2 - 90
        body.append(f'<circle cx="260" cy="260" r="{R}" fill="none" stroke="{LIGHT}" stroke-opacity="{op}" '
                    f'stroke-width="{w}" stroke-linecap="round" stroke-dasharray="{c * length:.1f} {c:.1f}" '
                    f'transform="rotate({rot - 360 * length:.2f} 260 260)" filter="url(#g2)"/>')
    body.append(f'<g transform="{tr}" filter="url(#g1)" opacity="{0.75 + 0.25 * b:.3f}">'
                f'<path d="{ARCH_PATH}" fill="{mix(BLUE, LIGHT, b * 0.6)}" fill-rule="evenodd"/></g>')
    return svg("".join(body), glow("g1", 3 + 11 * b) + glow("g2", 3))


# ---- 3. arch-orbit: three tilted orbits, dots pass behind and in front ---------
def frame_orbit(f, n):
    t = f / n
    _, _, _, tr = logo_transform(LOGO * 0.7)
    back, front, rings = [], [], []
    for k, tilt in enumerate((-30, 30, 90)):
        rx, ry = 225, 62
        rings.append(f'<ellipse cx="260" cy="260" rx="{rx}" ry="{ry}" fill="none" stroke="{BLUE}" '
                     f'stroke-opacity="0.22" stroke-width="1.5" transform="rotate({tilt} 260 260)"/>')
        for j in range(2):                                 # two dots per orbit, opposite
            a = 2 * math.pi * (t * (1 if k % 2 == 0 else -1) + k / 3 + j / 2)
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
            x, y = 260 + ex * ct - ey * st, 260 + ex * st + ey * ct
            depth = math.sin(a)                            # >0: in front of the logo
            r = 6 + 3 * depth
            dot = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}" fill="{mix(BLUE, WHITE, 0.5 + 0.5 * depth)}" '
                   f'opacity="{0.55 + 0.45 * max(depth, 0):.2f}" filter="url(#g2)"/>')
            (front if depth > 0 else back).append(dot)
    logo = (f'<g transform="{tr}" filter="url(#g1)"><path d="{ARCH_PATH}" fill="{WHITE}" '
            f'fill-rule="evenodd"/></g>')
    return svg("".join(rings + back) + logo + "".join(front), glow("g1", 4) + glow("g2", 4))


# ---- 4. arch-scan: scanline logo revealed by a sweeping bar -------------------
def frame_scan(f, n):
    t = f / n
    s, tx, ty, tr = logo_transform()
    top, bot = ty + BBOX[1] * s, ty + BBOX[3] * s
    sweep = min(t / 0.55, 1.0)
    bar = top - 10 + (bot - top + 20) * ease(sweep)
    fade = 1.0 if t < 0.88 else max(0.0, 1 - (t - 0.88) / 0.12)
    rnd = random.Random(f)
    lines = []
    y = top
    while y < bot:
        dx = 0.0
        if sweep < 1 and abs(y - bar) < 28 and rnd.random() < 0.35:
            dx = rnd.uniform(-14, 14)                      # glitch near the bar
        if y < bar:
            lines.append(f'<rect x="{dx:.1f}" y="{y:.1f}" width="{SIZE}" height="2.4" fill="{BLUE}"/>')
        y += 4
    clip = f'<clipPath id="c"><path d="{ARCH_PATH}" transform="{tr}" fill-rule="evenodd"/></clipPath>'
    body = f'<g opacity="{fade:.3f}"><g clip-path="url(#c)">{"".join(lines)}</g>'
    if sweep < 1:
        body += (f'<rect x="60" y="{bar - 1.5:.1f}" width="400" height="3" fill="{WHITE}" filter="url(#g1)"/>'
                 f'<rect x="60" y="{bar - 12:.1f}" width="400" height="24" fill="{LIGHT}" opacity="0.08"/>')
    else:                                                  # settled: a soft outline glow
        body += (f'<g transform="{tr}" filter="url(#g1)" opacity="0.5"><path d="{ARCH_PATH}" fill="none" '
                 f'stroke="{LIGHT}" stroke-width="{1.2 / s:.3f}"/></g>')
    body += "</g>"
    return svg(body, clip + glow("g1", 4))


# ---- 5. arch-draw: outline traces itself, fills, shine sweeps, fades ----------
def frame_draw(f, n):
    t = f / n
    s, tx, ty, tr = logo_transform()
    p_draw = ease(min(t / 0.42, 1))
    p_fill = ease(min(max((t - 0.38) / 0.2, 0), 1))
    p_shine = min(max((t - 0.6) / 0.22, 0), 1)
    fade = 1.0 if t < 0.88 else max(0.0, 1 - (t - 0.88) / 0.12)
    L = PATH_LEN
    defs = (f'<linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{LIGHT}"/><stop offset="1" stop-color="{BLUE}"/></linearGradient>'
            f'<linearGradient id="shine" gradientUnits="userSpaceOnUse" x1="{-80 + 680 * p_shine:.1f}" y1="0" '
            f'x2="{20 + 680 * p_shine:.1f}" y2="120"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
            f'<stop offset="0.5" stop-color="#fff" stop-opacity="0.75"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>'
            f'</linearGradient><clipPath id="c"><path d="{ARCH_PATH}" transform="{tr}" fill-rule="evenodd"/></clipPath>'
            + glow("g1", 3))
    body = (f'<g opacity="{fade:.3f}"><g transform="{tr}">'
            f'<path d="{ARCH_PATH}" fill="url(#fill)" fill-rule="evenodd" opacity="{p_fill:.3f}"/>'
            f'<path d="{ARCH_PATH}" fill="none" stroke="{LIGHT}" stroke-width="{2.2 / s:.3f}" stroke-linejoin="round" '
            f'stroke-dasharray="{L:.1f} {L:.1f}" stroke-dashoffset="{L * (1 - p_draw):.1f}" filter="url(#g1)"/></g>')
    if 0 < p_shine < 1:
        body += f'<rect width="{SIZE}" height="{SIZE}" fill="url(#shine)" clip-path="url(#c)"/>'
    body += "</g>"
    return svg(body, defs)


# ---- shared helpers for the lone/splash-style themes ------------------------------
def logo_dots(spacing, height=LOGO):
    """Phyllotaxis (sunflower) dots inside the logo, in frame pixels: (x, y, r_from_centre)."""
    s, tx, ty, _ = logo_transform(height)
    x0, y0, x1, y1 = BBOX
    cx, cy = (x0 + x1) / 2, y0 + (y1 - y0) * 0.62
    pts, i, golden = [], 0, math.radians(137.508)
    while True:
        r = spacing * math.sqrt(i)
        if r > 190: break
        a = i * golden
        px, py = cx + r * math.cos(a), cy + r * math.sin(a)
        if inside(px, py):
            pts.append((px * s + tx, py * s + ty, r * s))
        i += 1
    return pts


def logo_centre(height=LOGO):
    s, tx, ty, _ = logo_transform(height)
    x0, y0, x1, y1 = BBOX
    return (x0 + x1) / 2 * s + tx, (y0 + (y1 - y0) * 0.62) * s + ty


def outline_points(step, height=LOGO):
    """Points every `step` logo units along the outline, in frame pixels (centred)."""
    s, tx, ty, _ = logo_transform(height)
    out = []
    for poly in POLYS:
        carry = 0.0
        for a, b in zip(poly, poly[1:] + poly[:1]):
            seg = math.dist(a, b)
            d = carry
            while d < seg:
                k = d / seg
                out.append(((a[0] + (b[0] - a[0]) * k) * s + tx, (a[1] + (b[1] - a[1]) * k) * s + ty))
                d += step
            carry = d - seg
    return out


def to_logo(px, py, height=LOGO):
    s, tx, ty, _ = logo_transform(height)
    return (px - tx) / s, (py - ty) / s


# ---- 6. arch-vortex (lone): beaded strings swirling around a dotted logo ---------
def frame_vortex(f, n, cache={}):
    if "dots" not in cache:
        cache["dots"] = logo_dots(4.6, LOGO * 0.6)
    t = f / n
    swirl = math.sin(2 * math.pi * t) * 1.25             # twist one way, then back
    spin = 2 * math.pi * t / 6
    out = []
    for k in range(28):
        base = 2 * math.pi * k / 28 + spin
        for j in range(11):
            u = j / 10                                     # 0 inner .. 1 outer
            r = 150 + 100 * u
            a = base + swirl * u * u
            x, y = 260 + r * math.cos(a), 260 + r * math.sin(a)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{0.9 + 2.1 * u:.2f}" '
                       f'fill="{mix(BLUE, WHITE, 0.25 + 0.75 * u)}" opacity="{0.35 + 0.65 * u:.2f}"/>')
    cx, cy = logo_centre(LOGO * 0.6)
    for x, y, r in cache["dots"]:
        w = 0.5 + 0.5 * math.sin(2 * math.pi * (t * 2) - r / 18)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{1.4 + 1.2 * w:.2f}" fill="{mix(BLUE, WHITE, w)}"/>')
    return svg("".join(out))


# ---- 7. arch-bloom (splash): breathing sunflower; dots inside the logo light up --
def frame_bloom(f, n):
    t = f / n
    b = 0.5 - 0.5 * math.cos(2 * math.pi * t)            # breath 0..1..0
    scale = 0.72 + 0.4 * b
    turn = 2 * math.pi * t * 0.15
    golden = math.radians(137.508)
    cx, cy = logo_centre()
    out = []
    for i in range(1, 760):
        r = 8.6 * math.sqrt(i) * scale
        if r > 252: break
        a = i * golden + turn
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        if not (0 <= x <= SIZE and 0 <= y <= SIZE): continue
        lit = inside(*to_logo(x, y))
        size = (1.2 + 2.6 * (r / 250)) * (0.7 + 0.5 * b)
        if lit:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{size + 0.8:.2f}" fill="{mix(BLUE, LIGHT, b)}"/>')
        else:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{size * 0.7:.2f}" fill="#5d6b78" opacity="0.55"/>')
    return svg("".join(out))


# ---- 8. arch-lattice (lone's 3D): beaded wireframe of the logo, rotating --------
def frame_lattice(f, n, cache={}):
    if "pts" not in cache:
        cache["pts"] = outline_points(9, LOGO * 0.9)
    t = f / n
    th = 2 * math.pi * t
    depth, fov = 34, 900
    items = []
    pts = cache["pts"]
    for i, (x, y) in enumerate(pts):
        X = x - 260
        for zsign in (-1, 1):
            Z = zsign * depth
            xr, zr = X * math.cos(th) + Z * math.sin(th), -X * math.sin(th) + Z * math.cos(th)
            p = fov / (fov + zr)
            items.append((zr, 260 + xr * p, 260 + (y - 260) * p, p))
        if i % 3 == 0:                                     # struts between the two faces
            for k in range(1, 4):
                Z = -depth + 2 * depth * k / 4
                xr, zr = X * math.cos(th) + Z * math.sin(th), -X * math.sin(th) + Z * math.cos(th)
                p = fov / (fov + zr)
                items.append((zr, 260 + xr * p, 260 + (y - 260) * p, p * 0.7))
    items.sort(key=lambda it: -it[0])                      # far first
    out = []
    for zr, x, y, p in items:
        near = max(0.0, min(1.0, 0.5 - zr / (2 * depth * 2.2)))
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{1.3 + 1.9 * p * near + 0.4:.2f}" '
                   f'fill="{mix(BLUE, WHITE, near)}" opacity="{0.35 + 0.65 * near:.2f}"/>')
    return svg("".join(out), glow("g1", 2))


# ---- 9. arch-converge: a spiral of dots swirls in to form the logo, then out ----
def frame_converge(f, n, cache={}):
    if "c" not in cache:
        dots = logo_dots(4.4)
        golden = math.radians(137.508)
        cx, cy = logo_centre()
        starts = []
        for i in range(len(dots)):                         # same count, spread on a wide sunflower
            r = 250 * math.sqrt((i + 1) / len(dots))
            a = i * golden
            starts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        rnd = random.Random(7)
        order = list(range(len(dots)))
        rnd.shuffle(order)
        cache["pairs"] = [(starts[order[k]], dots[k]) for k in range(len(dots))]
        cache["c"] = (cx, cy)
    t = f / n
    if t < 0.4:   p = ease(t / 0.4)                        # in
    elif t < 0.7: p = 1.0                                  # hold
    else:         p = 1 - ease((t - 0.7) / 0.3)            # out
    cx, cy = cache["c"]
    out = []
    for (sx, sy), (ex, ey, er) in cache["pairs"]:
        # swirl: interpolate in polar coordinates around the centre, plus a spin that unwinds at p=1
        ra, aa = math.hypot(sx - cx, sy - cy), math.atan2(sy - cy, sx - cx)
        rb, ab = math.hypot(ex - cx, ey - cy), math.atan2(ey - cy, ex - cx)
        d = (ab - aa + math.pi) % (2 * math.pi) - math.pi
        a = aa + d * p + (1 - p) * 2.2
        r = ra + (rb - ra) * p
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        shimmer = 0.5 + 0.5 * math.sin(2 * math.pi * t * 3 - er / 15) if p == 1 else 0.6
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{1.3 + 1.5 * p + 0.6 * shimmer * p:.2f}" '
                   f'fill="{mix("#5d6b78", mix(BLUE, WHITE, shimmer * 0.7), p)}"/>')
    return svg("".join(out))


# ---- 10. arch-twirl: the dotted logo twists into a vortex and back -------------
def frame_twirl(f, n, cache={}):
    if "dots" not in cache:
        cache["dots"] = logo_dots(3.9)
        cache["c"] = logo_centre()
    t = f / n
    tw = math.sin(math.pi * t) ** 2                         # 0 -> 1 -> 0 over the loop
    cx, cy = cache["c"]
    out = []
    for x, y, r in cache["dots"]:
        dx, dy = x - cx, y - cy
        rr = math.hypot(dx, dy)
        a = math.atan2(dy, dx) + tw * 2.4 * (rr / 170) ** 1.3
        k = 1 - 0.12 * tw * math.sin(rr / 22)
        X, Y = cx + rr * k * math.cos(a), cy + rr * k * math.sin(a)
        w = 1 - tw * (rr / 200)
        out.append(f'<circle cx="{X:.1f}" cy="{Y:.1f}" r="{1.3 + 1.3 * (1 - tw) + 0.9 * tw * (rr / 170):.2f}" '
                   f'fill="{mix(LIGHT, BLUE, tw)}" opacity="{0.55 + 0.45 * max(w, 0):.2f}"/>')
    return svg("".join(out))


# ---- sharp-line helpers ----------------------------------------------------------
def simplify(pts, eps):
    """Douglas-Peucker on a closed polygon (logo units)."""
    def dp(seq):
        if len(seq) < 3: return seq
        (x1, y1), (x2, y2) = seq[0], seq[-1]
        L = math.hypot(x2 - x1, y2 - y1) or 1e-9
        idx, dmax = 0, 0.0
        for k in range(1, len(seq) - 1):
            x0, y0 = seq[k]
            d = abs((y2 - y1) * x0 - (x2 - x1) * y0 + x2 * y1 - y2 * x1) / L
            if d > dmax: idx, dmax = k, d
        if dmax <= eps: return [seq[0], seq[-1]]
        return dp(seq[:idx + 1])[:-1] + dp(seq[idx:])
    far = max(range(len(pts)), key=lambda k: math.dist(pts[0], pts[k]))
    a = dp(pts[:far + 1])
    b = dp(pts[far:] + [pts[0]])
    return a[:-1] + b[:-1]


def to_frame(pt, height=LOGO):
    s, tx, ty, _ = logo_transform(height)
    return pt[0] * s + tx, pt[1] * s + ty


def logo_clip(cid, tr):
    return f'<clipPath id="{cid}"><path d="{ARCH_PATH}" transform="{tr}" fill-rule="evenodd"/></clipPath>'


def clamp01(v):
    return max(0.0, min(1.0, v))


# Fades content out toward the frame edge, so lines never show the square frame.
EDGE_FADE = ('<radialGradient id="rf" cx="0.5" cy="0.5" r="0.5"><stop offset="0.6" stop-color="#fff"/>'
             '<stop offset="1" stop-color="#000"/></radialGradient>'
             f'<mask id="edge"><rect width="{SIZE}" height="{SIZE}" fill="url(#rf)"/></mask>')


# ---- 11. arch-shards: triangular shards fly in, lock, shatter -------------------
def frame_shards(f, n, cache={}):
    s, tx, ty, tr = logo_transform()
    if "tris" not in cache:
        rnd = random.Random(11)
        step = 34
        grid = {}
        for gy in range(-1, SIZE // step + 2):
            for gx in range(-1, SIZE // step + 2):
                grid[gx, gy] = (gx * step + rnd.uniform(-11, 11) + (step / 2 if gy % 2 else 0),
                                gy * step + rnd.uniform(-11, 11))
        tris = []
        for gy in range(-1, SIZE // step + 1):
            for gx in range(-1, SIZE // step + 1):
                a, b, c, d = grid[gx, gy], grid[gx + 1, gy], grid[gx, gy + 1], grid[gx + 1, gy + 1]
                for tri in ((a, b, c), (b, d, c)):
                    if any(inside(*to_logo(*p)) for p in tri) or inside(*to_logo(sum(p[0] for p in tri) / 3, sum(p[1] for p in tri) / 3)):
                        tris.append(tri)
        cache["tris"] = []
        for tri in tris:
            mx, my = sum(p[0] for p in tri) / 3, sum(p[1] for p in tri) / 3
            ang = math.atan2(my - 260, mx - 260) + rnd.uniform(-0.6, 0.6)
            cache["tris"].append((tri, mx, my, ang, rnd.uniform(160, 320), rnd.uniform(-160, 160),
                                  rnd.uniform(0, 0.12), rnd.random()))
    t = f / n
    out = []
    for tri, mx, my, ang, dist, rot, delay, shade in cache["tris"]:
        if t < 0.45:   p = ease(clamp01((t - delay) / 0.3))
        elif t < 0.72: p = 1.0
        else:          p = 1 - ease(clamp01((t - 0.72 - delay * 0.8) / 0.22))
        if p <= 0.001: continue
        dx, dy = math.cos(ang) * dist * (1 - p), math.sin(ang) * dist * (1 - p)
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in tri)
        flash = clamp01(1 - abs(t - 0.47) / 0.05) if 0.42 < t < 0.52 else 0.0
        fill = mix(mix("#0d3b57", BLUE, shade), WHITE, flash * 0.5)
        out.append(f'<g transform="translate({dx:.1f} {dy:.1f}) rotate({rot * (1 - p):.1f} {mx:.1f} {my:.1f})" opacity="{p:.2f}">'
                   f'<g clip-path="url(#c)"><polygon points="{pts}" fill="{fill}" stroke="{mix(LIGHT, WHITE, flash)}" '
                   f'stroke-width="{1 + 1.5 * flash:.2f}" stroke-linejoin="miter"/></g></g>')
    return svg("".join(out), logo_clip("c", tr))


# ---- 12. arch-tunnel: nested Arch outlines zooming outward -------------------------
def frame_tunnel(f, n):
    t = f / n
    s, tx, ty, _ = logo_transform()
    cx, cy = logo_centre()
    x0, y0, x1, y1 = BBOX
    lcx, lcy = (x0 + x1) / 2, y0 + (y1 - y0) * 0.62
    out = []
    K = 9
    for i in range(K):
        u = (i + t) / K                                    # 0 (far) .. 1 (near)
        sc = 0.08 * math.exp(u * math.log(3.4 / 0.08))
        rot = (8 if i % 2 else -8) * (1 - u)
        a = clamp01(u * 4) * clamp01((1 - u) * 3.2)
        sw = 1.2 + 1.3 * u
        out.append(f'<g transform="translate({cx:.2f} {cy:.2f}) rotate({rot:.2f}) scale({sc * s:.5f}) translate({-lcx:.2f} {-lcy:.2f})">'
                   f'<path d="{ARCH_PATH}" fill="none" stroke="{mix(BLUE, WHITE, u)}" stroke-opacity="{a:.3f}" '
                   f'stroke-width="{sw / (sc * s):.4f}" stroke-linejoin="miter"/></g>')
    return svg(f'<g mask="url(#edge)">{"".join(out)}</g>', EDGE_FADE)


# ---- 13. arch-hatch: hatch lines race inside the logo -----------------------------
def frame_hatch(f, n):
    t = f / n
    _, _, _, tr = logo_transform()
    ang = 32 if t < 0.5 else -32
    flip = clamp01(abs(t - 0.5) / 0.04)                    # brief blink at the flip
    gap = 7.0
    L = 1100
    lines_in, lines_out = [], []
    for k in range(-80, 81):
        off = k * gap
        lines_out.append(f'<line x1="{-L/2:.0f}" y1="{off:.1f}" x2="{L/2:.0f}" y2="{off:.1f}"/>')
        lines_in.append(f'<line x1="{-L/2:.0f}" y1="{off:.1f}" x2="{L/2:.0f}" y2="{off:.1f}" '
                        f'stroke-dashoffset="{(-t * 1400 * (1 if k % 2 else -1.4)) % 140:.1f}"/>')
    rot = f'translate(260 260) rotate({ang})'
    defs = (logo_clip("c", tr) +
            '<radialGradient id="rf" cx="0.5" cy="0.5" r="0.5"><stop offset="0.45" stop-color="#fff"/>'
            '<stop offset="1" stop-color="#000"/></radialGradient>'
            f'<mask id="m"><rect width="{SIZE}" height="{SIZE}" fill="url(#rf)"/>'
            f'<path d="{ARCH_PATH}" transform="{tr}" fill="#000" fill-rule="evenodd"/></mask>')
    body = (f'<g mask="url(#m)"><g transform="{rot}" stroke="#2b4152" stroke-width="1">{"".join(lines_out)}</g></g>'
            f'<g clip-path="url(#c)" opacity="{flip:.2f}"><g transform="{rot}" stroke="{LIGHT}" stroke-width="2.2" '
            f'stroke-dasharray="90 50">{"".join(lines_in)}</g></g>'
            f'<g transform="{tr}"><path d="{ARCH_PATH}" fill="none" stroke="{WHITE}" stroke-width="{1.4 / logo_transform()[0]:.3f}" '
            f'stroke-linejoin="miter"/></g>')
    return svg(body, defs)


# ---- 14. arch-blueprint: construction lines, outline, fill, retract ------------------
def frame_blueprint(f, n, cache={}):
    s, tx, ty, tr = logo_transform()
    if "segs" not in cache:
        simp = simplify(POLYS[0], 3.2)
        segs = []
        for a, b in zip(simp, simp[1:] + simp[:1]):
            A, B = to_frame(a), to_frame(b)
            if math.dist(A, B) > 34: segs.append((A, B))
        cache["segs"] = segs
        cache["verts"] = [to_frame(p) for p in simp]
    t = f / n
    fade = 1.0 if t < 0.9 else 1 - (t - 0.9) / 0.1
    guide_in = [ease(clamp01((t - 0.02 * i) / 0.22)) for i in range(len(cache["segs"]))]
    guide_out = 1 - ease(clamp01((t - 0.62) / 0.15))
    draw = ease(clamp01((t - 0.28) / 0.22))
    fill = ease(clamp01((t - 0.5) / 0.12))
    out = []
    for i, ((ax, ay), (bx, by)) in enumerate(cache["segs"]):
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy); ux, uy = dx / L, dy / L
        mx, my = (ax + bx) / 2, (ay + by) / 2
        ext = 420 * guide_in[i] * guide_out
        if ext > 1:
            out.append(f'<line x1="{mx - ux * ext:.1f}" y1="{my - uy * ext:.1f}" x2="{mx + ux * ext:.1f}" y2="{my + uy * ext:.1f}" '
                       f'stroke="{BLUE}" stroke-width="1" stroke-opacity="0.75"/>')
    for x, y in cache["verts"]:
        k = guide_in[0] * guide_out * 7
        if k > 0.5:
            out.append(f'<path d="M{x - k:.1f} {y:.1f}H{x + k:.1f}M{x:.1f} {y - k:.1f}V{y + k:.1f}" stroke="{WHITE}" stroke-width="1"/>')
    Lp = PATH_LEN
    out.append(f'<g transform="{tr}"><path d="{ARCH_PATH}" fill="{BLUE}" fill-opacity="{fill * 0.9:.3f}" fill-rule="evenodd"/>'
               f'<path d="{ARCH_PATH}" fill="none" stroke="{WHITE}" stroke-width="{1.6 / s:.3f}" stroke-linejoin="miter" '
               f'stroke-dasharray="{Lp:.1f} {Lp:.1f}" stroke-dashoffset="{Lp * (1 - draw):.1f}"/></g>')
    return svg(f'<g opacity="{fade:.3f}" mask="url(#edge)">{"".join(out)}</g>', EDGE_FADE)


# ---- 15. arch-slice: horizontal bands jolt sideways in glitch bursts --------------
def frame_slice(f, n):
    s, tx, ty, tr = logo_transform()
    t = f / n
    top, bot = ty + BBOX[1] * s, ty + BBOX[3] * s
    bands = 13
    bh = (bot - top) / bands
    # bursts: 0.10-0.30 and 0.62-0.76; offsets hold for 3 frames ("snaps")
    burst = 0.10 < t < 0.30 or 0.62 < t < 0.76
    rnd = random.Random(f // 3 * 977)
    defs, body = [], []
    for b in range(bands):
        y = top + b * bh
        dx = rnd.choice([0, 0, rnd.uniform(-60, 60), rnd.uniform(-22, 22)]) if burst else 0.0
        split = (rnd.uniform(4, 10) if burst and dx else 0.0)
        defs.append(f'<clipPath id="b{b}"><rect x="-200" y="{y:.2f}" width="{SIZE + 400}" height="{bh + 0.6:.2f}"/></clipPath>')
        g = f'<g clip-path="url(#b{b})"><g transform="translate({dx:.1f} 0)">'
        if split:
            g += (f'<g transform="translate({-split:.1f} 0) {tr}"><path d="{ARCH_PATH}" fill="#ff2b55" fill-opacity="0.75" fill-rule="evenodd"/></g>'
                  f'<g transform="translate({split:.1f} 0) {tr}"><path d="{ARCH_PATH}" fill="#19f0ff" fill-opacity="0.75" fill-rule="evenodd"/></g>')
        g += f'<g transform="{tr}"><path d="{ARCH_PATH}" fill="{WHITE if split else BLUE}" fill-rule="evenodd"/></g></g></g>'
        body.append(g)
        if burst and abs(dx) > 15:                          # hard line shooting out of the band edge
            x0 = 260 + dx
            body.append(f'<line x1="{0 if dx < 0 else x0:.1f}" y1="{y:.1f}" x2="{x0 if dx < 0 else SIZE:.1f}" y2="{y:.1f}" '
                        f'stroke="{WHITE}" stroke-width="1.2" stroke-opacity="0.8"/>')
    if not burst:                                           # clean state: thin sharp outline offset
        body.append(f'<g transform="translate(6 6) {tr}"><path d="{ARCH_PATH}" fill="none" stroke="{LIGHT}" '
                    f'stroke-width="{1 / s:.3f}" stroke-opacity="0.6" stroke-linejoin="miter"/></g>')
    return svg("".join(body), "".join(defs))


# name: (frame function, frame count, plymouth refreshes per frame; 50 Hz refresh)
THEMES = {
    "arch-splash": (frame_splash, 72, 2, "Arch logo made of a sunflower spiral of dots, rippling outward"),
    "arch-pulse":  (frame_pulse,  80, 2, "Breathing, glowing Arch logo inside a ring with a spinning comet"),
    "arch-orbit":  (frame_orbit,  96, 2, "Arch logo with three tilted orbits and dots passing around it"),
    "arch-scan":   (frame_scan,   90, 2, "Arch logo in scanlines, revealed by a sweeping, glitching scan bar"),
    "arch-draw":   (frame_draw,  100, 2, "Arch logo outline traces itself, fills with blue and catches a shine"),
    "arch-vortex":   (frame_vortex,   96, 2, "Beaded strings swirl around a dotted Arch logo (after lone)"),
    "arch-bloom":    (frame_bloom,    80, 2, "A breathing sunflower spiral; dots light up inside the Arch logo (after splash)"),
    "arch-lattice":  (frame_lattice, 100, 2, "The Arch logo as a rotating 3D wireframe of beads (after lone)"),
    "arch-converge": (frame_converge,110, 2, "A spiral of dots swirls in to form the Arch logo, then out again"),
    "arch-twirl":    (frame_twirl,    90, 2, "The dotted Arch logo twists into a vortex and back"),
    "arch-shards":    (frame_shards,   110, 2, "Triangular shards fly in, lock into the Arch logo, then shatter"),
    "arch-tunnel":    (frame_tunnel,    75, 2, "A tunnel of sharp nested Arch outlines zooming outward"),
    "arch-hatch":     (frame_hatch,    100, 2, "Hatch lines race inside the Arch logo, still and faint outside"),
    "arch-blueprint": (frame_blueprint,110, 2, "Construction lines extend from the logo's edges, then it is drawn and filled"),
    "arch-slice":     (frame_slice,     90, 2, "The Arch logo cut into bands that jolt sideways in RGB-split glitches"),
}

SCRIPT = r"""// {name}: generated by qyksys make-arch-plymouth-themes.py
Window.SetBackgroundTopColor(0, 0, 0);
Window.SetBackgroundBottomColor(0, 0, 0);

frames = {count};
for (i = 0; i < frames; i++)
  frame_image[i] = Image("progress-" + i + ".png");
logo = Sprite();
cx = Window.GetX() + Window.GetWidth(0) / 2;
cy = Window.GetY() + Window.GetHeight(0) / 2;
logo.SetX(cx - frame_image[0].GetWidth() / 2);
logo.SetY(cy - frame_image[0].GetHeight() / 2);
below = cy + frame_image[0].GetHeight() / 2 + 10;

progress = 0;
fun refresh_callback() {{
  logo.SetImage(frame_image[Math.Int(progress / {div}) % frames]);
  progress++;
}}
Plymouth.SetRefreshFunction(refresh_callback);

label = Sprite();
dots = Sprite();
message = Sprite();

fun center_x(img) {{ return cx - img.GetWidth() / 2; }}

fun display_password_callback(prompt, count) {{
  label_img = Image.Text("Enter passphrase to unlock", 0.70, 0.82, 0.90, 1, "Sans 14");
  label.SetImage(label_img);
  label.SetPosition(center_x(label_img), below, 10);
  label.SetOpacity(1);
  text = "_";
  if (count > 0) {{
    text = "";
    i = 0;
    while (i < count) {{ text = text + "*"; i = i + 1; }}
  }}
  dots_img = Image.Text(text, 0.49, 0.78, 0.94, 1, "Sans 20");
  dots.SetImage(dots_img);
  dots.SetPosition(center_x(dots_img), below + 36, 10);
  dots.SetOpacity(1);
}}
Plymouth.SetDisplayPasswordFunction(display_password_callback);

fun display_normal_callback() {{
  label.SetOpacity(0);
  dots.SetOpacity(0);
}}
Plymouth.SetDisplayNormalFunction(display_normal_callback);

fun display_message_callback(text) {{
  message_img = Image.Text(text, 0.70, 0.82, 0.90, 1, "Sans 12");
  message.SetImage(message_img);
  message.SetPosition(center_x(message_img), Window.GetY() + Window.GetHeight() - 60, 10);
  message.SetOpacity(1);
}}
Plymouth.SetDisplayMessageFunction(display_message_callback);
fun hide_message_callback(text) {{ message.SetOpacity(0); }}
Plymouth.SetHideMessageFunction(hide_message_callback);
"""

PLYMOUTH = """[Plymouth Theme]
Name={name}
Description={desc}
Comment=Generated by qyksys make-arch-plymouth-themes.py
ModuleName=script

[script]
ImageDir=/usr/share/plymouth/themes/{name}
ScriptFile=/usr/share/plymouth/themes/{name}/{name}.script
Font=Sans 14
"""


def render(out_dir, name):
    fn, count, div, desc = THEMES[name]
    d = os.path.join(out_dir, name)
    os.makedirs(d, exist_ok=True)

    def one(f):
        png = os.path.join(d, f"progress-{f}.png")
        subprocess.run(["rsvg-convert", "-o", png], input=fn(f, count).encode(), check=True)

    fn(0, count)                                           # build cached geometry once, before threading
    with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        list(ex.map(one, range(count)))
    with open(os.path.join(d, f"{name}.script"), "w") as fh:
        fh.write(SCRIPT.format(name=name, count=count, div=div))
    with open(os.path.join(d, f"{name}.plymouth"), "w") as fh:
        fh.write(PLYMOUTH.format(name=name, desc=desc))
    print(f"{name}: {count} frames")


def load_theme_modules():
    """Add the themes defined in plymouth-themes/*.py next to this script."""
    import importlib.util
    import pathlib
    d = pathlib.Path(__file__).resolve().parent / "plymouth-themes"
    for path in sorted(d.glob("*.py")) if d.is_dir() else []:
        if path.name == "run.py" or path.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location("qyk_" + path.stem, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        THEMES.update(getattr(mod, "THEMES", {}))


def main():
    load_theme_modules()
    if sys.argv[1:] == ["--list"]:
        print("\n".join(THEMES))
        return
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    names = sys.argv[2:] or list(THEMES)
    for n in names:
        if n not in THEMES:
            sys.exit(f"unknown theme {n}; choose from {', '.join(THEMES)}")
        render(sys.argv[1], n)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""3D vector / wireframe Plymouth themes: the Arch mark as real geometry.

Own perspective camera, back-face culling and painter's ordering (so lines are
properly hidden), and depth-cued line weight / brightness.

    arch-w-monolith  the mark extruded into a slab standing on a grid floor; the camera orbits it
    arch-w-strata    the mark cut into horizontal plates that twist into a helix and lock back
"""
import importlib.util
import math
import pathlib

_p = pathlib.Path(__file__).resolve().parent.parent / "make-arch-plymouth-themes.py"
_s = importlib.util.spec_from_file_location("base", _p)
base = importlib.util.module_from_spec(_s)
_s.loader.exec_module(base)

S = 640
C = S / 2
BLUE, WHITE = base.BLUE, "#ffffff"
mix, clamp01 = base.mix, base.clamp01
TAU = math.tau


# ---- maths ----------------------------------------------------------------------
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    l = math.sqrt(dot(a, a)) or 1e-9
    return (a[0] / l, a[1] / l, a[2] / l)


def smoother(t):
    t = clamp01(t)
    return t * t * t * (t * (t * 6 - 15) + 10)


class Cam:
    def __init__(self, pos, target, focal, cy=C):
        self.pos, self.f, self.cy = pos, focal, cy
        self.fw = norm(sub(target, pos))
        self.rt = norm(cross(self.fw, (0, 1, 0)))
        self.up = cross(self.rt, self.fw)

    def view(self, p):
        d = sub(p, self.pos)
        return dot(d, self.rt), dot(d, self.up), dot(d, self.fw)

    def proj(self, p):
        x, y, z = self.view(p)
        z = max(z, 1e-3)
        return C + self.f * x / z, self.cy - self.f * y / z, z

    def seg(self, a, b, near=0.25):
        """Project a segment, clipped to the near plane. None if wholly behind."""
        a, b = self.view(a), self.view(b)
        if a[2] < near and b[2] < near: return None
        if a[2] < near or b[2] < near:
            t = (near - a[2]) / (b[2] - a[2])
            m = tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
            if a[2] < near: a = m
            else: b = m
        return ((C + self.f * a[0] / a[2], self.cy - self.f * a[1] / a[2], a[2]),
                (C + self.f * b[0] / b[2], self.cy - self.f * b[1] / b[2], b[2]))


def tone(v):
    """0..1 -> black .. deep blue .. Arch blue .. white: one ramp for every line."""
    v = clamp01(v)
    if v < 0.5: return mix("#000000", BLUE, v / 0.5)
    return mix(BLUE, WHITE, (v - 0.5) / 0.5)


def line(a, b, w, col):
    return (f'<path d="M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="{col}" stroke-width="{w:.2f}"/>')


def poly(pts, fill, stroke=None, w=0):
    d = "M" + "L".join(f"{p[0]:.1f} {p[1]:.1f}" for p in pts) + "Z"
    if stroke:
        return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w:.2f}"/>'
    return f'<path d="{d}" fill="{fill}"/>'


def page(body, r0=0.80):
    """Black square; content is masked to a soft-edged circle so no frame edge can show."""
    defs = (f'<radialGradient id="rf" cx="0.5" cy="0.5" r="0.5"><stop offset="{r0}" stop-color="#fff"/>'
            '<stop offset="0.985" stop-color="#000"/></radialGradient>'
            f'<mask id="edge"><rect width="{S}" height="{S}" fill="url(#rf)"/></mask>'
            '<radialGradient id="rg" cx="0.5" cy="0.5" r="0.5"><stop offset="0.5" stop-color="#fff"/>'
            '<stop offset="0.9" stop-color="#000"/></radialGradient>'
            '<radialGradient id="rh" cx="0.5" cy="0.5" r="0.5"><stop offset="0.55" stop-color="#fff"/>'
            '<stop offset="0.94" stop-color="#000"/></radialGradient>'
            f'<mask id="floor"><rect width="{S}" height="{S}" fill="url(#rh)"/></mask>'
            f'<mask id="soft"><rect width="{S}" height="{S}" fill="url(#rg)"/></mask>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}">'
            f'<defs>{defs}</defs><rect width="{S}" height="{S}" fill="#000"/>'
            f'<g mask="url(#edge)" fill="none" stroke-linecap="round" stroke-linejoin="round">{body}</g></svg>')


# ---- the mark as geometry (2 units tall, x centred, y up from 0) -------------------
X0, Y0, X1, Y1 = base.BBOX
SC = 2.0 / (Y1 - Y0)


def to_world(p):
    return ((p[0] - (X0 + X1) / 2) * SC, (Y1 - p[1]) * SC)


def spans(y, pts):
    """x-intervals where the horizontal line at height y is inside polygon pts."""
    xs = []
    n = len(pts)
    for k in range(n):
        (x1, y1), (x2, y2) = pts[k], pts[(k + 1) % n]
        if (y1 > y) != (y2 > y):
            xs.append(x1 + (x2 - x1) * (y - y1) / (y2 - y1))
    xs.sort()
    return list(zip(xs[0::2], xs[1::2]))


FULL = [to_world(p) for p in base.POLYS[0]]


def outline(eps):
    pts = [to_world(p) for p in base.simplify(base.POLYS[0], eps)]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    return pts if area > 0 else pts[::-1]           # counter-clockwise, so (dy, -dx) points outward


# ---- 1. arch-w-monolith ----------------------------------------------------------
MONO = {}


def mono_setup():
    pts = outline(0.55)
    n = len(pts)
    nrm, crease = [], []
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        l = math.dist(a, b) or 1e-9
        nrm.append(((b[1] - a[1]) / l, -(b[0] - a[0]) / l))
    for k in range(n):                                # sharp corner at vertex k?
        p, q = nrm[k - 1], nrm[k]
        crease.append(p[0] * q[0] + p[1] * q[1] < math.cos(math.radians(24)))
    hatch = []
    k = 1
    while k * 0.125 < 2.0:
        y = k * 0.125
        hatch += [((a, y), (b, y)) for a, b in spans(y, FULL) if b - a > 0.02]
        k += 1
    MONO.update(pts=pts, n=n, nrm=nrm, crease=crease, hatch=hatch)


def mono_solid(cam, my, zn, zf, dim=1.0):
    """Extruded mark, hidden lines removed. my=-1 draws its mirror image below the floor."""
    pts, n, nrm, crease = MONO["pts"], MONO["n"], MONO["nrm"], MONO["crease"]
    D = 0.27                                           # half depth
    out = []
    light = norm((-0.45, 0.55, 0.7))

    def P(p, z): return cam.proj((p[0], p[1] * my, z))

    def cue(z): return clamp01((zf - z) / (zf - zn))

    def edge(a, b, weight, bright):
        z = (a[2] + b[2]) / 2
        c = cue(z)
        out.append(line(a, b, weight * (0.55 + 0.75 * c) * cam.ref / z, tone(dim * bright * (0.34 + 0.66 * c))))

    vis = []
    for k in range(n):
        a = pts[k]
        d = sub(cam.pos, (a[0], a[1] * my, 0))
        vis.append(nrm[k][0] * d[0] + nrm[k][1] * my * d[1] > 0)
    walls = []
    for k in range(n):
        if not vis[k]: continue
        a, b = pts[k], pts[(k + 1) % n]
        mid = cam.view(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 * my, 0))
        walls.append((mid[2], k))
    walls.sort(reverse=True)
    for _, k in walls:
        j = (k + 1) % n
        a, b = pts[k], pts[j]
        af, bf, ab, bb = P(a, D), P(b, D), P(a, -D), P(b, -D)
        lam = clamp01(nrm[k][0] * light[0] + nrm[k][1] * my * light[1]) * 0.8 + 0.2
        out.append(poly((af, bf, bb, ab), mix("#01060a", "#0b3a57", lam * dim), mix("#01060a", "#0b3a57", lam * dim), 0.6))
        lo, hi = sorted((a[1], b[1]))                  # the face's contour lines carry on round the wall
        if hi - lo > 1e-6:
            for q in range(int(math.ceil(lo / 0.125 - 1e-9)), int(math.floor(hi / 0.125 + 1e-9)) + 1):
                y = q * 0.125
                if not 0 < y < 2 or not lo <= y <= hi: continue
                x = a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])
                pa, pb = P((x, y), D), P((x, y), -D)
                c = cue((pa[2] + pb[2]) / 2)
                out.append(line(pa, pb, (0.6 + 0.6 * c) * cam.ref / pa[2], tone(dim * (0.16 + 0.3 * c) * (0.5 + 0.5 * lam))))
        edge(af, bf, 2.3, 1.0)
        edge(ab, bb, 2.3, 1.0)
        if crease[k] or not vis[k - 1]: edge(af, ab, 1.9, 0.92)
        if crease[j] or not vis[j]: edge(bf, bb, 1.9, 0.92)
    camz = cam.pos[2]
    if abs(camz) > D:                                  # the cap facing the camera hides nothing but itself
        z = D if camz > 0 else -D
        face = [P(p, z) for p in pts]
        lam = clamp01(abs(light[2]) * (1.0 if camz > 0 else 0.5))
        out.append(poly(face, mix("#02101a", "#0d4466", lam * dim)))
        for a, b in MONO["hatch"]:
            pa, pb = P(a, z), P(b, z)
            c = cue((pa[2] + pb[2]) / 2)
            out.append(line(pa, pb, 1.0 * (0.6 + 0.6 * c) * cam.ref / pa[2], tone(dim * (0.22 + 0.36 * c))))
        for k in range(n):
            edge(face[k], face[(k + 1) % n], 3.0, 1.12)
    return "".join(out)


def frame_monolith(f, n):
    if not MONO: mono_setup()
    t = f / n
    s = (1 - math.cos(TAU * t)) / 2                    # 0 face-on .. 1 behind
    az = TAU * (t - 0.82 * math.sin(TAU * t) / TAU)    # full orbit, lingering face-on
    el = math.radians(5.5 + 23 * math.sin(math.pi * t) ** 2 + 6 * math.sin(TAU * t) * s)
    r = 4.55 - 0.75 * s
    tgt = (0, 0.93 + 0.05 * s, 0)
    pos = (tgt[0] + r * math.cos(el) * math.sin(az), tgt[1] + r * math.sin(el), tgt[2] + r * math.cos(el) * math.cos(az))
    cam = Cam(pos, tgt, 690, cy=C - 6)
    cam.ref = r
    zn, zf = r - 1.25, r + 1.25

    # floor: a square grid that dissolves with distance from the monolith
    G, R = 0.5, 6.5
    grid = []
    m = int(R / G)
    for i in range(-m, m + 1):
        for j in range(-m, m):
            for a, b in (((i * G, 0, j * G), (i * G, 0, (j + 1) * G)), ((j * G, 0, i * G), ((j + 1) * G, 0, i * G))):
                mx, mz = (a[0] + b[0]) / 2, (a[2] + b[2]) / 2
                fade = clamp01(1 - math.hypot(mx, mz) / R) ** 1.25
                if fade < 0.02: continue
                sg = cam.seg(a, b)
                if not sg: continue
                z = (sg[0][2] + sg[1][2]) / 2
                near = clamp01((r + 3.0 - z) / 5.0)
                major = (i % 4 == 0)
                grid.append(line(sg[0], sg[1], (1.7 if major else 0.95) * (0.5 + 0.8 * near) * r / z,
                                 tone(fade * (0.62 if major else 0.38) * (0.45 + 0.55 * near))))
    refl = f'<g opacity="0.34" mask="url(#soft)">{mono_solid(cam, -1, zn, zf, 0.8)}</g>'
    return page(refl + f'<g mask="url(#floor)">{"".join(grid)}</g>' + mono_solid(cam, 1, zn, zf))


# ---- 2. arch-w-strata -------------------------------------------------------------
STRATA = {}


def strata_setup():
    N = 25
    H = 2.0 / N
    bands = []
    for i in range(N):                                 # i = 0 at the apex
        yt, yb = 2.0 - i * H, 2.0 - (i + 1) * H
        mid = spans((yt + yb) / 2, FULL)
        rows = []
        for q in (0.0, 0.25, 0.5, 0.75, 1.0):          # cross-sections through the band, top to bottom
            y = yt + (yb - yt) * q
            sp = spans(min(max(y, 0.004), 1.996), FULL)
            if len(sp) != len(mid): sp = None
            rows.append(sp)
        for q in range(5):
            if rows[q] is None: rows[q] = mid
        bands.append((yt, yb, [[rows[q][j] for q in range(5)] for j in range(len(mid))]))
    STRATA.update(bands=bands, N=N)


def frame_strata(f, n):
    if not STRATA: strata_setup()
    t = f / n
    N = STRATA["N"]
    # camera: face-on and level at the lock, swinging up and round while the stack twists
    w = math.sin(math.pi * t) ** 2
    el = math.radians(7 + 17 * w)
    az = 0.5 * math.sin(TAU * t) * w
    r = 5.0 - 0.5 * w
    tgt = (0, 1.0 - 0.10 * w, 0)
    pos = (r * math.cos(el) * math.sin(az), tgt[1] + r * math.sin(el), r * math.cos(el) * math.cos(az))
    cam = Cam(pos, tgt, 740, cy=C)
    zn, zf = r - 1.0, r + 1.0
    light = norm((-0.35, 0.8, 0.5))
    gap = 0.5 * smoother((t - 0.03) / 0.10) * (1 - smoother((t - 0.84) / 0.12))   # plates part, then close
    DZ = 0.21

    items = []
    for i, (yt, yb, cols) in enumerate(STRATA["bands"]):
        u = i / (N - 1)
        ang = TAU * smoother((t - 0.11 - 0.22 * u) / 0.54)
        ca, sa = math.cos(ang), math.sin(ang)
        ym = (yt + yb) / 2
        lo, hi = 0.5 - 0.5 * (1 - gap), 0.5 + 0.5 * (1 - gap)   # kept part of the band's height

        def R(x, y, z): return (x * ca + z * sa, y, -x * sa + z * ca)

        for col in cols:
            def at(q):
                k = min(int(q * 4), 3)
                fr = q * 4 - k
                return (col[k][0] + (col[k + 1][0] - col[k][0]) * fr, col[k][1] + (col[k + 1][1] - col[k][1]) * fr)
            (xl0, xr0), (xl1, xr1) = at(lo), at(hi)
            y0, y1 = yt + (yb - yt) * lo, yt + (yb - yt) * hi
            v = [R(xl0, y0, DZ), R(xr0, y0, DZ), R(xr1, y1, DZ), R(xl1, y1, DZ),
                 R(xl0, y0, -DZ), R(xr0, y0, -DZ), R(xr1, y1, -DZ), R(xl1, y1, -DZ)]
            cen = tuple(sum(p[k] for p in v) / 8 for k in range(3))
            faces = [((0, 1, 2, 3), "front"), ((5, 4, 7, 6), "back"), ((4, 5, 1, 0), "top"),
                     ((3, 2, 6, 7), "bot"), ((4, 0, 3, 7), "side"), ((1, 5, 6, 2), "side")]
            body = []
            for idx, kind in faces:
                q = [v[k] for k in idx]
                fc = tuple(sum(p[k] for p in q) / 4 for k in range(3))
                nm = cross(sub(q[1], q[0]), sub(q[3], q[0]))
                if dot(nm, nm) < 1e-12: nm = cross(sub(q[2], q[1]), sub(q[3], q[1]))
                nm = norm(nm)
                if dot(nm, sub(fc, cen)) < 0: nm = (-nm[0], -nm[1], -nm[2])
                if dot(nm, sub(cam.pos, fc)) <= 0: continue
                pp = [cam.proj(p) for p in q]
                z = sum(p[2] for p in pp) / 4
                c = clamp01((zf - z) / (zf - zn))
                lam = clamp01(dot(nm, light))
                facing = clamp01(dot(nm, norm(sub(cam.pos, fc))))
                if kind == "front":
                    fill = mix("#062c42", BLUE, clamp01(0.15 + 0.7 * facing ** 1.5) * (0.3 + 0.7 * c))
                    stroke = tone(0.42 + 0.58 * c)
                elif kind == "top":
                    fill = mix("#020b12", "#0e4a6e", (0.35 + 0.65 * lam) * (0.4 + 0.6 * c))
                    stroke = tone(0.3 + 0.6 * c)
                else:
                    fill = mix("#010508", "#072536", (0.3 + 0.7 * lam) * (0.4 + 0.6 * c))
                    stroke = tone(0.16 + 0.5 * c)
                body.append(poly(pp, fill, stroke, (0.6 + 1.5 * c) * r / z))
            if body:
                items.append((abs(ym - cam.pos[1]), cam.view(cen)[2], "".join(body)))
    # plates on the far side of the eye-level plane first; within a level, far before near
    items.sort(key=lambda it: (-round(it[0], 4), -it[1]))
    return page("".join(it[2] for it in items))


THEMES = {
    "arch-w-monolith": (frame_monolith, 120, 2, "Arch monolith on a grid floor, orbited by the camera"),
    "arch-w-strata": (frame_strata, 120, 2, "Arch mark cut into plates that twist into a helix and lock"),
}

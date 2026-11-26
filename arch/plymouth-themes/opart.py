#!/usr/bin/env python3
"""Op-art / generative-line Plymouth themes built on the Arch logo.

    arch-o-relief   stacked waveform lines (Unknown Pleasures); the logo is a raised, restless plateau
    arch-o-contour  topographic map: contour lines of the logo's distance field flowing outward over drifting terrain

Render + review:  python3 run.py opart.py OUT_DIR
"""
import importlib.util
import math
import pathlib
import random

_p = pathlib.Path(__file__).resolve().parent.parent / "make-arch-plymouth-themes.py"
_s = importlib.util.spec_from_file_location("base", _p)
base = importlib.util.module_from_spec(_s)
_s.loader.exec_module(base)

S = 640                      # frame size
BLUE, WHITE = "#1793d1", "#f4f9fc"
TAU = 2 * math.pi


def svg(body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}">'
            f'<defs>{defs}</defs><rect width="{S}" height="{S}" fill="#000"/>{body}</svg>')


def smooth(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


# ---- signed distance field of the logo, on a pixel grid ------------------------------
class Field:
    """Signed distance (px, negative inside) to the logo outline, sampled every `g` px."""

    def __init__(self, height, cx, cy, g):
        s, tx, ty, self.tr = base.logo_transform(height, cx, cy)
        self.s, self.g = s, g
        self.n = int(S / g) + 1
        segs = []
        for poly in base.POLYS:
            p = [(x * s + tx, y * s + ty) for x, y in base.simplify(poly, 0.12)]
            segs += list(zip(p, p[1:] + p[:1]))
        pre = [(x1, y1, x2 - x1, y2 - y1, (x2 - x1) ** 2 + (y2 - y1) ** 2 or 1e-9) for (x1, y1), (x2, y2) in segs]
        self.d = []
        for j in range(self.n):
            y = j * g
            row = []
            for i in range(self.n):
                x = i * g
                best = 1e18
                c = False
                for x1, y1, dx, dy, ll in pre:
                    u = ((x - x1) * dx + (y - y1) * dy) / ll
                    u = 0.0 if u < 0 else 1.0 if u > 1 else u
                    ex, ey = x - x1 - u * dx, y - y1 - u * dy
                    q = ex * ex + ey * ey
                    if q < best: best = q
                    if (y1 > y) != (y1 + dy > y) and x < dx * (y - y1) / dy + x1:
                        c = not c
                row.append(-math.sqrt(best) if c else math.sqrt(best))
            self.d.append(row)

    def at(self, x, y):
        g, n = self.g, self.n
        fx, fy = x / g, y / g
        i, j = int(fx), int(fy)
        if i < 0 or j < 0 or i >= n - 1 or j >= n - 1:
            return 999.0
        u, v = fx - i, fy - j
        r0, r1 = self.d[j], self.d[j + 1]
        return (r0[i] * (1 - u) + r0[i + 1] * u) * (1 - v) + (r1[i] * (1 - u) + r1[i + 1] * u) * v


# ---- 1. arch-o-relief ------------------------------------------------------------------
def frame_relief(f, n, cache={}):
    if not cache:
        rnd = random.Random(7)
        cache["F"] = Field(300, S / 2, S / 2 + 18, 4)
        cache["rows"] = [[(rnd.uniform(0.035, 0.16), rnd.choice((-2, -1, 1, 2)), rnd.uniform(0, TAU),
                           rnd.uniform(0.4, 1.0)) for _ in range(5)] for _ in range(120)]
    F, rows = cache["F"], cache["rows"]
    t = f / n
    sp, y0, x0, x1, dx = 5.6, 62.4, 60, 580, 2
    out = []
    for k in range(int((S - 2 * y0) / sp) + 1):
        y = y0 + k * sp
        terms = rows[k]
        swell = 1 + 0.30 * math.sin(TAU * (t - y / 520))
        pts, hi = [], []
        for x in range(x0, x1 + 1, dx):
            d = F.at(x, y)
            p = smooth(-d / 9 + 0.15)
            nz = sum(a * math.sin(w * x + m * TAU * t + ph) for w, m, ph, a in terms)   # -~3.5 .. 3.5
            spike = max(0.0, nz) ** 1.6
            h = p * (17 * swell + 3.6 * spike + 1.6 * nz) + (1 - p) * 0.8 * nz
            pts.append((x, y - h))
            hi.append(p > 0.5)
        d_all = "M" + " ".join(f"{x} {yy:.1f}" for x, yy in pts)
        out.append(f'<path d="{d_all} L{x1} {y + 40:.1f} L{x0} {y + 40:.1f}Z" fill="#000"/>'
                   f'<path d="{d_all}" fill="none" stroke="{BLUE}" stroke-width="0.9" stroke-opacity="0.62"/>')
        run = []
        for q, (pt, on) in enumerate(zip(pts, hi)):
            if on or (q and hi[q - 1]) or (q + 1 < len(hi) and hi[q + 1]):
                run.append(pt)
            elif run:
                out.append('<path d="M' + " ".join(f"{x} {yy:.1f}" for x, yy in run) +
                           f'" fill="none" stroke="{WHITE}" stroke-width="1.7"/>')
                run = []
    defs = ('<radialGradient id="rf" cx="0.5" cy="0.5" r="0.5"><stop offset="0.46" stop-color="#fff"/>'
            '<stop offset="0.79" stop-color="#000"/></radialGradient>'
            f'<mask id="edge"><rect width="{S}" height="{S}" fill="url(#rf)"/></mask>')
    return svg(f'<g mask="url(#edge)" stroke-linejoin="round" stroke-linecap="round">{"".join(out)}</g>', defs)


# ---- 2. arch-o-contour -----------------------------------------------------------------
def contours(vals, n, g, lo_level, hi_level):
    """Marching squares for all integer levels in [lo_level, hi_level]. Returns {level: [polyline, ...]}."""
    pts, adj = {}, {}

    def cross(L, key, xa, ya, va, xb, yb, vb):
        k = (L, key)
        if k not in pts:
            u = (L - va) / (vb - va)
            pts[k] = (xa + (xb - xa) * u, ya + (yb - ya) * u)
        return k

    for j in range(n - 1):
        r0, r1 = vals[j], vals[j + 1]
        ya, yb = j * g, (j + 1) * g
        for i in range(n - 1):
            a, b, c, d = r0[i], r0[i + 1], r1[i + 1], r1[i]
            lo = min(a, b, c, d)
            hi = max(a, b, c, d)
            L = math.ceil(lo)
            if L >= hi or L > hi_level or hi < lo_level:
                continue
            xa, xb = i * g, (i + 1) * g
            while L < hi:
                if lo_level <= L <= hi_level:
                    A, B, C, D = a >= L, b >= L, c >= L, d >= L
                    e = []
                    if A != B: e.append(cross(L, (0, i, j), xa, ya, a, xb, ya, b))
                    if B != C: e.append(cross(L, (1, i + 1, j), xb, ya, b, xb, yb, c))
                    if C != D: e.append(cross(L, (0, i, j + 1), xb, yb, c, xa, yb, d))
                    if D != A: e.append(cross(L, (1, i, j), xa, yb, d, xa, ya, a))
                    if len(e) == 4 and A != ((a + b + c + d) / 4 >= L):
                        e = e[1:] + e[:1]
                    for q in range(0, len(e) - 1, 2):
                        adj.setdefault(e[q], []).append(e[q + 1])
                        adj.setdefault(e[q + 1], []).append(e[q])
                L += 1
    res, seen = {}, set()
    for start in sorted(adj, key=lambda k: len(adj[k])):      # open ends first
        if start in seen:
            continue
        chain, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [q for q in adj[cur] if q != prev and q not in seen]
            if not nxt:
                closed = len(adj[cur]) == 2 and start in adj[cur] and len(chain) > 2
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            chain.append(cur)
        res.setdefault(start[0], []).append(([pts[k] for k in chain], closed))
    return res


def frame_contour(f, n, cache={}):
    G = 3
    if not cache:
        rnd = random.Random(3)
        F = cache["F"] = Field(292, S / 2, S / 2 + 4, G)
        waves = [(rnd.uniform(0.007, 0.015), rnd.uniform(0, TAU), rnd.uniform(0, TAU), rnd.uniform(0.5, 1))
                 for _ in range(7)]
        n1, n2, env = [], [], []
        for j in range(F.n):
            a, b, e = [], [], []
            for i in range(F.n):
                x, y = i * G, j * G
                va = vb = 0.0
                for w, th, ph, amp in waves:
                    arg = w * (x * math.cos(th) + y * math.sin(th)) + ph
                    va += amp * math.sin(arg)
                    vb += amp * math.cos(arg)
                a.append(va); b.append(vb)
                e.append(smooth((F.d[j][i] - 4) / 120) * 20)
            n1.append(a); n2.append(b); env.append(e)
        cache.update(n1=n1, n2=n2, env=env)
    F, n1, n2, env = cache["F"], cache["n1"], cache["n2"], cache["env"]
    t = f / n
    ct, st = math.cos(TAU * t), math.sin(TAU * t)
    FLOW = 3
    phase = FLOW * t

    def height(d):              # remap distance -> level number (dense inside, opening up outside)
        return d / 4.2 if d < 0 else 7.5 * math.log1p(d / 50)

    vals = [[height(d + e * (a * ct + b * st)) - phase for d, e, a, b in zip(dr, er, ar, br)]
            for dr, er, ar, br in zip(F.d, env, n1, n2)]
    pulses = [(((t + o) % 1) * 15, smooth(((t + o) % 1) / 0.08) * (1 - (t + o) % 1) ** 1.4) for o in (0.0, 0.5)]
    cons = contours(vals, F.n, G, -14, 30)
    out = []
    for L in sorted(cons):
        h = L + phase
        if h < 0:
            col, w, op = WHITE, 1.5, smooth((h + 12) / 3)
        else:
            near = math.exp(-h / 2.2)
            pulse = max(math.exp(-((h - pp) / 1.3) ** 2) * pa for pp, pa in pulses)
            col = base.mix(BLUE, WHITE, pulse)
            w = 0.9 + 1.3 * near + 1.5 * pulse
            op = 1.0
        d = ""
        for chain, closed in cons[L]:
            if len(chain) < 3:
                continue
            d += "M" + " ".join(f"{x:.1f} {y:.1f}" for x, y in chain) + ("Z" if closed else "")
        if d:
            out.append(f'<path d="{d}" stroke="{col}" stroke-width="{w:.2f}" stroke-opacity="{op:.2f}"/>')
    lw = 2.2 / F.s
    defs = ('<radialGradient id="rf" cx="0.5" cy="0.5" r="0.5"><stop offset="0.62" stop-color="#fff"/>'
            '<stop offset="0.97" stop-color="#000"/></radialGradient>'
            f'<mask id="edge"><rect width="{S}" height="{S}" fill="url(#rf)"/></mask>')
    body = (f'<g mask="url(#edge)" fill="none" stroke-linejoin="round">{"".join(out)}</g>'
            f'<path d="{base.ARCH_PATH}" transform="{F.tr}" fill="none" stroke="{WHITE}" stroke-width="{lw:.3f}" '
            f'stroke-linejoin="miter"/>')
    return svg(body, defs)


THEMES = {
    "arch-o-relief": (frame_relief, 100, 2, "Stacked waveform lines; the Arch logo is a restless raised plateau"),
    "arch-o-contour": (frame_contour, 120, 2, "Topographic contour lines flowing out of the Arch logo"),
}

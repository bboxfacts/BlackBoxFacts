"""
Rendering engine + worked example, for one Black Box Facts video.

HOW TO USE THIS TEMPLATE:
1. Run align_template.py first (see that file) to produce words.json for
   YOUR script. This file reads that words.json.
2. Copy this file into the same working directory as render.py.
3. In the CONFIG section: set AUDIO_END to your audio's real duration
   (`ffprobe -show_entries format=duration audio/vo.mp3`), and replace the
   accent color(s) with the ONE color this video's topic needs (see
   references/design-system.md for the color rule).
4. Everything from "CORE ENGINE" through the T()/boundary() helpers is
   generic — leave it alone unless something genuinely doesn't fit.
5. Everything from "EXAMPLE SCENES" down is the radioactive-banana video,
   kept as a complete, runnable reference. Delete it and write scene
   functions for YOUR script instead, following the same pattern: one
   function per SC entry, reading timing from T()/boundary(), drawing with
   the Frame/ktext/stext/arrow/etc. primitives.
6. Sanity-check with `python3 render.py bench` (prints sec/frame) and
   `python3 render.py sheet check.png <t1> <t2> ...` (contact sheet of
   specific timestamps) before committing to a full render.
7. Full render: use `part` mode in 2-3 foreground calls, not `full` in the
   background — see SKILL.md stage 4 for why, and the exact concat/mux
   commands.

CLI modes:
  frames <t1> <t2> ...        render specific timestamps to preview/*.png
  sheet <out.png> <t1> ...    contact sheet of specific timestamps
  part <a> <b> <out.mp4>      render frames [a, b) to a silent clip (foreground, blocks until done)
  bench                       print seconds/frame
  full                        render the whole video + mux audio in one shot (fine for quick local tests; avoid backgrounding this for the real deliverable)
"""
import os, sys, json, math, re, subprocess, time
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

os.chdir(os.path.dirname(os.path.abspath(__file__)))

# ============================================================ CONFIG =====
W, H, FPS, SS = 1080, 1920, 30, 2   # SS = supersampling factor for shapes
CX = W // 2

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
DIM = (150, 150, 150)
NOTE = (112, 112, 112)
FAINT = (70, 70, 70)
YELLOW = (255, 197, 66)      # <-- replace: this video's ONE accent color
PEEL = (66, 48, 20)          # <-- example-only detail color, delete if unused

AUDIO_END = 66.298776        # <-- replace with your audio's real duration (seconds)
OUTRO_HOLD = 1.5             # seconds of hold+fade after the last word
TOTAL = AUDIO_END + OUTRO_HOLD

# ============================================================ CORE ENGINE (keep as-is) =====

FD = "/usr/share/fonts/opentype/inter"
_fc = {}
def _font(name, size):
    k = (name, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(f"{FD}/{name}", size)
    return _fc[k]
XB = lambda s: _font("InterDisplay-ExtraBold.otf", s)
BD = lambda s: _font("InterDisplay-Bold.otf", s)
SB = lambda s: _font("Inter-SemiBold.otf", s)
MD = lambda s: _font("Inter-Medium.otf", s)
CAP = 0.727                  # cap-height fraction, for vertical centering in stext()
TNUM = ["tnum"]              # tabular-figure font feature; pass to any animated number

D = json.load(open("words.json"))
CHW = {}
for w in D["words"]:
    CHW.setdefault(w["chunk"], []).append(w)

def _n(s):
    return re.sub(r"[^a-z0-9'\-]", "", s.lower())

def T(c, key, occ=1, end=False):
    """Start (or end, if end=True) time of the `occ`-th occurrence of `key`
    (normalized word text) in chunk c. This is how every animation beat gets
    tied to a specific spoken word instead of a guessed timestamp."""
    k = 0
    for w in CHW[c]:
        if _n(w["text"]) == key:
            k += 1
            if k == occ:
                return w["e"] if end else w["s"]
    raise KeyError((c, key, occ))

def boundary(c):
    """Scene-cut time between chunk c-1 and c: the midpoint of the silence
    between them, from the actual aligned audio."""
    if c == 0:
        return 0.0
    return (CHW[c - 1][-1]["e"] + CHW[c][0]["s"]) / 2

# ---- easing ----
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x
def ein(t, t0, d):
    x = clamp((t - t0) / d) if d > 0 else float(t >= t0)
    return 1 - (1 - x) ** 3
def eio(t, t0, d):
    x = clamp((t - t0) / d) if d > 0 else float(t >= t0)
    return 4 * x ** 3 if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2
def eback(t, t0, d):
    x = clamp((t - t0) / d)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2
def fout(t, t0, d):
    return 1 - ein(t, t0, d)
def lerp(a, b, p):
    return a + (b - a) * p
def pc(col, a):
    a = clamp(a)
    return (int(col[0] * a + .5), int(col[1] * a + .5), int(col[2] * a + .5))
def hold_pulse(t, period=1.6, lo=0.93, hi=1.07):
    ph = (t % period) / period
    return lo + (hi - lo) * (0.5 - 0.5 * math.cos(ph * 2 * math.pi))

# ---- frame: shapes at 2x (premultiplied on black -> alpha==brightness for
# additive-light effects), text at 1x after downsampling ----
class Frame:
    def __init__(self):
        self.hi = Image.new("RGB", (W * SS, H * SS), BLACK)
        self.d = ImageDraw.Draw(self.hi)
        self.post = []

    def circle(self, cx, cy, r, fill=None, outline=None, width=4, alpha=1.0):
        if alpha <= 0.004 or r <= 0.5:
            return
        bb = [(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS]
        self.d.ellipse(bb, fill=pc(fill, alpha) if fill else None,
                       outline=pc(outline, alpha) if outline else None,
                       width=max(1, int(round(width * SS))))

    def line(self, x1, y1, x2, y2, color, width=4, alpha=1.0, cap=True):
        if alpha <= 0.004:
            return
        col = pc(color, alpha)
        w = max(1, int(round(width * SS)))
        self.d.line([(x1 * SS, y1 * SS), (x2 * SS, y2 * SS)], fill=col, width=w)
        if cap and width >= 2.5:
            r = w / 2
            for (x, y) in ((x1, y1), (x2, y2)):
                self.d.ellipse([x * SS - r, y * SS - r, x * SS + r, y * SS + r], fill=col)

    def poly(self, pts, fill, alpha=1.0):
        if alpha <= 0.004:
            return
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=pc(fill, alpha))

    def pieslice(self, cx, cy, r, a0, a1, fill, alpha=1.0):
        if alpha <= 0.004 or a1 - a0 <= 0.05:
            return
        bb = [(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS]
        self.d.pieslice(bb, a0 - 90, a1 - 90, fill=pc(fill, alpha))

    def arc(self, cx, cy, r, a0, a1, color, width=4, alpha=1.0):
        if alpha <= 0.004 or a1 - a0 <= 0.05:
            return
        bb = [(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS]
        self.d.arc(bb, a0 - 90, a1 - 90, fill=pc(color, alpha), width=max(1, int(round(width * SS))))

    def rect(self, x0, y0, x1, y1, fill, alpha=1.0, radius=0):
        if alpha <= 0.004:
            return
        x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1))
        rad = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
        if rad >= 1:
            self.d.rounded_rectangle([x0 * SS, y0 * SS, x1 * SS, y1 * SS], radius=rad * SS, fill=pc(fill, alpha))
        else:
            self.d.rectangle([x0 * SS, y0 * SS, x1 * SS, y1 * SS], fill=pc(fill, alpha))

    def rrect_outline(self, x0, y0, x1, y1, rad, color, width=3, alpha=1.0):
        if alpha <= 0.004:
            return
        self.d.rounded_rectangle([x0 * SS, y0 * SS, x1 * SS, y1 * SS], radius=rad * SS,
                                 outline=pc(color, alpha), width=max(1, int(round(width * SS))))

    def text(self, fn):
        """Queue a function(draw) to run once, on the 1x downsampled image."""
        self.post.append(fn)

    def render(self, fade=1.0):
        lo = self.hi.reduce(SS)
        d = ImageDraw.Draw(lo)
        for fn in self.post:
            fn(d)
        if fade < 0.999:
            f = clamp(fade)
            lo = lo.point(lambda p: int(p * f))
        return lo

# ---- text layout ----
_LC = {}
def layout(text, font, maxw):
    """Greedy word-wrap, then narrow the width until the line count would
    increase -- avoids a lonely single word stranded on its own line."""
    key = (text, id(font), maxw)
    if key in _LC:
        return _LC[key]
    words = text.split()
    def greedy(mw):
        lines, cur = [], []
        for w in words:
            if cur and font.getlength(" ".join(cur + [w])) > mw:
                lines.append(cur); cur = [w]
            else:
                cur.append(w)
        if cur:
            lines.append(cur)
        return lines
    res = greedy(maxw)
    if len(res) > 1:
        lo, hi = 0.0, float(maxw)
        for _ in range(18):
            mid = (lo + hi) / 2
            if len(greedy(mid)) <= len(res):
                hi = mid
            else:
                lo = mid
        res = greedy(hi)
    _LC[key] = res
    return res

def ktext(fr, text, font, color, x, cy, t, t0=None, alpha=1.0, maxw=900, lh=None,
          align="c", stagger=0.055, dur=0.42, rise=22, times=None):
    """Kinetic text: words rise + fade in one after another. Pass `times`
    (a list of per-word start times from T()) instead of t0/stagger when
    words should land on specific spoken words rather than an even cadence."""
    if alpha <= 0.004:
        return
    lines = layout(text, font, maxw)
    lh = lh or round(font.size * 1.2)
    base0 = cy - (len(lines) - 1) * lh / 2 + font.size * CAP / 2
    sp = font.getlength(" ")
    items, k = [], 0
    for li, line in enumerate(lines):
        lw = font.getlength(" ".join(line))
        xx = x - lw / 2 if align == "c" else (x if align == "l" else x - lw)
        by = base0 + li * lh
        for w in line:
            if times is not None:
                p = ein(t, times[k] - 0.06, dur)
            elif t0 is None:
                p = 1.0
            else:
                p = ein(t, t0 + k * stagger, dur)
            a = p * alpha
            if a > 0.004:
                items.append((xx, by + (1 - p) * rise, w, pc(color, a)))
            xx += font.getlength(w) + sp
            k += 1
    def _d(d):
        for (px, py, w, c) in items:
            d.text((px, py), w, font=font, fill=c, anchor="ls")
    fr.text(_d)

def stext(fr, s, font, color, x, cy, alpha=1.0, align="c", dy=0.0, tnum=False):
    """Static (non-kinetic) single/multi-line-free text, vertically centered
    on cy using the CAP constant. Use tnum=True for any number that animates."""
    if alpha <= 0.004:
        return
    base = cy + font.size * CAP / 2 + dy
    anchor = {"c": "ms", "l": "ls", "r": "rs"}[align]
    col = pc(color, alpha)
    feats = TNUM if tnum else None
    fr.text(lambda d: d.text((x, base), s, font=font, fill=col, anchor=anchor, features=feats))

def tlen(s, font, tnum=False):
    return font.getlength(s, features=TNUM if tnum else None)

# ---- generic glyphs ----
def arrow(fr, x1, y1, x2, y2, color, width=7, head=24, alpha=1.0):
    L = math.hypot(x2 - x1, y2 - y1)
    if L < 1 or alpha <= 0.004:
        return
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    hl = min(head, L * 0.65)
    bx, by = x2 - ux * hl, y2 - uy * hl
    if L - hl > 1:
        fr.line(x1, y1, bx + ux, by + uy, color, width, alpha, cap=True)
    px, py = -uy, ux
    hw = hl * 0.62
    fr.poly([(x2, y2), (bx + px * hw, by + py * hw), (bx - px * hw, by - py * hw)], color, alpha)

def dashed_line(fr, x1, y1, x2, y2, color, width=3, alpha=1.0, dash=14, gap=10):
    L = math.hypot(x2 - x1, y2 - y1)
    if L < 1 or alpha <= 0.004:
        return
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    s = 0.0
    while s < L:
        e = min(s + dash, L)
        fr.line(x1 + ux * s, y1 + uy * s, x1 + ux * e, y1 + uy * e, color, width, alpha, cap=False)
        s += dash + gap

def glow_dot(fr, cx, cy, r, color, alpha=1.0, glow=0.55, glow_r=24, scale=1.0):
    """Soft-glow circle: a small local RGBA canvas (shape + blurred halo),
    composited onto the frame's high-res canvas with Image.paste(rgb, box,
    rgba_mask) -- passing an RGBA image as the mask argument makes paste()
    alpha-blend correctly (verified: this is NOT the same as drawing with
    ImageDraw.Draw(im, "RGBA"), which does not blend -- see
    references/design-system.md)."""
    alpha = clamp(alpha)
    if alpha <= 0.004:
        return
    r = r * scale
    pad = int(r * 3.2) + glow_r
    size = int(pad * 2 * SS)
    local = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ld = ImageDraw.Draw(local)
    rs = r * SS
    ga = int(255 * alpha * glow)
    ld.ellipse([pad * SS - rs * 1.7, pad * SS - rs * 1.7, pad * SS + rs * 1.7, pad * SS + rs * 1.7], fill=color + (ga,))
    local = local.filter(ImageFilter.GaussianBlur(glow_r * SS / 2))
    ld2 = ImageDraw.Draw(local)
    ld2.ellipse([pad * SS - rs, pad * SS - rs, pad * SS + rs, pad * SS + rs], fill=color + (int(255 * alpha),))
    fr.hi.paste(local.convert("RGB"), (int((cx - pad) * SS), int((cy - pad) * SS)), local)

def pulse_rings(fr, cx, cy, t, t0, color, n=3, period=1.1, r0=40, r1=210, width=5):
    """Expanding, fading concentric rings -- a 'something is emitting/pulsing
    here' cue. Reused for radiation, GPS pings, anything periodic."""
    if t < t0:
        return
    for k in range(n):
        ph = ((t - t0) / period - k / n) % 1.0
        r = lerp(r0, r1, ph)
        a = (1 - ph) * 0.55
        fr.circle(cx, cy, r, outline=color, width=width, alpha=a)

# ============================================================ SCENES (wine legs) =====
WINE = (232, 52, 88)

def hw_of(u, R):
    if u < 0.3:
        return R * (0.84 + 0.16 * math.sin(u / 0.3 * math.pi / 2))
    v = (u - 0.3) / 0.7
    return R * math.sqrt(max(0.0, 1 - v ** 2.2))

def glass(fr, cx, cy, R, t, alpha=1.0, level=0.55, tilt=0.0, ntears=6, tear_a=1.0, tear_speed=1.0,
          film=0.0, film_top=0.08, ridge=None, lid=0.0, freeze=None, wine_a=1.0):
    if alpha <= 0.004:
        return
    y0, y1 = cy - 1.0 * R, cy + 0.75 * R
    Y = lambda u: y0 + u * (y1 - y0)
    N = 30
    us = [i / N for i in range(N + 1)]
    # wine body
    uL = clamp(level + tilt, 0.05, 0.97); uR = clamp(level - tilt, 0.05, 0.97)
    left = [(cx - hw_of(u, R) + 3, Y(u)) for u in us if u >= uL] 
    right = [(cx + hw_of(u, R) - 3, Y(u)) for u in us if u >= uR]
    left = [(cx - hw_of(uL, R) + 3, Y(uL))] + left
    right = [(cx + hw_of(uR, R) - 3, Y(uR))] + right
    fr.poly(left + right[::-1], WINE, alpha * wine_a * 0.9)
    # film coat on the walls
    if film > 0.004:
        for side, ul in ((-1, uL), (1, uR)):
            pts = [(cx + side * (hw_of(u, R) - 6), Y(u)) for u in us if film_top <= u <= ul]
            for a, b in zip(pts, pts[1:]):
                fr.line(a[0], a[1], b[0], b[1], WINE, 7, alpha * film * 0.55)
    if ridge is not None:
        ur, ra = ridge
        for side in (-1, 1):
            pts = [(cx + side * (hw_of(u, R) - 8), Y(u)) for u in [ur - 0.035 + k * 0.01 for k in range(8)]]
            for a, b in zip(pts, pts[1:]):
                fr.line(a[0], a[1], b[0], b[1], WINE, 16, alpha * ra)
    # tears
    for k in range(ntears):
        side = -1 if k % 2 == 0 else 1
        ph = ((t if freeze is None else freeze) * 0.22 * tear_speed + k * 0.41 + 0.13 * side) % 1.0
        top = film_top + 0.04
        bot = (uL if side < 0 else uR) - 0.02
        u = lerp(top, bot, ph)
        a = tear_a * alpha * clamp(ph / 0.15) * clamp((1 - ph) / 0.12)
        x = cx + side * (hw_of(u, R) - 12 - 4 * (k % 3))
        ut = max(top, u - 0.12)
        xt = cx + side * (hw_of(ut, R) - 12 - 4 * (k % 3))
        fr.line(xt, Y(ut), x, Y(u) - 4, WINE, 6 * R / 300, a * 0.6)
        fr.circle(x, Y(u), 11 * R / 300, fill=WINE, alpha=a)
    # glass outline
    lp = [(cx - hw_of(u, R), Y(u)) for u in us]
    rp = [(cx + hw_of(u, R), Y(u)) for u in us]
    for pts in (lp, rp):
        for a, b in zip(pts, pts[1:]):
            fr.line(a[0], a[1], b[0], b[1], WHITE, 5, alpha)
    fr.line(cx, y1, cx, y1 + R * 0.95, WHITE, 6, alpha)
    fr.line(cx - R * 0.55, y1 + R * 0.95, cx + R * 0.55, y1 + R * 0.95, WHITE, 6, alpha)
    if lid > 0.004:
        w = hw_of(0, R) + 26
        dy = (1 - lid) * -120
        fr.rect(cx - w, y0 - 22 + dy, cx + w, y0 - 6 + dy, WHITE, alpha * clamp(lid * 1.5), radius=6)

def ctext(fr, text, font, colors, cy, t, times, maxw=920, lh=None):
    """ktext with per-word colors: draw each color pass with others hidden."""
    words = text.split()
    lines = layout(text, font, maxw)
    lh = lh or round(font.size * 1.2)
    base0 = cy - (len(lines) - 1) * lh / 2 + font.size * CAP / 2
    sp = font.getlength(" ")
    items, k = [], 0
    for li, line in enumerate(lines):
        lw = font.getlength(" ".join(line))
        xx = CX - lw / 2
        by = base0 + li * lh
        for w in line:
            p = ein(t, times[k] - 0.06, 0.4)
            if p > 0.004:
                items.append((xx, by + (1 - p) * 26, w, pc(colors[k], p)))
            xx += font.getlength(w) + sp
            k += 1
    fr.text(lambda d: [d.text((px, py), w, font=font, fill=c, anchor="ls") for (px, py, w, c) in items])

def wt(c):
    return [w["s"] for w in CHW[c]]

def v_hook(fr, t, s0, s1):
    c = 0
    # glass is already there at frame 0, tears sliding, shock ridge pulsing
    pr = 0.5 + 0.5 * math.sin(t * 5)
    sc = 1.0 + 0.04 * ein(t, 0, 3.5)
    glass(fr, CX, 640, 300 * sc, t + 2.0, level=0.58, ntears=8, film=1, ridge=(0.12, 0.55 + 0.45 * pr))
    for k in range(3):
        ph = ((t * 0.9) + k / 3) % 1
        y = lerp(560, 340, ph)
        hw = hw_of((y - (640 - 300 * sc)) / (1.75 * 300 * sc), 300 * sc) if y > 640 - 300 * sc else 0
    cols = [WHITE] * 7 + [WINE, WINE, WHITE, WHITE]
    ctext(fr, "The legs in your wine glass are shock waves, not quality.", XB(86), cols, 1330, t, wt(c), maxw=930, lh=104)

def v_swirl(fr, t, s0, s1):
    c = 1
    tilt = 0.16 * math.sin((t - s0) * 6) * fout(t, s0 + 1.6, 1.0)
    film = ein(t, T(c, "climbs") - 0.1, 0.9)
    ft = lerp(0.5, 0.08, film)
    glass(fr, CX, 720, 280, t, level=0.6, tilt=tilt, ntears=0, film=film, film_top=ft)
    pu = ein(t, T(c, "uphill") - 0.1, 0.4)
    arrow(fr, CX + 380, 900, CX + 380, 900 - 300 * pu, WINE, width=9, head=30, alpha=pu)
    arrow(fr, CX - 380, 900, CX - 380, 900 - 300 * pu, WINE, width=9, head=30, alpha=pu)
    ktext(fr, "Swirl it. The wine climbs the glass.", BD(66), WHITE, CX, 1380, t, times=wt(c)[:1] + wt(c)[3:4] + wt(c)[4:9], maxw=900)
    stext(fr, "Uphill.", XB(110), WINE, CX, 1600, alpha=pu, dy=(1 - pu) * 20)

def v_tears(fr, t, s0, s1):
    c = 2
    glass(fr, CX, 700, 320, t, level=0.62, ntears=10, film=1, tear_speed=1.4)
    ktext(fr, "Then it slides back down in little tears.", BD(62), WHITE, CX, 1360, t, times=wt(c)[:8], maxw=900)
    pl = ein(t, T(c, "legs") - 0.08, 0.4)
    stext(fr, "\u201cLegs\u201d", XB(120), WINE, CX, 1580, alpha=pl, dy=(1 - eback(t, T(c, "legs") - 0.08, 0.5)) * 30)

def v_myth(fr, t, s0, s1):
    c = 3
    a = ein(t, s0 + 0.05, 0.4)
    # three glasses, more legs = more "stars"
    for i in range(3):
        x = CX + (i - 1) * 300
        glass(fr, x, 760, 110, t, alpha=a, level=0.6, ntears=2 + i * 3, film=1, tear_speed=1.2)
        for s in range(i + 1):
            pa = ein(t, T(c, "fancier") - 0.1 + s * 0.08 + i * 0.1, 0.35)
            sx = x + (s - i / 2) * 52
            pts = []
            for k in range(10):
                r = 22 if k % 2 == 0 else 9
                ang = math.radians(-90 + k * 36)
                pts.append((sx + r * math.cos(ang), 560 + r * math.sin(ang)))
            fr.poly(pts, WHITE, pa)
    ktext(fr, "More legs = fancier wine?", BD(70), WHITE, CX, 1180, t, times=wt(c)[3:5] + [wt(c)[5]] + wt(c)[6:8], maxw=900)
    tn = T(c, "nope")
    pn = ein(t, tn - 0.05, 0.25)
    fr.line(CX - 420, 1180, CX - 420 + 840 * pn, 1180, WINE, 12, pn)
    stext(fr, "Nope.", XB(170), WHITE, CX, 1470, alpha=pn, dy=(1 - eback(t, tn - 0.05, 0.45)) * 40)

import random
_rng = random.Random(7)
MOL = [(_rng.uniform(-330, 330), _rng.uniform(-200, 200), _rng.random() < 0.3, _rng.uniform(0.7, 1.3)) for _ in range(46)]

def v_mix(fr, t, s0, s1):
    c = 4
    te = T(c, "evaporates") - 0.1
    for i, (dx, dy, alc, sp) in enumerate(MOL):
        ta = s0 + 0.05 + i * 0.012
        a = ein(t, ta, 0.3)
        y = 820 + dy
        if alc:
            lift = ein(t, te + i * 0.01, 1.6) * 520 * sp
            y -= lift
            a *= clamp(1 - lift / 600)
            fr.circle(CX + dx, y, 15, fill=DIM, alpha=a)
        else:
            lift = ein(t, te + 0.8, 3) * 40 * sp
            fr.circle(CX + dx, y - lift, 15, fill=WHITE, alpha=a)
    fr.rrect_outline(CX - 380, 580, CX + 380, 1060, 40, WINE, 5, ein(t, s0, 0.4))
    stext(fr, "water", SB(46), WHITE, CX - 200, 1130, alpha=ein(t, T(c, "water"), 0.3))
    stext(fr, "alcohol", SB(46), DIM, CX + 200, 1130, alpha=ein(t, T(c, "alcohol"), 0.3))
    ktext(fr, "Alcohol evaporates faster.", BD(70), WHITE, CX, 1400, t, times=[T(c, "alcohol", 2), T(c, "evaporates"), T(c, "faster")], maxw=900)

def v_film(fr, t, s0, s1):
    c = 5
    a = ein(t, s0, 0.4)
    # close-up glass wall with film
    fr.line(CX - 60, 380, CX - 60, 1180, WHITE, 6, a)
    stext(fr, "glass", MD(38), DIM, CX - 140, 420, alpha=a, align="r")
    fr.rect(CX - 56, 500, CX - 14, 1180, WINE, a * 0.75)
    fr.rect(CX - 56, 1000, CX + 380, 1180, WINE, a * 0.9)
    stext(fr, "wine", MD(38), WHITE, CX + 200, 1090, alpha=a)
    tl = T(c, "loses") - 0.1
    for i in range(8):
        ph = ((t - tl) * 0.8 + i / 8) % 1 if t > tl else -1
        if ph >= 0:
            y = lerp(800, 560, (i * 37 % 100) / 100)
            fr.circle(CX - 35 + ph * 260, y - ph * 120, 12, fill=DIM, alpha=ein(t, tl, 0.3) * (1 - ph))
    stext(fr, "thin film", SB(44), WINE, CX + 60, 640, alpha=ein(t, T(c, "thin"), 0.3), align="l")
    ktext(fr, "The film loses its alcohol first.", BD(66), WHITE, CX, 1420, t, times=[T(c, "the", 2), T(c, "film"), T(c, "loses"), T(c, "its"), T(c, "alcohol"), T(c, "first")], maxw=880)

def v_insane(fr, t, s0, s1):
    c = 6
    th = wt(c)
    ktext(fr, "Here's the insane part:", XB(84), WHITE, CX, 620, t, times=th[:4], maxw=900)
    fl = ein(t, th[0] - 0.05, 0.15) * fout(t, th[0] + 0.1, 0.5)
    fr.rect(0, 0, W, H, WINE, fl * 0.25)
    tl = T(c, "less")
    ktext(fr, "Less alcohol", BD(64), DIM, CX, 960, t, times=[tl, T(c, "alcohol")])
    arrow(fr, CX, 1020, CX, 1020 + 90 * ein(t, T(c, "means") - 0.1, 0.3), WHITE, 7, 24, ein(t, T(c, "means") - 0.1, 0.3))
    ps = ein(t, T(c, "stronger") - 0.05, 0.4)
    ktext(fr, "stronger surface tension", XB(78), WHITE, CX, 1230, t, times=[T(c, "stronger"), T(c, "surface"), T(c, "tension")], maxw=900)
    bw = 700 * ein(t, T(c, "tension") - 0.1, 1.0)
    fr.rect(CX - 350, 1400, CX + 350, 1430, FAINT, ps, radius=15)
    fr.rect(CX - 350, 1400, CX - 350 + bw, 1430, WINE, ps, radius=15)

def v_tug(fr, t, s0, s1):
    c = 7
    pull = ein(t, T(c, "pulls") - 0.1, 2.0)
    glass(fr, CX, 760, 300, t, level=0.62, ntears=0, film=1, film_top=0.1,
          ridge=(lerp(0.4, 0.14, pull), 0.4 + 0.6 * pull))
    for side in (-1, 1):
        for k in range(3):
            ph = ((t - s0) * 0.9 + k / 3) % 1
            u = lerp(0.55, 0.15, ph)
            y = 760 - 300 + u * 1.75 * 300
            x = CX + side * (hw_of(u, 300) + 60)
            arrow(fr, x, y + 40, x, y - 40, WINE, 7, 22, ein(t, T(c, "pulls") - 0.1, 0.3) * (1 - ph))
    ktext(fr, "The film pulls more wine up.", BD(66), WHITE, CX, 1420, t, times=[T(c, "that"), T(c, "film"), T(c, "pulls"), T(c, "more"), T(c, "wine"), T(c, "up")], maxw=900)
    pt = ein(t, T(c, "tug") - 0.08, 0.35)
    stext(fr, "Tug of war.", XB(96), WINE, CX, 1620, alpha=pt, dy=(1 - pt) * 20)

def v_ridge(fr, t, s0, s1):
    c = 8
    tg = T(c, "heavy")
    grow = ein(t, s0, tg - s0 + 0.2)
    drip = t > tg + 0.3
    glass(fr, CX, 720, 320, t, level=0.62, ntears=8 if drip else 0, tear_a=ein(t, tg + 0.3, 0.4),
          film=1, film_top=0.1, ridge=(0.15, 0.4 + 0.6 * grow), tear_speed=1.6)
    stext(fr, "ridge", SB(46), WINE, CX + 370, 470, alpha=ein(t, T(c, "ridge") - 0.1, 0.3), align="l")
    ktext(fr, "It piles up, gets too heavy...", BD(64), WHITE, CX, 1380, t, times=[T(c, "it"), T(c, "piles"), T(c, "into"), T(c, "gets"), T(c, "too"), T(c, "heavy")], maxw=900)
    ktext(fr, "and drips back down as tears.", BD(64), WINE, CX, 1560, t, times=[T(c, "and"), T(c, "drips"), T(c, "back"), T(c, "down"), T(c, "as"), T(c, "tears")], maxw=900)

def v_1855(fr, t, s0, s1):
    c = 9
    tk = T(c, "lord") - 0.15
    a1 = fout(t, tk, 0.25)
    ktext(fr, "Physicist James Thomson", BD(62), WHITE, CX, 640, t, times=[T(c, "physicist"), T(c, "james"), T(c, "thomson")], alpha=a1)
    ty = T(c, "1855")
    p = ein(t, ty - 0.5, 0.9)
    yr = int(round(lerp(1700, 1855, p)))
    stext(fr, f"{yr}", XB(280), WINE, CX, 960, alpha=ein(t, ty - 0.5, 0.2) * a1, tnum=True)
    # phase 2: family tree
    a2 = ein(t, tk, 0.3)
    yb = 800
    for i, (name, col) in enumerate((("James Thomson", WINE), ("Lord Kelvin", WHITE))):
        x = CX + (i * 2 - 1) * 230
        pa = ein(t, tk + i * 0.2, 0.4)
        fr.circle(x, yb, 90 if i == 0 else 72, outline=col, width=7, alpha=pa)
        fr.circle(x, yb - 20, 26 if i == 0 else 21, fill=col, alpha=pa)
        fr.pieslice(x, yb + 50, 50 if i == 0 else 40, -90, 90, col, pa)
        stext(fr, name, SB(42), col, x, yb + 140, alpha=pa)
    ktext(fr, "Lord Kelvin's big brother.", XB(78), WHITE, CX, 1240, t, times=[T(c, "lord"), T(c, "kelvin's"), T(c, "big"), T(c, "brother")], alpha=a2, maxw=900)
    stext(fr, "1855", SB(50), DIM, CX, 1420, alpha=a2)

def v_weirder(fr, t, s0, s1):
    c = 10
    th = wt(c)
    sc = eback(t, th[0] - 0.05, 0.5)
    ktext(fr, "But it gets", XB(96), WHITE, CX, 820, t, times=th[:3])
    p = ein(t, th[3] - 0.05, 0.3)
    jit = math.sin(t * 40) * 6 * p * fout(t, th[3] + 0.3, 0.5)
    stext(fr, "weirder.", XB(190), WINE, CX + jit, 1040, alpha=p, dy=(1 - eback(t, th[3] - 0.05, 0.5)) * 40)
    pulse_rings(fr, CX, 1040, t, th[3], WINE, n=3, period=1.0, r0=200, r1=520, width=4)

def film_profile(fr, x0, x1, yb, t, front_x, thin=40, thick=150, alpha=1.0, label=True):
    # side view of film: thick region near meniscus (left) to front, thin beyond
    pts = []
    N = 60
    for i in range(N + 1):
        x = lerp(x0, x1, i / N)
        s = 1 / (1 + math.exp((x - front_x) / 14))
        h = lerp(thin, thick, s)
        # bump at front (the ridge)
        h += 50 * math.exp(-((x - front_x + 20) / 30) ** 2)
        pts.append((x, yb - h))
    fr.poly(pts + [(x1, yb), (x0, yb)], WINE, alpha * 0.9)
    fr.line(x0, yb, x1, yb, WHITE, 6, alpha)

def v_2020(fr, t, s0, s1):
    c = 11
    tr = T(c, "reverse") - 0.15
    a1 = fout(t, tr, 0.25)
    stext(fr, "2020", XB(260), WHITE, CX, 760, alpha=ein(t, T(c, "2020") - 0.1, 0.3) * a1, tnum=True)
    ktext(fr, "UCLA mathematicians", BD(64), WINE, CX, 1000, t, times=[T(c, "ucla"), T(c, "mathematicians")], alpha=a1)
    ktext(fr, "showed the tears grow from...", MD(52), DIM, CX, 1150, t, times=[T(c, "showed"), T(c, "the"), T(c, "tears"), T(c, "grow"), T(c, "from")], alpha=a1)
    a2 = ein(t, tr, 0.3)
    if a2 > 0.004:
        fx = lerp(220, 700, ein(t, tr + 0.2, 2.6))
        # glass wall drawn horizontally rising to the right: wine pool on left = meniscus
        film_profile(fr, 120, 960, 900, t, fx, alpha=a2)
        fr.circle(150, 860, 55, fill=WINE, alpha=a2)
        arrow(fr, fx + 30, 680, fx + 150, 680, WHITE, 7, 24, a2)
        stext(fr, "shock front", SB(44), WHITE, fx + 90, 620, alpha=a2)
        stext(fr, "wine meets glass", MD(38), DIM, 200, 980, alpha=ein(t, T(c, "where") - 0.1, 0.3), align="l")
        ktext(fr, "A reverse shock wave", XB(80), WHITE, CX, 1300, t, times=[T(c, "a"), T(c, "reverse"), T(c, "shock"), T(c, "wave")], alpha=a2, maxw=900)

def v_sonic(fr, t, s0, s1):
    c = 12
    ta = T(c, "a", 2) - 0.15
    a1 = fout(t, ta, 0.25)
    # sound arcs crossed out
    for k in range(3):
        fr.arc(CX - 120, 760, 80 + k * 70, 50, 130, WHITE, 8, ein(t, s0 + k * 0.08, 0.3) * a1)
    fr.circle(CX - 140, 760, 30, fill=WHITE, alpha=ein(t, s0, 0.3) * a1)
    px = ein(t, T(c, "boom") - 0.05, 0.25)
    fr.line(CX - 300, 960, CX - 300 + 600 * px, 560 + 0 * px + 400 * (1 - px) * 0, WINE, 12, px * a1)
    ktext(fr, "Not a sonic boom.", XB(84), WHITE, CX, 1250, t, times=wt(c)[:4], alpha=a1)
    a2 = ein(t, ta, 0.3)
    if a2 > 0.004:
        fx = lerp(200, 900, ((t - ta) / 2.6) % 1)
        film_profile(fr, 90, 990, 880, t, fx, alpha=a2)
        ktext(fr, "A shock front, racing through a film of wine.", BD(68), WHITE, CX, 1250, t, times=wt(c)[4:], alpha=a2, maxw=880)

def v_cover(fr, t, s0, s1):
    c = 13
    tc = T(c, "cover") - 0.1
    lid = ein(t, tc, 0.5)
    glass(fr, CX, 760, 300, t, level=0.6, ntears=8, film=1, lid=lid)
    ktext(fr, "Want proof?", BD(70), WHITE, CX, 1380, t, times=wt(c)[:2])
    pc_ = ein(t, tc, 0.35)
    stext(fr, "Cover the glass.", XB(92), WINE, CX, 1560, alpha=pc_, dy=(1 - pc_) * 20)

def v_stop(fr, t, s0, s1):
    c = 14
    ts = T(c, "legs") - 0.1
    # tears slow down and freeze
    s = s0 + (t - s0) * 1.0
    slow = ein(t, s0, ts - s0 + 0.3)
    # integrate speed: approximate freeze time
    eff = s0 + (t - s0) * (1 - slow * 0.5) if t < ts + 0.3 else s0 + (ts + 0.3 - s0) * 0.5
    glass(fr, CX, 760, 300, t, level=0.6, ntears=8, film=1, lid=1.0, freeze=eff, tear_a=lerp(1, 0.5, ein(t, ts, 0.6)))
    ktext(fr, "No evaporation. No tug of war.", BD(62), WHITE, CX, 1370, t, times=[T(c, "no"), T(c, "evaporation"), T(c, "no", 2), T(c, "tug"), T(c, "of"), T(c, "war")], maxw=900)
    pl = ein(t, ts, 0.35)
    stext(fr, "The legs stop.", XB(96), WINE, CX, 1580, alpha=pl, dy=(1 - pl) * 20)

def v_abv(fr, t, s0, s1):
    c = 15
    for i, (abv, n) in enumerate(((9, 2), (15, 9))):
        x = CX + (i * 2 - 1) * 230
        a = ein(t, s0 + i * 0.25, 0.4)
        glass(fr, x, 720, 170, t, alpha=a, level=0.6, ntears=n, film=1, tear_speed=1.3)
        stext(fr, f"{abv}% alcohol", SB(46), WHITE if i else DIM, x, 1085, alpha=ein(t, T(c, "alcohol") - 0.2 + i * 0.15, 0.3))
    ktext(fr, "More legs = more alcohol.", XB(78), WHITE, CX, 1250, t, times=[T(c, "more"), T(c, "legs"), T(c, "means"), T(c, "more", 2), T(c, "alcohol")], maxw=900)
    pt = ein(t, T(c, "that's") - 0.05, 0.3)
    stext(fr, "That's it.", BD(70), DIM, CX, 1440, alpha=pt, dy=(1 - pt) * 16)

def v_loop(fr, t, s0, s1):
    c = 16
    a = ein(t, s0, 0.4)
    glass(fr, CX, 640, 200, t, alpha=a, level=0.6, tilt=0.12 * math.sin((t - s0) * 6), ntears=6, film=1)
    pn = ein(t, T(c, "nice") - 0.1, 0.35)
    bx0, by0, bx1, by1 = CX - 300, 1080, CX + 300, 1280
    fr.rrect_outline(bx0, by0, bx1, by1, 60, WHITE, 5, pn)
    fr.poly([(CX + 60, by0), (CX + 110, by0), (CX + 140, by0 - 50)], WHITE, pn)
    stext(fr, "\u201cNice legs.\u201d", XB(80), WINE, CX, 1180, alpha=pn)
    ktext(fr, "Tell them:", XB(96), WHITE, CX, 1480, t, times=[T(c, "tell"), T(c, "them")])

def v_follow(fr, t, s0, s1):
    c = 17
    th = wt(c)
    p = eback(t, th[0] - 0.1, 0.5)
    pa = ein(t, th[0] - 0.1, 0.3)
    s = 0.6 + 0.4 * clamp(p)
    pw, ph = 440 * s, 140 * s
    cy = 1300
    fr.rrect_outline(CX - pw / 2, cy - ph / 2, CX + pw / 2, cy + ph / 2, ph / 2, WHITE, 6, pa)
    px = CX - pw / 2 + 80 * s
    fr.line(px - 26 * s, cy, px + 26 * s, cy, WHITE, 8, pa)
    fr.line(px, cy - 26 * s, px, cy + 26 * s, WHITE, 8, pa)
    stext(fr, "FOLLOW", XB(int(round(60 * s))), WHITE, CX + 40 * s, cy, alpha=pa)
    ktext(fr, "Follow. Tomorrow's fact will ruin another dinner party.", XB(80), WHITE, CX, 820, t, times=th, maxw=900, lh=100)

SC = [(v_hook, 0), (v_swirl, 1), (v_tears, 2), (v_myth, 3), (v_mix, 4), (v_film, 5), (v_insane, 6),
      (v_tug, 7), (v_ridge, 8), (v_1855, 9), (v_weirder, 10), (v_2020, 11), (v_sonic, 12),
      (v_cover, 13), (v_stop, 14), (v_abv, 15), (v_loop, 16), (v_follow, 17)]

STARTS = [boundary(c) for _, c in SC]
ENDS = STARTS[1:] + [TOTAL]

def render(t):
    i = len(SC) - 1
    for j in range(len(SC)):
        if t < ENDS[j]:
            i = j
            break
    fn, _ = SC[i]
    s0, s1 = STARTS[i], ENDS[i]
    fr = Frame()
    fn(fr, t, s0, s1)
    f = clamp((s1 - t) / 0.22) if i < len(SC) - 1 else 1.0
    return fr.render(f)

# ============================================================ CLI (keep as-is) =====
if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "full"
    if mode == "frames":
        os.makedirs("preview", exist_ok=True)
        for arg in sys.argv[2:]:
            render(float(arg)).save(f"preview/t_{float(arg):07.2f}.png")
    elif mode == "sheet":
        ts = [float(a) for a in sys.argv[3:]]
        cols = 3
        tw, th = 360, 640
        rows = math.ceil(len(ts) / cols)
        sheet = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (40, 40, 40))
        for k, tt in enumerate(ts):
            im = render(tt).resize((tw, th), Image.LANCZOS)
            sheet.paste(im, (8 + (k % cols) * (tw + 8), 8 + (k // cols) * (th + 8)))
        sheet.save(sys.argv[2])
    elif mode == "part":
        a, b, outp = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
        b = min(b, int(math.ceil(TOTAL * FPS)))
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
               "-pix_fmt", "yuv420p", outp]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        for k in range(a, b):
            p.stdin.write(render(k / FPS).tobytes())
        p.stdin.close(); p.wait()
        print(f"frames {a}-{b} done in {time.time() - t0:.0f}s", flush=True)
    elif mode == "bench":
        t0 = time.time()
        for k in range(20):
            render(min(TOTAL - 0.1, 5 + k * (TOTAL / 25)))
        print("sec/frame:", (time.time() - t0) / 20)
    else:  # full -- fine for quick local tests; use `part` x N for the real deliverable
        n = int(math.ceil(TOTAL * FPS))
        print("frames:", n, "duration:", TOTAL, flush=True)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "-", "-i", "audio/vo.mp3", "-map", "0:v", "-map", "1:a",
               "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "out.mp4"]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for k in range(n):
            p.stdin.write(render(k / FPS).tobytes())
        p.stdin.close(); p.wait()
        print("done", flush=True)

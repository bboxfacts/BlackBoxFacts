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
YELLOW = (255, 204, 64)
PINK = (255, 112, 170)

AUDIO_END = 70.243265        # <-- replace with your audio's real duration (seconds)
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

# ============================================================ SCENES =====
CREAM = (238, 232, 214)   # pale winter butter (desaturated, not an accent)

def block(fr, cx, cy, w, h, color, alpha=1.0, scale=1.0):
    """Stick of butter/margarine: front face + darker top face."""
    if alpha <= 0.004 or scale <= 0.01:
        return
    w *= scale; h *= scale
    d = h * 0.32
    x0, x1 = cx - w / 2, cx + w / 2
    y0, y1 = cy - h / 2 + d / 2, cy + h / 2 + d / 2
    fr.poly([(x0, y0), (x0 + d, y0 - d), (x1 + d, y0 - d), (x1, y0)], pc(color, 0.78), alpha)
    fr.poly([(x1, y0), (x1 + d, y0 - d), (x1 + d, y1 - d), (x1, y1)], pc(color, 0.55), alpha)
    fr.rect(x0, y0, x1, y1, color, alpha)

def mixcol(a, b, p):
    p = clamp(p)
    return tuple(int(a[i] + (b[i] - a[i]) * p) for i in range(3))

def crown(fr, cx, cy, s, color, alpha=1.0):
    pts = [(-1, 0.6), (-1, -0.5), (-0.5, 0.05), (0, -0.8), (0.5, 0.05), (1, -0.5), (1, 0.6)]
    fr.poly([(cx + x * s, cy + y * s) for x, y in pts], color, alpha)
    for x, y in [(-1, -0.5), (0, -0.8), (1, -0.5)]:
        fr.circle(cx + x * s, cy + y * s - 0.12 * s, 0.13 * s, fill=color, alpha=alpha)

def blade(fr, bx, by, h, lean, color, alpha=1.0):
    fr.poly([(bx - 9, by), (bx + 9, by), (bx + lean, by - h)], color, alpha)

def scene_fade(t, s1):
    return clamp((s1 - t) / 0.22)

# ---- scenes ---------------------------------------------------------------
def v_hook(fr, t, s0, s1):
    # pink stick already on screen at frame 0, popping in
    tp = T(0, "pink")
    col = mixcol(WHITE, PINK, ein(t, 0.0, 0.5) * 0.55 + ein(t, tp - 0.1, 0.35) * 0.45)
    sc = 0.82 + 0.18 * clamp(eback(t, 0.0, 0.55))
    if t > tp:
        sc *= 1 + 0.08 * math.exp(-(t - tp) * 5) * math.sin((t - tp) * 25)
    glow_dot(fr, CX, 640, 150, PINK, alpha=0.35 * ein(t, tp - 0.1, 0.4), glow=0.6, glow_r=90)
    block(fr, CX - 30, 650, 520, 190, col, alpha=0.65 + 0.35 * ein(t, 0, 0.3), scale=sc)
    times = [0.06 + k * 0.035 for k in range(7)]
    ktext(fr, "America once forced margarine to be dyed", XB(84), WHITE, CX, 1040, t, times=times, maxw=900, lh=100, dur=0.3)
    p = eback(t, 0.35, 0.5)
    stext(fr, "PINK.", XB(190), PINK, CX, 1330, alpha=ein(t, 0.3, 0.25), dy=(1 - clamp(p)) * 30)

def v_joke(fr, t, s0, s1):
    p = eback(t, s0 + 0.1, 0.5)
    stext(fr, "Not a joke.", XB(110), WHITE, CX, 820, alpha=ein(t, s0 + 0.05, 0.3), dy=(1 - clamp(p)) * 30)
    tl = T(1, "late")
    ktext(fr, "Late 1800s", MD(56), DIM, CX, 1020, t, tl - 0.05)
    # law document
    a = ein(t, tl, 0.4)
    fr.rrect_outline(CX - 120, 1140, CX + 120, 1440, 16, WHITE, 4, alpha=a)
    for k in range(5):
        fr.line(CX - 80, 1200 + k * 42, CX + (80 if k < 4 else 10), 1200 + k * 42, FAINT, 6, alpha=a)
    fr.circle(CX + 60, 1400, 22, fill=PINK, alpha=a)

def v_states(fr, t, s0, s1):
    rows = [("New Hampshire", T(1, "new")), ("Vermont", T(1, "vermont")), ("South Dakota", T(1, "south"))]
    for i, (name, t0) in enumerate(rows):
        y = 620 + i * 170
        a = ein(t, t0 - 0.05, 0.35)
        fr.circle(240, y, 22 * clamp(eback(t, t0 - 0.05, 0.45)), fill=PINK, alpha=a)
        ktext(fr, name, BD(72), WHITE, 300, y, t, t0 - 0.05, align="l", maxw=900)

def v_laws(fr, t, s0, s1):
    tp = T(1, "passed")
    ktext(fr, "passed", MD(56), DIM, CX, 600, t, tp - 0.05)
    p = eback(t, T(1, "pink") - 0.1, 0.5)
    stext(fr, "Pink margarine", XB(100), PINK, CX, 780, alpha=ein(t, T(1, "pink") - 0.1, 0.3), dy=(1 - clamp(p)) * 24)
    stext(fr, "laws.", XB(100), WHITE, CX, 910, alpha=ein(t, T(1, "laws") - 0.1, 0.3))
    block(fr, CX - 20, 1250, 440, 165, PINK, alpha=ein(t, T(1, "margarine") - 0.1, 0.4), scale=0.85 + 0.15 * clamp(eback(t, T(1, "margarine") - 0.1, 0.5)))

def v_why(fr, t, s0, s1):
    p = eback(t, s0 + 0.1, 0.45)
    stext(fr, "Why?", XB(150), WHITE, CX, 560, alpha=ein(t, s0 + 0.1, 0.25), dy=(1 - clamp(p)) * 30)
    tn = T(2, "naturally")
    block(fr, CX - 30, 960, 480, 180, WHITE, alpha=ein(t, T(2, "margarine") - 0.1, 0.4), scale=0.8 + 0.2 * clamp(eback(t, T(2, "margarine") - 0.1, 0.5)))
    ktext(fr, "Margarine is naturally white.", BD(70), WHITE, CX, 1300, t, times=[T(2, "margarine"), T(2, "is"), tn, T(2, "white")], maxw=900)

def v_beef(fr, t, s0, s1):
    tb = T(2, "beef")
    p = eback(t, tb - 0.1, 0.5)
    stext(fr, "Beef fat", XB(130), WHITE, CX, 640, alpha=ein(t, tb - 0.1, 0.3), dy=(1 - clamp(p)) * 30)
    tn = T(2, "napoleon")
    tz = T(2, "prize")
    crown(fr, CX, 960, 120 * (0.7 + 0.3 * clamp(eback(t, tz - 0.1, 0.5))), WHITE, alpha=ein(t, tz - 0.1, 0.35))
    ktext(fr, "A prize from Napoleon III", BD(64), WHITE, CX, 1220, t, times=[tz - 0.4, tz, tz + 0.15, tn, tn + 0.3], maxw=900)
    stext(fr, "France, 1869", MD(46), DIM, CX, 1360, alpha=ein(t, tn + 0.3, 0.4))

def v_terrified(fr, t, s0, s1):
    ktext(fr, "Dairy farmers were terrified", BD(70), WHITE, CX, 560, t, times=[T(3, "dairy"), T(3, "farmers"), T(3, "were"), T(3, "terrified")], maxw=900)
    tm = T(3, "mistake")
    a = ein(t, T(3, "people") - 0.1, 0.4)
    block(fr, CX - 270, 950, 250, 105, WHITE, alpha=a)
    stext(fr, "Margarine", SB(42), DIM, CX - 260, 1080, alpha=a)
    tb = T(3, "butter")
    b = ein(t, tb - 0.15, 0.4)
    block(fr, CX + 250, 950, 250, 105, YELLOW, alpha=b)
    stext(fr, "Butter", SB(42), DIM, CX + 265, 1080, alpha=b)
    q = eback(t, tm, 0.5)
    stext(fr, "=?", XB(110), WHITE, CX, 950, alpha=ein(t, tm, 0.3), dy=(1 - clamp(q)) * 20)
    ktext(fr, "Mistaken for butter", MD(52), DIM, CX, 1300, t, tm)

def v_insane(fr, t, s0, s1):
    p = eback(t, s0 + 0.1, 0.5)
    sc = 1 + 0.03 * math.sin(t * 9) * ein(t, s0, 0.3) * fout(t, T(4, "butter's") - 0.2, 0.3)
    ktext(fr, "But here's the insane part.", XB(104), WHITE, CX, 900, t, times=[T(4, "but"), T(4, "here's"), T(4, "the"), T(4, "insane"), T(4, "part")], maxw=880, lh=110)

def v_notbutter(fr, t, s0, s1):
    tb = T(4, "butter's")
    block(fr, CX - 30, 820, 420, 160, YELLOW, alpha=ein(t, tb - 0.1, 0.4), scale=0.8 + 0.2 * clamp(eback(t, tb - 0.1, 0.5)))
    ktext(fr, "Butter's yellow isn't butter.", XB(80), YELLOW, CX, 1200, t, times=[tb, T(4, "yellow"), T(4, "isn't"), T(4, "butter")], maxw=900)

def v_carotene(fr, t, s0, s1):
    tb = T(5, "beta")
    p = eback(t, tb - 0.1, 0.5)
    stext(fr, "Beta carotene", XB(104), YELLOW, CX, 560, alpha=ein(t, tb - 0.1, 0.3), dy=(1 - clamp(p)) * 26)
    tg = T(5, "grass")
    tor = T(5, "orange")
    ktext(fr, "the orange pigment in fresh grass", MD(50), DIM, CX, 700, t, tor - 0.3, stagger=0.09)
    for k in range(11):
        bx = 220 + k * 64
        h = 260 + 90 * math.sin(k * 1.7)
        a = ein(t, tor - 0.2 + k * 0.04, 0.4)
        sway = 18 * math.sin(t * 2 + k)
        blade(fr, bx, 1400, h * a, sway + (k % 3 - 1) * 20, WHITE, alpha=a * 0.85)
    for k in range(18):
        a = ein(t, tg + k * 0.04, 0.3)
        x = 230 + (k * 137) % 620
        y = 1330 - (k * 71) % 220
        fr.circle(x, y + 6 * math.sin(t * 3 + k), 12, fill=YELLOW, alpha=a)

def v_cows(fr, t, s0, s1):
    tc = T(5, "cows")
    ktext(fr, "Cows store it in their fat", BD(70), WHITE, CX, 520, t, times=[tc, T(5, "store"), T(5, "it", 1), T(5, "in", 1), T(5, "their"), T(5, "fat")], maxw=900)
    nodes = [(CX, 820, "Grass", tc - 0.1), (CX, 1120, "Cow fat", T(5, "fat") - 0.1), (CX, 1420, "Cream", T(5, "cream") - 0.2)]
    for i, (x, y, lab, t0) in enumerate(nodes):
        a = ein(t, t0, 0.35)
        fr.circle(x, y, 70, outline=WHITE, width=5, alpha=a)
        stext(fr, lab, SB(42), WHITE, x + 230, y, alpha=a, align="c")
        if i > 0:
            arrow(fr, x, nodes[i - 1][1] + 85, x, y - 85, FAINT, 6, 20, alpha=a)
    # yellow dots flowing down
    for k in range(10):
        ph = ((t - tc) * 0.55 + k / 10) % 1.0
        y = 820 + ph * 600
        reach = 820 + 600 * clamp((t - tc) / 2.6)
        if t > tc and y <= reach:
            fr.circle(CX + 26 * math.sin(k * 2.3), y, 13, fill=YELLOW, alpha=0.95)

def v_goats(fr, t, s0, s1):
    tg = T(6, "goats")
    ktext(fr, "Goats turn it into colorless vitamin A", BD(66), WHITE, CX, 520, t, times=[tg, T(6, "turn"), T(6, "it"), T(6, "into"), T(6, "colorless"), T(6, "vitamin"), T(6, "a")], maxw=900, lh=82)
    a = ein(t, tg, 0.35)
    fr.circle(CX, 1050, 110, outline=WHITE, width=6, alpha=a)
    stext(fr, "Goat", SB(44), WHITE, CX, 1050, alpha=a)
    for k in range(9):
        ph = ((t - tg) * 0.6 + k / 9) % 1.0
        y = 760 + ph * 620
        if t < tg + 0.2:
            continue
        if y < 920:
            fr.circle(CX - 40 + (k % 3) * 40, y, 13, fill=YELLOW, alpha=a)
        elif y > 1180:
            fr.circle(CX - 40 + (k % 3) * 40, y, 13, outline=WHITE, width=3, alpha=a * ein(t, T(6, "colorless"), 0.3))
    stext(fr, "vitamin A: no color", MD(44), DIM, CX, 1460, alpha=ein(t, T(6, "vitamin"), 0.4))

def v_snow(fr, t, s0, s1):
    ts = T(6, "snow")
    block(fr, CX - 30, 820, 500, 190, WHITE, alpha=ein(t, s0 + 0.05, 0.35), scale=0.85 + 0.15 * clamp(eback(t, s0 + 0.05, 0.5)))
    glow_dot(fr, CX, 820, 120, WHITE, alpha=0.25 * ein(t, ts, 0.4), glow=0.5, glow_r=80)
    ktext(fr, "Goat butter:", MD(56), DIM, CX, 1160, t, s0 + 0.1)
    p = eback(t, ts - 0.1, 0.5)
    stext(fr, "snow white.", XB(120), WHITE, CX, 1320, alpha=ein(t, ts - 0.1, 0.3), dy=(1 - clamp(p)) * 26)

def v_same(fr, t, s0, s1):
    c = 7
    ktext(fr, "Same grass.", BD(74), WHITE, CX, 480, t, times=[T(c, "same", 1), T(c, "grass")])
    ktext(fr, "Same field.", BD(74), WHITE, CX, 590, t, times=[T(c, "same", 2), T(c, "field")])
    for k in range(13):
        bx = 170 + k * 62
        blade(fr, bx, 860, 140 + 40 * math.sin(k * 1.3), 15 * math.sin(t * 2 + k), WHITE, alpha=0.6 * ein(t, s0, 0.4))
    tc = T(c, "completely")
    a = ein(t, tc - 0.1, 0.35)
    block(fr, CX - 230, 1150, 300, 120, YELLOW, alpha=a)
    block(fr, CX + 210, 1150, 300, 120, WHITE, alpha=a)
    stext(fr, "Cow", SB(44), DIM, CX - 220, 1290, alpha=a)
    stext(fr, "Goat", SB(44), DIM, CX + 220, 1290, alpha=a)
    ktext(fr, "Completely different color.", XB(66), WHITE, CX, 1480, t, times=[tc, T(c, "different"), T(c, "color")], maxw=900)

def v_worse(fr, t, s0, s1):
    c = 8
    p = eback(t, s0 + 0.08, 0.45)
    tw = T(c, "winter", 1)
    stext(fr, "And it gets worse.", XB(104), WHITE, CX, 900, alpha=ein(t, s0 + 0.05, 0.25), dy=(1 - clamp(p)) * 30)
    fr.line(CX - 300 * ein(t, T(c, "worse"), 0.4), 1010, CX + 300 * ein(t, T(c, "worse"), 0.4), 1010, YELLOW, 8, alpha=ein(t, T(c, "worse"), 0.2))

def v_winter(fr, t, s0, s1):
    c = 8
    tw = T(c, "winter", 1)
    a = ein(t, tw - 0.05, 0.35)
    stext(fr, "Winter cows ate hay", BD(66), WHITE, CX, 720, alpha=a, dy=(1 - a) * 20)
    tp = T(c, "pale")
    col = mixcol(YELLOW, CREAM, ein(t, T(c, "winter", 2), 1.0))
    block(fr, CX - 30, 1080, 460, 175, col, alpha=ein(t, T(c, "winter", 2) - 0.2, 0.35))
    ktext(fr, "Winter butter: pale", MD(56), DIM, CX, 1360, t, tp - 0.3)

def v_dyed(fr, t, s0, s1):
    c = 9
    ktext(fr, "Butter makers dyed their own butter", BD(68), WHITE, CX, 500, t, times=[T(c, "butter", 1), T(c, "makers"), T(c, "dyed"), T(c, "their"), T(c, "own"), T(c, "butter", 2)], maxw=900, lh=84)
    ta = T(c, "annatto")
    col = mixcol(CREAM, YELLOW, ein(t, T(c, "yellow") - 0.1, 0.8))
    block(fr, CX - 30, 1150, 460, 175, col, alpha=ein(t, s0, 0.3))
    for k in range(6):
        t0 = T(c, "yellow") - 0.3 + k * 0.12
        ph = clamp((t - t0) / 0.6)
        if 0 < ph < 1:
            fr.circle(CX - 150 + k * 60, 780 + ph * 320, 14, fill=YELLOW, alpha=1 - ph * 0.6)
    stext(fr, "with annatto seeds", MD(50), DIM, CX, 1420, alpha=ein(t, ta - 0.1, 0.4))

def v_fraud(fr, t, s0, s1):
    c = 9
    tf = T(c, "fraud")
    p = eback(t, tf - 0.1, 0.45)
    s = 1 + 0.6 * (1 - clamp(ein(t, tf - 0.1, 0.25)))
    stext(fr, "Then cried", BD(70), WHITE, CX, 560, alpha=ein(t, s0 + 0.05, 0.3))
    stext(fr, "FRAUD", XB(int(170 * s)), WHITE, CX, 760, alpha=ein(t, tf - 0.1, 0.2))
    fr.rrect_outline(CX - 330, 640, CX + 330, 880, 20, WHITE, 6, alpha=ein(t, tf, 0.2))
    tm = T(c, "margarine")
    block(fr, CX - 30, 1200, 440, 165, YELLOW, alpha=ein(t, tm - 0.1, 0.35))
    ktext(fr, "when margarine did the same thing", MD(50), DIM, CX, 1450, t, tm - 0.1, stagger=0.1)

def v_fake(fr, t, s0, s1):
    c = 10
    a = ein(t, s0 + 0.05, 0.3)
    sh = 40 * math.sin(t * 14) * ein(t, T(c, "fighting"), 0.2) * fout(t, T(c, "fighting") + 0.9, 0.3)
    block(fr, CX - 270 + sh, 900, 250, 105, YELLOW, alpha=a)
    block(fr, CX + 250 - sh, 900, 250, 105, YELLOW, alpha=a)
    stext(fr, "Butter", SB(44), DIM, CX - 260, 1040, alpha=a)
    stext(fr, "Margarine", SB(44), DIM, CX + 265, 1040, alpha=a)
    stext(fr, "vs", XB(70), WHITE, CX, 900, alpha=ein(t, T(c, "fighting"), 0.3))
    ktext(fr, "Fake yellow, fighting fake yellow.", XB(78), WHITE, CX, 1320, t, times=[T(c, "fake", 1), T(c, "yellow", 1), T(c, "fighting"), T(c, "fake", 2), T(c, "yellow", 2)], maxw=900, lh=96)

def v_court(fr, t, s0, s1):
    c = 11
    ktext(fr, "The Supreme Court", BD(74), WHITE, CX, 520, t, times=[T(c, "the"), T(c, "supreme"), T(c, "court")])
    ts = T(c, "struck")
    tpk = T(c, "pink")
    a = ein(t, tpk - 0.2, 0.35)
    block(fr, CX - 30, 880, 440, 165, PINK, alpha=a)
    sp = ein(t, tpk + 0.15, 0.35)
    fr.line(CX - 300, 1010, CX - 300 + 600 * sp, 760, WHITE, 14, alpha=sp)
    stext(fr, "struck down", SB(52), DIM, CX, 1120, alpha=ein(t, ts - 0.1, 0.35))
    te = T(c, "eighteen")
    p = eback(t, te - 0.1, 0.5)
    yr = int(round(lerp(1880, 1898, ein(t, te - 0.1, T(c, "eight", 1) - te))))
    stext(fr, str(yr), XB(200), WHITE, CX, 1380, alpha=ein(t, te - 0.15, 0.25), dy=(1 - clamp(p)) * 26, tnum=True)

def v_banned(fr, t, s0, s1):
    c = 12
    ktext(fr, "But yellow margarine stayed banned", BD(70), WHITE, CX, 600, t, times=[T(c, "but"), T(c, "yellow"), T(c, "margarine", 1), T(c, "stayed"), T(c, "banned")], maxw=880, lh=86)
    tb = T(c, "banned")
    a = ein(t, T(c, "yellow") - 0.1, 0.35)
    block(fr, CX - 30, 1080, 440, 165, YELLOW, alpha=a)
    b = ein(t, tb - 0.05, 0.3)
    fr.circle(CX, 1080, 230, outline=WHITE, width=16, alpha=b)
    fr.line(CX - 163, 1243, CX + 163, 917, WHITE, 16, alpha=b)
    ktext(fr, "for decades.", XB(80), WHITE, CX, 1440, t, T(c, "decades") - 0.1)

def v_wisconsin(fr, t, s0, s1):
    c = 12
    tw = T(c, "wisconsin")
    ktext(fr, "Wisconsin held out until", BD(68), WHITE, CX, 640, t, times=[tw, T(c, "held"), T(c, "out"), T(c, "until")], maxw=900)
    tn = T(c, "nineteen")
    ts7 = T(c, "seven", end=True)
    yr = int(round(lerp(1898, 1967, ein(t, tn - 0.2, T(c, "seven") - tn + 0.1))))
    p = eback(t, tn - 0.2, 0.5)
    stext(fr, str(yr), XB(240), YELLOW, CX, 1020, alpha=ein(t, tn - 0.25, 0.25), dy=(1 - clamp(p)) * 30, tnum=True)
    stext(fr, "the last state to give in", MD(46), DIM, CX, 1250, alpha=ein(t, ts7, 0.4))

def v_capsule(fr, t, s0, s1):
    c = 12
    tf = T(c, "families")
    ktext(fr, "Families squeezed in a dye capsule", BD(66), WHITE, CX, 500, t, times=[tf, T(c, "squeezed"), T(c, "into") , T(c, "a"), T(c, "dye"), T(c, "capsule")], maxw=900, lh=82)
    tq = T(c, "squeezed")
    tc = T(c, "capsule")
    # bag outline
    a = ein(t, s0 + 0.05, 0.35)
    fr.rrect_outline(CX - 280, 830, CX + 280, 1330, 60, WHITE, 5, alpha=a)
    spread = ein(t, tc + 0.3, 1.4)
    col = mixcol(WHITE, YELLOW, spread)
    fr.rect(CX - 230, 1000, CX + 230, 1280, col, alpha=a, radius=40)
    # capsule
    cp = ein(t, tc - 0.2, 0.35)
    if spread < 0.5:
        fr.rect(CX - 50, 900 + 40 * spread, CX + 50, 950 + 40 * spread, YELLOW, alpha=cp * (1 - spread * 2), radius=25)
    # squeezing hands as arrows
    sq = 20 * math.sin(t * 8) * ein(t, tq, 0.2)
    arrow(fr, CX - 470 + sq, 1140, CX - 300 + sq, 1140, DIM, 8, 26, alpha=ein(t, tq, 0.3))
    arrow(fr, CX + 470 - sq, 1140, CX + 300 - sq, 1140, DIM, 8, 26, alpha=ein(t, tq, 0.3))
    ktext(fr, "and kneaded it yellow at home", MD(48), DIM, CX, 1460, t, T(c, "white") - 0.1, stagger=0.08)

def v_loop(fr, t, s0, s1):
    c = 13
    ws = CHW[c]
    ktext(fr, "So next time someone says real butter is naturally yellow,", BD(70), WHITE, CX, 760, t, times=[w["s"] for w in ws[:10]], maxw=900, lh=88)

def v_tell(fr, t, s0, s1):
    c = 13
    tt = T(c, "tell")
    p = eback(t, tt - 0.1, 0.5)
    stext(fr, "tell them:", XB(150), YELLOW, CX, 900, alpha=ein(t, tt - 0.1, 0.3), dy=(1 - clamp(p)) * 26)

def v_follow(fr, t, s0, s1):
    c = 14
    ws = CHW[c]
    ktext(fr, "Follow for one unhinged fact every single day.", XB(88), WHITE, CX, 760, t, times=[w["s"] for w in ws], maxw=900, lh=106)
    a = ein(t, T(c, "follow") + 0.1, 0.4)
    sc = 0.85 + 0.15 * clamp(eback(t, T(c, "follow") + 0.1, 0.55))
    pul = 1 + 0.03 * math.sin(t * 4) * ein(t, ws[-1]["e"], 0.3)
    s = sc * pul
    w2, h2 = 300 * s, 70 * s
    cy = 1260
    fr.rrect_outline(CX - w2, cy - h2, CX + w2, cy + h2, h2, WHITE, 6, alpha=a)
    px = CX - w2 + 85 * s
    fr.line(px - 26 * s, cy, px + 26 * s, cy, WHITE, 8, alpha=a)
    fr.line(px, cy - 26 * s, px, cy + 26 * s, WHITE, 8, alpha=a)
    stext(fr, "FOLLOW", XB(int(72 * s)), WHITE, CX + 40 * s, cy, alpha=a)

# (scene fn, start time). Splits inside long chunks keep every scene under 4 s.
SC = [
    (v_hook, 0.0),
    (v_joke, boundary(1)),
    (v_states, T(1, "new") - 0.15),
    (v_laws, T(1, "passed") - 0.12),
    (v_why, boundary(2)),
    (v_beef, T(2, "it", 1) - 0.25),
    (v_terrified, boundary(3)),
    (v_insane, boundary(4)),
    (v_notbutter, T(4, "butter's") - 0.2),
    (v_carotene, boundary(5)),
    (v_cows, T(5, "cows") - 0.3),
    (v_goats, boundary(6)),
    (v_snow, T(6, "so") - 0.2),
    (v_same, boundary(7)),
    (v_worse, boundary(8)),
    (v_winter, T(8, "winter", 1) - 0.2),
    (v_dyed, boundary(9)),
    (v_fraud, T(9, "then") - 0.15),
    (v_fake, boundary(10)),
    (v_court, boundary(11)),
    (v_banned, boundary(12)),
    (v_wisconsin, T(12, "wisconsin") - 0.3),
    (v_capsule, T(12, "so") - 0.12),
    (v_loop, boundary(13)),
    (v_tell, T(13, "tell") - 0.2),
    (v_follow, boundary(14)),
]
STARTS = [s for _, s in SC]
ENDS = STARTS[1:] + [TOTAL + 1]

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
    f = scene_fade(t, s1) if i < len(SC) - 1 else 1.0   # follow card held to last frame
    return fr.render(f)

# ============ CLI =====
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

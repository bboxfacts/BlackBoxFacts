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
ACC = (155, 235, 70)  # toxic green: the bacterium, its spores, its toxin

AUDIO_END = 70.008163        # <-- replace with your audio's real duration (seconds)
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

# ============================================================ SCENES: tetanus =====
import random
RUSTC = (120, 96, 84)   # dim warm grey for rust texture (not an accent; kept desaturated)

def W_(c, key, occ=1):
    return T(c, key, occ)

def rot(pts, cx, cy, ang):
    a = math.radians(ang); ca, sa = math.cos(a), math.sin(a)
    return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]

def nail(fr, cx, cy, L=700, ang=0.0, alpha=1.0, color=WHITE, rust=0.0, seed=3):
    """Nail along local x axis, head at -L/2, point at +L/2."""
    if alpha <= 0.004:
        return
    sw = L * 0.045
    hw, hh = L * 0.03, L * 0.13
    x0 = -L / 2
    head = [(x0, -hh), (x0 + hw, -hh), (x0 + hw, hh), (x0, hh)]
    shaft = [(x0 + hw, -sw / 2), (L / 2 - L * 0.12, -sw / 2), (L / 2, 0), (L / 2 - L * 0.12, sw / 2), (x0 + hw, sw / 2)]
    fr.poly(rot(head, cx, cy, ang), color, alpha)
    fr.poly(rot(shaft, cx, cy, ang), color, alpha)
    if rust > 0:
        rnd = random.Random(seed)
        for k in range(26):
            u = rnd.uniform(-0.45, 0.35) * L
            v = rnd.uniform(-0.5, 0.5) * sw
            r = rnd.uniform(0.25, 0.6) * sw
            (px, py), = rot([(u, v)], cx, cy, ang)
            fr.circle(px, py, r, fill=RUSTC, alpha=alpha * rust)

def spore(fr, x, y, r, alpha=1.0, glow=True, scale=1.0):
    if glow:
        glow_dot(fr, x, y, r, ACC, alpha=alpha, glow=0.5, glow_r=int(r * 1.2) + 6, scale=scale)
    else:
        fr.circle(x, y, r * scale, fill=ACC, alpha=alpha)

def bacterium(fr, cx, cy, L=520, ang=0.0, alpha=1.0, spore_a=1.0):
    """Clostridium tetani: a rod with a round terminal spore (drumstick)."""
    if alpha <= 0.004:
        return
    w = L * 0.16
    pts = []
    N = 16
    for i in range(N + 1):
        a = math.pi / 2 + math.pi * i / N
        pts.append((-L / 2 + w / 2 + w / 2 * math.cos(a), w / 2 * math.sin(a)))
    pts = [(x, -y) for x, y in pts]
    body = [(-L / 2 + w / 2, -w / 2), (L / 2 - w, -w / 2), (L / 2 - w, w / 2), (-L / 2 + w / 2, w / 2)]
    fr.poly(rot(body, cx, cy, ang), ACC, alpha * 0.85)
    (lx, ly), = rot([(-L / 2 + w / 2, 0)], cx, cy, ang)
    fr.circle(lx, ly, w / 2, fill=ACC, alpha=alpha * 0.85)
    (sx, sy), = rot([(L / 2 - w * 0.75, 0)], cx, cy, ang)
    fr.circle(sx, sy, w * 0.78, fill=ACC, alpha=alpha)
    fr.circle(sx, sy, w * 0.78, outline=WHITE, width=5, alpha=alpha * spore_a)

def muscle(fr, cx, cy, L, thick, alpha=1.0, color=WHITE, outline=False):
    pts_t, pts_b = [], []
    N = 24
    for i in range(N + 1):
        u = i / N
        x = cx - L / 2 + L * u
        h = thick / 2 * (math.sin(math.pi * u) ** 0.8) + 6
        pts_t.append((x, cy - h)); pts_b.append((x, cy + h))
    fr.poly(pts_t + pts_b[::-1], color, alpha)
    fr.line(cx - L / 2 - 60, cy, cx - L / 2 + 4, cy, color, 10, alpha)
    fr.line(cx + L / 2 - 4, cy, cx + L / 2 + 60, cy, color, 10, alpha)

def padlock(fr, cx, cy, s, alpha=1.0, closed=1.0, color=WHITE):
    fr.rect(cx - 90 * s, cy - 10 * s, cx + 90 * s, cy + 140 * s, color, alpha, radius=18 * s)
    lift = (1 - closed) * 50 * s
    fr.arc(cx, cy - 10 * s - lift, 62 * s, -90, 90, color, width=22 * s, alpha=alpha)
    fr.line(cx - 62 * s, cy - 10 * s - lift, cx - 62 * s, cy + 5 * s - lift * 0, color, 22 * s, alpha, cap=False)
    fr.line(cx + 62 * s, cy - 10 * s - lift, cx + 62 * s, cy + 5 * s, color, 22 * s, alpha, cap=False)
    fr.circle(cx, cy + 55 * s, 16 * s, fill=BLACK, alpha=alpha)
    fr.rect(cx - 6 * s, cy + 55 * s, cx + 6 * s, cy + 95 * s, BLACK, alpha)

def cross(fr, cx, cy, r, p, color=WHITE, width=14):
    if p <= 0:
        return
    a = clamp(p * 2); b = clamp(p * 2 - 1)
    fr.line(cx - r, cy - r, lerp(cx - r, cx + r, a), lerp(cy - r, cy + r, a), color, width)
    if b > 0:
        fr.line(cx + r, cy - r, lerp(cx + r, cx - r, b), lerp(cy - r, cy + r, b), color, width)

def times_for(c, text):
    """Per-word start times for kinetic text matching chunk c's words in order."""
    ws = CHW[c]
    keys = [_n(w) for w in text.split()]
    out, j = [], 0
    for k in keys:
        while j < len(ws) and _n(ws[j]["text"]) != k:
            j += 1
        out.append(ws[j]["s"] if j < len(ws) else (out[-1] if out else 0))
        j = min(j + 1, len(ws))
    return out

SPOTS = [(random.Random(i).uniform(120, 960), random.Random(i * 7 + 1).uniform(300, 1650)) for i in range(60)]

# ---------------------------------------------------------------- scenes
def s_hook(fr, t, s0, s1):
    # Frame 0: nail already on screen, "RUST" already landing.
    zoom = 1.0 + 0.04 * t
    nail(fr, CX, 560, L=780 * zoom, ang=-18, alpha=1.0, color=WHITE, rust=1.0)
    tm = times_for(0, "Rust has never given anyone tetanus.")
    tm[0] = -0.5
    ktext(fr, "Rust has never given anyone tetanus.", XB(92), WHITE, CX, 1010, t, times=tm, maxw=940, lh=108, dur=0.3)
    # dirt specks swarm onto the nail at "dirt"
    td = T(0, "dirt")
    rnd = random.Random(11)
    for k in range(34):
        u = rnd.uniform(-0.42, 0.42) * 780 * zoom
        v = rnd.uniform(-1.5, 1.5) * 20
        (px, py), = rot([(u, v)], CX, 560, -18)
        sx, sy = rnd.uniform(0, W), rnd.uniform(1500, 1900)
        p = eio(t, td - 0.1 + k * 0.012, 0.7)
        if p > 0:
            spore(fr, lerp(sx, px, p), lerp(sy, py, p), 9, alpha=p, glow=False)
    tm2 = times_for(0, "The dirt on the nail does.")
    ktext(fr, "The dirt on the nail does.", XB(80), ACC, CX, 1330, t, times=tm2, maxw=940, lh=96, dur=0.3)
    cross(fr, CX - 330, 250, 0, 0)

def s_bacterium(fr, t, s0, s1):
    c = 1
    p = eback(t, s0 + 0.05, 0.6)
    bacterium(fr, CX, 700, L=560 * clamp(p, 0, 1.2), ang=-8 + 3 * math.sin(t * 1.5), alpha=ein(t, s0, 0.4))
    ktext(fr, "Tetanus comes from a bacterium", BD(64), WHITE, CX, 1080, t, times=times_for(c, "Tetanus comes from a bacterium"), maxw=900, lh=80)
    tc = T(c, "clostridium")
    stext(fr, "Clostridium tetani", XB(84), ACC, CX, 1290, alpha=ein(t, tc - 0.05, 0.35), dy=(1 - ein(t, tc - 0.05, 0.35)) * 20)
    stext(fr, "spore", MD(36), DIM, CX + 215, 560, alpha=ein(t, tc + 0.6, 0.4))
    arrow(fr, CX + 230, 585, CX + 205, 640, DIM, width=4, head=16, alpha=ein(t, tc + 0.6, 0.4))

def s_lives(fr, t, s0, s1):
    c = 1
    ktext(fr, "It lives in", BD(64), WHITE, CX, 420, t, s0 + 0.05)
    items = [("soil", T(c, "soil")), ("dust", T(c, "dust")), ("animal poop", T(c, "animal"))]
    for i, (lab, t0) in enumerate(items):
        y = 720 + i * 330
        a = ein(t, t0 - 0.08, 0.35)
        # little mound
        mx = CX - 170
        pts = [(mx - 120 + 240 * u / 20, y + 60 - 90 * math.sin(math.pi * u / 20) ** 0.7) for u in range(21)]
        fr.poly(pts + [(mx + 120, y + 60), (mx - 120, y + 60)], (60, 60, 60), a)
        rnd = random.Random(i + 5)
        for k in range(7):
            spore(fr, mx + rnd.uniform(-80, 80), y + 40 - rnd.uniform(0, 45), 8, alpha=a * ein(t, t0 + 0.15 + k * 0.04, 0.3), glow=False)
        stext(fr, lab, XB(76), WHITE, CX + 20, y + 15, alpha=a, align="l", dy=(1 - a) * 16)

def s_everywhere(fr, t, s0, s1):
    c = 2
    # a door in the middle; spores fill everything outside it
    dx0, dx1, dy0, dy1 = CX - 150, CX + 150, 620, 1180
    te = T(c, "everywhere")
    rnd = random.Random(42)
    for k in range(140):
        x, y = rnd.uniform(40, W - 40), rnd.uniform(260, 1500)
        if dx0 - 30 < x < dx1 + 30 and dy0 - 30 < y < dy1 + 30:
            continue
        a = ein(t, te - 0.2 + rnd.uniform(0, 1.0), 0.3)
        fr.circle(x, y, rnd.uniform(5, 10), fill=ACC, alpha=a * 0.8)
    fr.rect(dx0, dy0, dx1, dy1, BLACK, 1.0)
    fr.rrect_outline(dx0, dy0, dx1, dy1, 6, WHITE, 8, ein(t, s0, 0.3))
    fr.circle(dx1 - 50, (dy0 + dy1) / 2, 14, fill=WHITE, alpha=ein(t, s0, 0.3))
    ktext(fr, "Everywhere outside your front door.", XB(76), WHITE, CX, 1650, t, times=times_for(c, "everywhere outside your front door."), maxw=940, lh=90)

def s_years(fr, t, s0, s1):
    c = 3
    br = hold_pulse(t, 2.4, 0.85, 1.0)
    spore(fr, CX, 720, 120, alpha=ein(t, s0, 0.4) * br, scale=1.0)
    fr.circle(CX, 720, 150, outline=WHITE, width=10, alpha=ein(t, s0 + 0.1, 0.4))
    ty = T(c, "years")
    ktext(fr, "Its spores survive for", BD(62), WHITE, CX, 1070, t, s0 + 0.05, maxw=900)
    p = eback(t, ty - 0.1, 0.5)
    stext(fr, "YEARS", XB(170), ACC, CX, 1260, alpha=ein(t, ty - 0.1, 0.3), dy=(1 - clamp(p)) * 30)
    tw = T(c, "waiting")
    ktext(fr, "Just waiting.", MD(56), DIM, CX, 1470, t, times=times_for(c, "Just waiting."))
    # zzz-ish slow orbit dots
    for k in range(3):
        a = ((t * 0.5) + k / 3) % 1
        fr.circle(CX + 190 * math.cos(a * 2 * math.pi), 720 + 190 * math.sin(a * 2 * math.pi), 8, fill=DIM, alpha=ein(t, tw, 0.4))

def s_why(fr, t, s0, s1):
    c = 4
    nail(fr, CX, 760, L=760, ang=0, alpha=ein(t, s0, 0.3), rust=1.0)
    ktext(fr, "So why blame rust?", XB(100), WHITE, CX, 1180, t, times=times_for(c, "So why blame rust?"), maxw=900, lh=116)
    stext(fr, "?", XB(220), WHITE, CX, 420, alpha=ein(t, T(c, "rust") - 0.05, 0.3) * hold_pulse(t, 0.9, 0.7, 1.0))

def s_dirt(fr, t, s0, s1):
    c = 4
    gy = 1000
    fr.line(60, gy, W - 60, gy, DIM, 5, ein(t, s0, 0.3))
    rnd = random.Random(8)
    for k in range(60):
        fr.circle(rnd.uniform(60, W - 60), gy + rnd.uniform(15, 260), rnd.uniform(3, 7), fill=(80, 80, 80), alpha=ein(t, s0, 0.4))
    ts = T(c, "sitting")
    p = eio(t, s0 + 0.1, 0.9)
    nail(fr, CX, lerp(800, gy - 22, p), L=680, ang=lerp(-40, 4, p), alpha=1.0, rust=ein(t, T(c, "outside") - 0.2, 1.0))
    for k in range(18):
        x = CX + rnd.uniform(-330, 330); y = gy + rnd.uniform(-10, 120)
        fr.circle(x, y, 8, fill=ACC, alpha=ein(t, T(c, "dirt") - 0.1 + k * 0.03, 0.3) * 0.9)
    ktext(fr, "A rusty nail has usually been sitting outside in the dirt,", BD(62), WHITE, CX, 520, t,
          times=times_for(c, "A rusty nail has usually been sitting outside in the dirt,"), maxw=920, lh=78)

def s_rough(fr, t, s0, s1):
    c = 4
    # macro view: rough rust surface with pits; spores slip into the pits
    y0 = 900
    rnd = random.Random(21)
    pts = [(40, 1500)]
    pits = []
    x = 40
    while x < W - 40:
        h = rnd.uniform(-60, 40)
        pts.append((x, y0 + h))
        if h > 20:
            pits.append((x, y0 + h - 18))
        x += rnd.uniform(40, 80)
    pts.append((W - 40, y0)); pts.append((W - 40, 1500))
    fr.poly(pts, RUSTC, ein(t, s0, 0.3) * 0.9)
    tsp = T(c, "spores")
    for k, (px, py) in enumerate(pits):
        p = eio(t, tsp - 0.15 + k * 0.05, 0.7)
        if p > 0:
            spore(fr, px, lerp(py - 300, py, p), 13, alpha=p, glow=True)
    stext(fr, "RUST, MAGNIFIED", SB(36), DIM, CX, 1580, alpha=ein(t, s0 + 0.1, 0.3))
    ktext(fr, "All that rough rust gives spores places to hide.", XB(70), WHITE, CX, 470, t,
          times=times_for(c, "all that rough rust gives spores places to hide."), maxw=920, lh=86)

def s_others(fr, t, s0, s1):
    c = 5
    items = [("shiny clean nail", T(c, "shiny")), ("thorn", T(c, "thorn")), ("garden scratch", T(c, "garden"))]
    for i, (lab, t0) in enumerate(items):
        y = 560 + i * 360
        a = ein(t, t0 - 0.1, 0.35)
        ix = CX - 250
        if i == 0:
            nail(fr, ix, y, L=300, ang=-20, alpha=a)
        elif i == 1:
            fr.line(ix - 140, y + 40, ix + 140, y - 20, WHITE, 14, a)
            fr.poly([(ix - 40, y + 20), (ix - 10, y - 70), (ix + 10, y + 12)], WHITE, a)
            fr.poly([(ix + 50, y + 2), (ix + 100, y + 80), (ix + 70, y - 6)], WHITE, a)
        else:
            for k in range(3):
                fr.line(ix - 120 + k * 30, y - 60 + k * 30, ix + 100 + k * 30, y + 20 + k * 30, WHITE, 8, a)
        spore(fr, ix + 110, y - 70, 16, alpha=ein(t, t0 + 0.25, 0.3))
        stext(fr, lab, XB(64), WHITE, CX - 50, y, alpha=a, align="l", dy=(1 - a) * 14)
    tt = T(c, "too")
    ktext(fr, "can carry it too.", BD(64), ACC, CX, 1620, t, times=times_for(c, "can carry it too."))

def s_insane(fr, t, s0, s1):
    c = 6
    ti = T(c, "insane")
    p = eback(t, ti - 0.1, 0.45)
    pulse_rings(fr, CX, 960, t, ti, ACC, n=3, period=0.9, r0=120, r1=620, width=8)
    ktext(fr, "Now here's the", BD(70), WHITE, CX, 780, t, times=times_for(c, "Now here's the"))
    stext(fr, "INSANE", XB(int(200 * (0.7 + 0.3 * clamp(p)))), ACC, CX, 960, alpha=ein(t, ti - 0.12, 0.2))
    ktext(fr, "part.", BD(70), WHITE, CX, 1140, t, times=times_for(c, "part."))

def s_wound(fr, t, s0, s1):
    c = 7
    sy = 560  # skin surface
    a0 = ein(t, s0, 0.3)
    fr.rect(80, sy, W - 80, sy + 34, WHITE, a0)
    fr.rect(80, sy + 34, W - 80, 1500, (34, 34, 34), a0)
    # oxygen bubbles near surface fading with depth
    to = T(c, "oxygen")
    rnd = random.Random(5)
    for k in range(26):
        x = rnd.uniform(100, W - 100); y = sy + rnd.uniform(60, 860)
        dep = (y - sy) / 900
        fr.circle(x, y, 14, outline=WHITE, width=3, alpha=a0 * (1 - dep) ** 2 * 0.8)
    stext(fr, "O₂", SB(44), WHITE, W - 170, sy + 110, alpha=a0 * 0.9)
    stext(fr, "no oxygen", SB(44), DIM, W - 220, 1400, alpha=ein(t, to, 0.4))
    # puncture channel + spores pushed deep
    tp = T(c, "push")
    dp = eio(t, tp - 0.05, 1.4)
    depth = lerp(sy, 1300, dp)
    fr.poly([(CX - 26, sy), (CX + 26, sy), (CX + 4, depth), (CX - 4, depth)], BLACK, 1.0 if dp > 0 else 0)
    nail(fr, CX, depth - 330, L=700, ang=90, alpha=fout(t, T(c, "away"), 0.5))
    for k in range(5):
        spore(fr, CX + (k - 2) * 16, depth - 6 - abs(k - 2) * 10, 11, alpha=ein(t, tp, 0.3), glow=False)
    ktext(fr, "Push those spores deep into a wound, away from oxygen,", BD(58), WHITE, CX, 330, t,
          times=times_for(c, "Push those spores deep into a wound, away from oxygen,"), maxw=920, lh=72)

def s_toxin(fr, t, s0, s1):
    c = 7
    tw = T(c, "wake")
    p = ein(t, tw - 0.1, 0.6)
    bacterium(fr, CX, 760, L=lerp(160, 520, p), ang=lerp(0, -10, p), alpha=1.0, spore_a=1 - p)
    tt = T(c, "toxins")
    rnd = random.Random(9)
    for k in range(50):
        ang = rnd.uniform(0, 2 * math.pi); sp = rnd.uniform(200, 520)
        q = ((t - tt + 0.4) * 0.6 + k / 50) % 1 if t > tt - 0.4 else 0
        if q > 0:
            r = 120 + sp * q
            fr.circle(CX + r * math.cos(ang), 760 + r * math.sin(ang) * 0.9, 7, fill=ACC, alpha=(1 - q))
    ktext(fr, "They wake up and make", BD(62), WHITE, CX, 1180, t, times=times_for(c, "they wake up and make"), maxw=900)
    ktext(fr, "one of the deadliest toxins on Earth.", XB(80), ACC, CX, 1400, t,
          times=times_for(c, "one of the deadliest toxins on Earth."), maxw=940, lh=96)

def s_nerve(fr, t, s0, s1):
    c = 8
    # spinal cord: vertical column at top; nerve from wound (bottom) to cord
    a0 = ein(t, s0, 0.3)
    for k in range(6):
        fr.rect(CX - 70, 220 + k * 70, CX + 70, 270 + k * 70, WHITE, a0 * 0.9, radius=12)
    fr.rect(CX - 14, 220, CX + 14, 640, ACC, ein(t, T(c, "spinal"), 0.4), radius=8)
    stext(fr, "spinal cord", SB(40), DIM, CX + 120, 420, alpha=a0, align="l")
    path = [(CX, 640), (CX - 120, 820), (CX + 80, 1000), (CX - 60, 1200), (CX + 40, 1420)]
    for i in range(len(path) - 1):
        fr.line(*path[i], *path[i + 1], WHITE, 8, a0)
    stext(fr, "nerve", SB(40), DIM, CX + 130, 1110, alpha=a0, align="l")
    fr.circle(CX + 40, 1420, 20, fill=ACC, alpha=a0)
    # toxin dots crawl upward along the path
    tc = T(c, "crawls")
    segs = len(path) - 1
    for k in range(10):
        q = clamp((t - tc - k * 0.18) / 2.6)
        if q <= 0:
            continue
        pos = (1 - q) * segs
        i = min(int(pos), segs - 1); f = pos - i
        x = lerp(path[i][0], path[i + 1][0], f); y = lerp(path[i][1], path[i + 1][1], f)
        spore(fr, x, y, 12, alpha=1.0, glow=False)
    ktext(fr, "It crawls backwards up your nerves", XB(70), WHITE, CX, 1640, t,
          times=times_for(c, "It crawls backwards up your nerves"), maxw=940, lh=84)

def s_brakes(fr, t, s0, s1):
    c = 9
    ktext(fr, "It cuts the brakes.", XB(100), WHITE, CX, 520, t, times=times_for(c, "it cuts the brakes."), maxw=940, lh=116)
    # two wires: GO and RELAX; RELAX gets cut
    tcut = T(c, "cuts")
    y1, y2 = 900, 1200
    stext(fr, "GO", XB(54), WHITE, 130, y1, alpha=ein(t, s0, 0.3), align="l")
    stext(fr, "RELAX", XB(54), WHITE, 130, y2, alpha=ein(t, s0, 0.3), align="l")
    fr.line(340, y1, 980, y1, WHITE, 10, ein(t, s0, 0.3))
    gap = 80 * ein(t, tcut, 0.4)
    fr.line(340, y2, 660 - gap, y2, WHITE, 10, ein(t, s0, 0.3))
    fr.line(660 + gap, y2, 980, y2, DIM, 10, ein(t, s0, 0.3))
    # snipping toxin
    p = ein(t, tcut - 0.2, 0.3)
    spore(fr, 660, lerp(1000, y2, p), 26, alpha=p)
    # pulses on GO wire
    for k in range(3):
        q = ((t * 0.9) + k / 3) % 1
        fr.circle(lerp(340, 980, q), y1, 12, fill=WHITE, alpha=ein(t, s0, 0.3))

def s_signals(fr, t, s0, s1):
    c = 9
    ktext(fr, "The signals that tell your muscles to relax", BD(62), WHITE, CX, 450, t,
          times=times_for(c, "The signals that tell your muscles to relax"), maxw=900, lh=78)
    ts = T(c, "stop")
    muscle(fr, CX + 180, 1000, 360, 150, alpha=ein(t, s0, 0.3))
    # relax pulses travel then hit a wall
    for k in range(4):
        q = ((t - s0) * 0.8 + k / 4) % 1
        x = lerp(120, 560, q)
        fr.circle(x, 1000, 14, fill=WHITE, alpha=(1 - q) * 0.9 if t > ts else 0.9)
    fr.rect(590, 900, 610, 1100, ACC, ein(t, ts - 0.1, 0.3))
    ktext(fr, "stop getting through.", XB(90), ACC, CX, 1450, t, times=times_for(c, "stop getting through."), maxw=940, lh=104)

def s_clench(fr, t, s0, s1):
    c = 10
    tc = T(c, "clench")
    p = eio(t, tc - 0.1, 0.4)
    L = lerp(620, 380, p); th = lerp(140, 300, p)
    sh = 6 * math.sin(t * 60) * p
    muscle(fr, CX + sh, 880, L, th, alpha=1.0)
    ktext(fr, "Your muscles clench", XB(90), WHITE, CX, 1320, t, times=times_for(c, "So your muscles clench"[3:]), maxw=940, lh=104)
    ktext(fr, "and won't let go.", XB(90), ACC, CX, 1530, t, times=times_for(c, "and won't let go."), maxw=940)

def s_lockjaw(fr, t, s0, s1):
    c = 10
    tl = T(c, "locks")
    p = eback(t, tl - 0.1, 0.4)
    padlock(fr, CX, 640, 1.6, alpha=1.0, closed=clamp(p))
    ktext(fr, "Your jaw locks shut.", BD(70), WHITE, CX, 1080, t, times=times_for(c, "Your jaw locks shut."))
    tj = T(c, "lockjaw")
    q = eback(t, tj - 0.1, 0.5)
    stext(fr, "LOCKJAW", XB(int(170 * (0.7 + 0.3 * clamp(q)))), ACC, CX, 1350, alpha=ein(t, tj - 0.12, 0.25))

def s_weirder(fr, t, s0, s1):
    c = 11
    tw = T(c, "weirder")
    ktext(fr, "And it gets", BD(80), WHITE, CX, 820, t, times=times_for(c, "And it gets"))
    p = eback(t, tw - 0.1, 0.45)
    sk = 8 * math.sin(t * 9)
    stext(fr, "WEIRDER.", XB(int(190 * (0.7 + 0.3 * clamp(p)))), ACC, CX + sk, 1020, alpha=ein(t, tw - 0.12, 0.2))

def s_cousin(fr, t, s0, s1):
    c = 11
    ktext(fr, "Its closest cousin:", BD(66), WHITE, CX, 420, t, times=times_for(c, "Its closest cousin"))
    a = ein(t, s0, 0.3)
    bacterium(fr, CX - 230, 800, L=320, ang=-10, alpha=a)
    stext(fr, "tetanus", XB(56), ACC, CX - 230, 980, alpha=a)
    tb = T(c, "botulinum")
    b = ein(t, tb - 0.1, 0.4)
    stext(fr, "+", XB(90), DIM, CX, 800, alpha=b)
    # botulinum rod drawn white
    fr.rect(CX + 90, 770, CX + 370, 830, WHITE, b, radius=30)
    stext(fr, "botulinum", XB(56), WHITE, CX + 230, 980, alpha=b)
    tbx = T(c, "botox")
    stext(fr, "the stuff in Botox", BD(66), WHITE, CX, 1300, alpha=ein(t, tbx - 0.3, 0.35))
    pl = ein(t, tbx - 0.1, 0.3)
    fr.rrect_outline(CX - 200, 1420, CX + 200, 1510, 45, WHITE, 5, pl)
    stext(fr, "BOTOX", XB(54), WHITE, CX, 1465, alpha=pl)

def s_opposite(fr, t, s0, s1):
    c = 11
    to = T(c, "opposite")
    tl = T(c, "limp")
    ktext(fr, "The exact opposite.", XB(88), WHITE, CX, 400, t, times=times_for(c, "the exact opposite"), maxw=940)
    stext(fr, "TETANUS", XB(56), ACC, CX - 240, 680)
    stext(fr, "BOTULINUM", XB(56), WHITE, CX + 240, 680)
    fr.line(CX, 640, CX, 1450, FAINT, 4)
    sh = 5 * math.sin(t * 60)
    muscle(fr, CX - 240 + sh, 980, 230, 220, alpha=1.0)
    stext(fr, "locked tight", MD(44), DIM, CX - 240, 1250)
    p = ein(t, tl - 0.4, 0.6)
    # limp: droops
    pts_t, pts_b = [], []
    for i in range(25):
        u = i / 24
        x = CX + 240 - 170 + 340 * u
        sag = 170 * p * math.sin(math.pi * u)
        h = lerp(110, 40, p) * (math.sin(math.pi * u) ** 0.8) + 6
        pts_t.append((x, 980 + sag - h)); pts_b.append((x, 980 + sag + h))
    fr.poly(pts_t + pts_b[::-1], WHITE, 1.0)
    stext(fr, "goes limp", MD(44), DIM, CX + 240, 1250, alpha=ein(t, tl - 0.2, 0.4))
    ktext(fr, "makes muscles go limp.", BD(62), WHITE, CX, 1520, t, times=times_for(c, "makes muscles go limp."), maxw=940)

def s_shot(fr, t, s0, s1):
    c = 12
    a = ein(t, s0, 0.3)
    # syringe from shapes
    cx, cy = CX, 720
    fr.rrect_outline(cx - 260, cy - 60, cx + 160, cy + 60, 14, WHITE, 8, a)
    fr.rect(cx - 250, cy - 50, cx - 250 + 300 * ein(t, s0 + 0.2, 1.2), cy + 50, ACC, a * 0.0)
    fr.rect(cx - 250 + 80, cy - 50, cx + 150, cy + 50, (60, 60, 60), a)
    fr.line(cx - 340, cy, cx - 260, cy, WHITE, 14, a)
    fr.rect(cx - 360, cy - 70, cx - 340, cy + 70, WHITE, a)
    fr.line(cx + 160, cy, cx + 360, cy, WHITE, 6, a)
    for k in range(5):
        fr.line(cx - 150 + k * 60, cy - 60, cx - 150 + k * 60, cy - 30, WHITE, 4, a)
    ktext(fr, "That's what your tetanus shot is for.", XB(80), WHITE, CX, 1080, t,
          times=times_for(c, "That's what your tetanus shot is for."), maxw=940, lh=96)
    ktext(fr, "Because remember:", BD(66), ACC, CX, 1400, t, times=times_for(c, "Because remember:"))

def s_follow(fr, t, s0, s1):
    c = 13
    ktext(fr, "Follow for a daily fact you'll never unlearn.", XB(92), WHITE, CX, 760, t,
          times=times_for(c, "Follow for a daily fact you'll never unlearn."), maxw=920, lh=110, dur=0.35)
    tf = T(c, "follow")
    p = eback(t, tf + 0.3, 0.5)
    a = ein(t, tf + 0.2, 0.3)
    sc = (0.8 + 0.2 * clamp(p)) * (hold_pulse(t, 1.4, 0.97, 1.03) if t > tf + 1 else 1)
    pw, ph = 230 * sc, 62 * sc
    py = 1240
    fr.rrect_outline(CX - pw, py - ph, CX + pw, py + ph, ph, WHITE, 7, a)
    px = CX - pw + 70 * sc
    fr.line(px - 22 * sc, py, px + 22 * sc, py, WHITE, 8, a)
    fr.line(px, py - 22 * sc, px, py + 22 * sc, WHITE, 8, a)
    stext(fr, "FOLLOW", XB(int(64 * sc)), WHITE, CX + 30 * sc, py, alpha=a)

# (function, start time in seconds)
SC = [
    (s_hook, 0.0),
    (s_bacterium, boundary(1)),
    (s_lives, T(1, "and") - 0.25),
    (s_everywhere, boundary(2)),
    (s_years, boundary(3)),
    (s_why, boundary(4)),
    (s_dirt, T(4, "a") - 0.3),
    (s_rough, T(4, "and", 1) - 0.2),
    (s_others, boundary(5)),
    (s_insane, boundary(6)),
    (s_wound, boundary(7)),
    (s_toxin, T(7, "and", 1) - 0.25),
    (s_nerve, boundary(8)),
    (s_brakes, boundary(9)),
    (s_signals, T(9, "the", 2) - 0.3),
    (s_clench, boundary(10)),
    (s_lockjaw, T(10, "your", 2) - 0.3),
    (s_weirder, boundary(11)),
    (s_cousin, T(11, "its") - 0.3),
    (s_opposite, T(11, "which") - 0.3),
    (s_shot, boundary(12)),
    (s_follow, boundary(13)),
]
STARTS = [s for _, s in SC]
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
    f = clamp((s1 - t) / 0.18) if i < len(SC) - 1 else 1.0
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

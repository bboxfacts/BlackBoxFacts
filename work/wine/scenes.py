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
        fx = lerp(220, 860, ein(t, tr + 0.2, 2.6))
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
        stext(fr, f"{abv}% alcohol", SB(46), WHITE if i else DIM, x, 1010, alpha=ein(t, T(c, "alcohol") - 0.2 + i * 0.15, 0.3))
    ktext(fr, "More legs = more alcohol.", XB(78), WHITE, CX, 1250, t, times=[T(c, "more"), T(c, "legs"), T(c, "means"), T(c, "more", 2), T(c, "alcohol")], maxw=900)
    pt = ein(t, T(c, "that's") - 0.05, 0.3)
    stext(fr, "That's it.", BD(70), DIM, CX, 1440, alpha=pt, dy=(1 - pt) * 16)

def v_loop(fr, t, s0, s1):
    c = 16
    a = ein(t, s0, 0.4)
    glass(fr, CX, 640, 200, t, alpha=a, level=0.6, tilt=0.12 * math.sin((t - s0) * 6), ntears=6, film=1)
    pn = ein(t, T(c, "nice") - 0.1, 0.35)
    bx0, by0, bx1, by1 = CX - 300, 1000, CX + 300, 1200
    fr.rrect_outline(bx0, by0, bx1, by1, 60, WHITE, 5, pn)
    fr.poly([(CX - 60, by0), (CX - 10, by0), (CX - 70, by0 - 60)], WHITE, pn)
    stext(fr, "\u201cNice legs.\u201d", XB(80), WINE, CX, 1100, alpha=pn)
    ktext(fr, "Tell them:", XB(96), WHITE, CX, 1420, t, times=[T(c, "tell"), T(c, "them")])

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

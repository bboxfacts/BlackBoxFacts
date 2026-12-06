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

